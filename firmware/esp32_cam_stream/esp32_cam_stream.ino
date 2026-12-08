/*
 * PostureGuard - ESP32-CAM HTTP MJPEG Streamer Firmware
 *
 * Enforces Project Rules Book Section 3.1:
 *   1. Single Responsibility: Video capture & HTTP MJPEG streaming only (zero CV/MQTT).
 *   2. Resolution & Thermal Budget: VGA (640x480) or SVGA (800x600) @ JPEG quality 12.
 *   3. Fixed Camera Settings: Warms up sensor, then locks AEC/AGC/AWB to eliminate
 *      exposure pumping noise in MediaPipe Pose landmarks.
 *   4. Single Client Guard: Drops/rejects secondary HTTP stream connections (HTTP 503).
 *   5. Watchdog & Recovery: 8-second hardware Task Watchdog + DMA stall reboot recovery.
 *
 * Board Target: AI Thinker ESP32-CAM (OV3660 / OV2640)
 * Endpoints:
 *   - http://<IP>:81/stream  -> Primary MJPEG stream (set CAM_STREAM_URL in pc/.env)
 *   - http://<IP>/stream     -> Fallback MJPEG stream (same Single Client Guard)
 *   - http://<IP>/status     -> JSON health telemetry
 *   - http://<IP>/           -> Info & preview page
 */

#include "esp_camera.h"
#include <WiFi.h>
#include "esp_http_server.h"
#include "esp_timer.h"
#include "esp_task_wdt.h"
#include "esp_idf_version.h"
#include "board_config.h"

#if __has_include(".")
  #include "secrets.h"
#else
  #warning "secrets.h not found; falling back to secrets.h.example placeholder credentials."
  #include "secrets.h.example"
#endif

// ---------------------------------------------------------------------------
// Camera Configuration (Rule 3.1.2: VGA 640x480 or SVGA 800x600, quality 12)
// ---------------------------------------------------------------------------
#define CAM_FRAME_SIZE         FRAMESIZE_VGA   // Change to FRAMESIZE_SVGA for 800x600
#define CAM_JPEG_QUALITY       12              // 10-15 recommended; lower = higher quality
#define AE_LOCK_DELAY_MS       3000UL          // Wait 3s after boot for AEC/AWB settle
#define WDT_TIMEOUT_S          8               // Hardware WDT timeout (Rule 3.1.5)
#define DMA_STALL_TIMEOUT_MS   8000UL          // Reboot if fb_get fails continuously for 8s
#define WIFI_RETRY_INTERVAL_MS 5000UL

// ---------------------------------------------------------------------------
// MJPEG Multipart Stream Constants
// ---------------------------------------------------------------------------
#define PART_BOUNDARY "123456789000000000000987654321"
static const char* STREAM_CONTENT_TYPE = "multipart/x-mixed-replace;boundary=" PART_BOUNDARY;
static const char* STREAM_BOUNDARY     = "\r\n--" PART_BOUNDARY "\r\n";
static const char* STREAM_PART         = "Content-Type: image/jpeg\r\nContent-Length: %u\r\nX-Timestamp: %ld.%06ld\r\n\r\n";

// ---------------------------------------------------------------------------
// Global State & Synchronization
// ---------------------------------------------------------------------------
static httpd_handle_t camera_httpd = nullptr;
static httpd_handle_t stream_httpd = nullptr;

static portMUX_TYPE streamMux = portMUX_INITIALIZER_UNLOCKED;
static volatile bool isStreamActive = false;
static unsigned long lastFrameOkMs = 0;

static bool exposureLocked = false;
static bool wasWifiConnected = false;
static unsigned long bootTimeMs = 0;
static unsigned long lastWifiRetryMs = 0;

static bool tryAcquireStreamSlot() {
  bool acquired = false;
  unsigned long ts = millis();
  portENTER_CRITICAL(&streamMux);
  if (!isStreamActive) {
    lastFrameOkMs = ts;
    isStreamActive = true;
    acquired = true;
  }
  portEXIT_CRITICAL(&streamMux);
  return acquired;
}

static void releaseStreamSlot() {
  portENTER_CRITICAL(&streamMux);
  isStreamActive = false;
  portEXIT_CRITICAL(&streamMux);
}

static void lockCameraExposure() {
  if (exposureLocked) {
    return;
  }
  sensor_t *s = esp_camera_sensor_get();
  if (s != nullptr) {
    // Freeze exposure, gain, and white-balance after startup settling (Rule 3.1.3)
    s->set_exposure_ctrl(s, 0);
    s->set_gain_ctrl(s, 0);
    s->set_whitebal(s, 0);
    s->set_awb_gain(s, 0);
  }
  exposureLocked = true;
  Serial.println("[CAM] Auto-exposure, gain & white-balance locked.");
}

static bool initCamera() {
  camera_config_t config;
  config.ledc_channel = LEDC_CHANNEL_0;
  config.ledc_timer   = LEDC_TIMER_0;
  config.pin_d0       = Y2_GPIO_NUM;
  config.pin_d1       = Y3_GPIO_NUM;
  config.pin_d2       = Y4_GPIO_NUM;
  config.pin_d3       = Y5_GPIO_NUM;
  config.pin_d4       = Y6_GPIO_NUM;
  config.pin_d5       = Y7_GPIO_NUM;
  config.pin_d6       = Y8_GPIO_NUM;
  config.pin_d7       = Y9_GPIO_NUM;
  config.pin_xclk     = XCLK_GPIO_NUM;
  config.pin_pclk     = PCLK_GPIO_NUM;
  config.pin_vsync    = VSYNC_GPIO_NUM;
  config.pin_href     = HREF_GPIO_NUM;
  config.pin_sccb_sda = SIOD_GPIO_NUM;
  config.pin_sccb_scl = SIOC_GPIO_NUM;
  config.pin_pwdn     = PWDN_GPIO_NUM;
  config.pin_reset    = RESET_GPIO_NUM;
  config.xclk_freq_hz = 20000000;
  config.pixel_format = PIXFORMAT_JPEG;
  config.frame_size   = CAM_FRAME_SIZE;

  if (psramFound()) {
    config.jpeg_quality = CAM_JPEG_QUALITY;
    config.fb_count     = 2;
    config.grab_mode    = CAMERA_GRAB_LATEST;
    config.fb_location  = CAMERA_FB_IN_PSRAM;
  } else {
    config.frame_size   = FRAMESIZE_VGA;
    config.jpeg_quality = 14;
    config.fb_count     = 1;
    config.grab_mode    = CAMERA_GRAB_WHEN_EMPTY;
    config.fb_location  = CAMERA_FB_IN_DRAM;
  }

  esp_err_t err = esp_camera_init(&config);
  if (err != ESP_OK) {
    Serial.printf("[CAM] Camera init failed with error 0x%x\n", err);
    return false;
  }

  sensor_t *s = esp_camera_sensor_get();
  if (s != nullptr) {
#ifdef OV3660_PID
    if (s->id.PID == OV3660_PID) {
      s->set_vflip(s, 1);       // Correct upright orientation for OV3660
      s->set_brightness(s, 1);  // Slight lift for indoor office lighting
      s->set_saturation(s, 0);
    }
#endif
    // Start with auto controls enabled briefly so AEC/AWB settle before lock
    s->set_exposure_ctrl(s, 1);
    s->set_gain_ctrl(s, 1);
    s->set_whitebal(s, 1);
    s->set_awb_gain(s, 1);
  }

  // Capture and discard a few warmup frames so AEC/AWB loop adapts immediately
  for (int i = 0; i < 6; i++) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (fb != nullptr) {
      esp_camera_fb_return(fb);
    }
    delay(40);
  }

  lastFrameOkMs = millis();
  Serial.println("[CAM] Camera initialized successfully.");
  return true;
}

static esp_err_t stream_handler(httpd_req_t *req) {
  // Rule 3.1.4: Single Client Guard
  if (!tryAcquireStreamSlot()) {
    Serial.println("[HTTP] Rejected secondary stream request (503 Service Unavailable).");
    httpd_resp_set_status(req, "503 Service Unavailable");
    httpd_resp_set_type(req, "text/plain");
    httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
    httpd_resp_send(req, "Single client guard active: only one MJPEG stream client is allowed.", HTTPD_RESP_USE_STRLEN);
    return ESP_OK;
  }

  Serial.println("[HTTP] Stream client connected.");
  esp_err_t res = httpd_resp_set_type(req, STREAM_CONTENT_TYPE);
  if (res != ESP_OK) {
    releaseStreamSlot();
    return res;
  }

  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store, no-cache, must-revalidate, max-age=0");

  char part_buf[128];
  unsigned long fbFailStartMs = 0;

  while (true) {
    camera_fb_t *fb = esp_camera_fb_get();
    if (fb == nullptr) {
      if (fbFailStartMs == 0) {
        fbFailStartMs = millis();
      }
      if (millis() - fbFailStartMs >= DMA_STALL_TIMEOUT_MS) {
        Serial.println("[WDT] Camera DMA capture stalled! Rebooting...");
        Serial.flush();
        releaseStreamSlot();
        ESP.restart();
      }
      vTaskDelay(pdMS_TO_TICKS(10));
      continue;
    }

    fbFailStartMs = 0;
    unsigned long frameTs = millis();
    portENTER_CRITICAL(&streamMux);
    lastFrameOkMs = frameTs;
    portEXIT_CRITICAL(&streamMux);

    uint8_t *jpg_buf = fb->buf;
    size_t jpg_len   = fb->len;
    bool converted   = false;

    if (fb->format != PIXFORMAT_JPEG) {
      if (!frame2jpg(fb, 80, &jpg_buf, &jpg_len)) {
        esp_camera_fb_return(fb);
        res = ESP_FAIL;
        break;
      }
      converted = true;
    }

    int hlen = snprintf(
      part_buf,
      sizeof(part_buf),
      STREAM_PART,
      (unsigned int)jpg_len,
      (long)fb->timestamp.tv_sec,
      (long)fb->timestamp.tv_usec
    );

    if (hlen <= 0 || (size_t)hlen >= sizeof(part_buf)) {
      res = ESP_FAIL;
    }

    if (res == ESP_OK) {
      res = httpd_resp_send_chunk(req, STREAM_BOUNDARY, strlen(STREAM_BOUNDARY));
    }
    if (res == ESP_OK) {
      res = httpd_resp_send_chunk(req, part_buf, hlen);
    }
    if (res == ESP_OK) {
      res = httpd_resp_send_chunk(req, (const char *)jpg_buf, jpg_len);
    }

    if (converted && jpg_buf != nullptr) {
      free(jpg_buf);
    }
    esp_camera_fb_return(fb);

    if (res != ESP_OK) {
      break;
    }

    // Yield briefly to avoid starving idle/Wi-Fi tasks
    vTaskDelay(pdMS_TO_TICKS(5));
  }

  releaseStreamSlot();
  Serial.println("[HTTP] Stream client disconnected.");
  return res;
}

static esp_err_t status_handler(httpd_req_t *req) {
  char json_buf[256];
  snprintf(
    json_buf,
    sizeof(json_buf),
    "{\"status\":\"ok\",\"streaming\":%s,\"exposure_locked\":%s,\"framesize\":\"%s\",\"quality\":%d,\"rssi\":%d,\"uptime_s\":%lu}",
    isStreamActive ? "true" : "false",
    exposureLocked ? "true" : "false",
    (CAM_FRAME_SIZE == FRAMESIZE_SVGA) ? "SVGA" : "VGA",
    CAM_JPEG_QUALITY,
    WiFi.RSSI(),
    millis() / 1000UL
  );

  httpd_resp_set_type(req, "application/json");
  httpd_resp_set_hdr(req, "Access-Control-Allow-Origin", "*");
  httpd_resp_set_hdr(req, "Cache-Control", "no-store");
  return httpd_resp_send(req, json_buf, HTTPD_RESP_USE_STRLEN);
}

static esp_err_t index_handler(httpd_req_t *req) {
  char html_buf[768];
  String ip = WiFi.localIP().toString();
  snprintf(
    html_buf,
    sizeof(html_buf),
    "<!DOCTYPE html><html><head><title>PostureGuard ESP32-CAM</title>"
    "<meta name='viewport' content='width=device-width,initial-scale=1'>"
    "<style>body{font-family:sans-serif;background:#0f172a;color:#e2e8f0;text-align:center;padding:20px}"
    "code{background:#1e293b;padding:4px 8px;border-radius:4px;color:#38bdf8}"
    "img{max-width:100%%;border-radius:8px;border:2px solid #334155;margin-top:12px}</style></head>"
    "<body><h2>PostureGuard ESP32-CAM</h2>"
    "<p>Stream URL for <code>pc/.env</code>: <code>http://%s:81/stream</code></p>"
    "<p><small>Note: Close this browser tab before starting <code>python pc/main.py</code> (Single Client Guard active).</small></p>"
    "<img src='http://%s:81/stream' alt='Live Stream Busy or Offline' /></body></html>",
    ip.c_str(),
    ip.c_str()
  );

  httpd_resp_set_type(req, "text/html");
  return httpd_resp_send(req, html_buf, HTTPD_RESP_USE_STRLEN);
}

static void startCameraServers() {
  // Primary MJPEG Stream Server on Port 81 (http://<CAM_IP>:81/stream)
  httpd_config_t stream_config = HTTPD_DEFAULT_CONFIG();
  stream_config.server_port       = 81;
  stream_config.ctrl_port         = 32769;  // Must differ from Port 80 server's ctrl_port
  stream_config.send_wait_timeout = 5;
  stream_config.recv_wait_timeout = 5;
  stream_config.stack_size        = 6144;

  httpd_uri_t stream_uri = {
    .uri      = "/stream",
    .method   = HTTP_GET,
    .handler  = stream_handler,
    .user_ctx = nullptr
  };

  if (httpd_start(&stream_httpd, &stream_config) == ESP_OK) {
    httpd_register_uri_handler(stream_httpd, &stream_uri);
    Serial.println("[HTTP] Stream server started on port 81 (/stream)");
  } else {
    Serial.println("[HTTP] Failed to start stream server on port 81!");
  }

  // Control / Health Server on Port 80 (/, /status, /stream fallback)
  httpd_config_t ctrl_config = HTTPD_DEFAULT_CONFIG();
  ctrl_config.server_port       = 80;
  ctrl_config.ctrl_port         = 32768;
  ctrl_config.send_wait_timeout = 5;
  ctrl_config.recv_wait_timeout = 5;
  ctrl_config.max_uri_handlers  = 6;
  ctrl_config.stack_size        = 6144;

  httpd_uri_t index_uri = {
    .uri      = "/",
    .method   = HTTP_GET,
    .handler  = index_handler,
    .user_ctx = nullptr
  };
  httpd_uri_t status_uri = {
    .uri      = "/status",
    .method   = HTTP_GET,
    .handler  = status_handler,
    .user_ctx = nullptr
  };
  httpd_uri_t fallback_stream_uri = {
    .uri      = "/stream",
    .method   = HTTP_GET,
    .handler  = stream_handler,
    .user_ctx = nullptr
  };

  if (httpd_start(&camera_httpd, &ctrl_config) == ESP_OK) {
    httpd_register_uri_handler(camera_httpd, &index_uri);
    httpd_register_uri_handler(camera_httpd, &status_uri);
    httpd_register_uri_handler(camera_httpd, &fallback_stream_uri);
    Serial.println("[HTTP] Status server started on port 80 (/, /status, /stream)");
  } else {
    Serial.println("[HTTP] Failed to start status server on port 80!");
  }
}

static void initWatchdog() {
#if ESP_IDF_VERSION >= ESP_IDF_VERSION_VAL(5, 0, 0)
  esp_task_wdt_config_t twdt_config = {
    .timeout_ms     = WDT_TIMEOUT_S * 1000,
    .idle_core_mask = (1 << portNUM_PROCESSORS) - 1,
    .trigger_panic  = true,
  };
  esp_err_t err = esp_task_wdt_reconfigure(&twdt_config);
  if (err == ESP_ERR_INVALID_STATE) {
    esp_task_wdt_init(&twdt_config);
  }
#else
  esp_task_wdt_init(WDT_TIMEOUT_S, true);
#endif
  (void)esp_task_wdt_add(nullptr);
  Serial.printf("[WDT] Hardware Task Watchdog enabled (%ds timeout).\n", WDT_TIMEOUT_S);
}

void setup() {
  Serial.begin(115200);
  Serial.println("\n--- PostureGuard ESP32-CAM Streamer Starting ---");

#ifdef LED_GPIO_NUM
  // Keep bright onboard flash LED off
  pinMode(LED_GPIO_NUM, OUTPUT);
  digitalWrite(LED_GPIO_NUM, LOW);
#endif

  initWatchdog();

  if (!initCamera()) {
    Serial.println("[CAM] Fatal camera init failure. Rebooting in 3s...");
    delay(3000);
    ESP.restart();
  }

  WiFi.mode(WIFI_STA);
  WiFi.setSleep(false);  // Prevent Wi-Fi power-save latency spikes on MJPEG stream
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  Serial.printf("[Wi-Fi] Connecting to %s", WIFI_SSID);
  unsigned long wifiWaitStart = millis();
  while (WiFi.status() != WL_CONNECTED && (millis() - wifiWaitStart < 20000UL)) {
    esp_task_wdt_reset();
    delay(300);
    Serial.print(".");
  }

  if (WiFi.status() == WL_CONNECTED) {
    wasWifiConnected = true;
    String ip = WiFi.localIP().toString();
    Serial.printf("\n[Wi-Fi] Connected! IP: %s\n", ip.c_str());
    Serial.printf("[CAM] Stream URL -> http://%s:81/stream\n", ip.c_str());
  } else {
    Serial.println("\n[Wi-Fi] Initial connection timed out; will auto-reconnect in loop().");
  }

  startCameraServers();
  bootTimeMs = millis();
}

void loop() {
  esp_task_wdt_reset();
  unsigned long now = millis();

  // Rule 3.1.3: Lock AEC/AGC/AWB once after initial room lighting calibration window
  if (!exposureLocked && (now - bootTimeMs >= AE_LOCK_DELAY_MS)) {
    lockCameraExposure();
  }

  // Non-blocking Wi-Fi auto-reconnect guard
  if (WiFi.status() != WL_CONNECTED) {
    wasWifiConnected = false;
    if (now - lastWifiRetryMs >= WIFI_RETRY_INTERVAL_MS) {
      lastWifiRetryMs = now;
      Serial.println("[Wi-Fi] Reconnecting...");
      WiFi.reconnect();
    }
  } else if (!wasWifiConnected) {
    wasWifiConnected = true;
    String ip = WiFi.localIP().toString();
    Serial.printf("[Wi-Fi] Connected! IP: %s | Stream -> http://%s:81/stream\n", ip.c_str(), ip.c_str());
  }

  // DMA stall guard while a stream client is connected (rollover-safe comparison)
  bool streamingNow;
  unsigned long lastOk;
  portENTER_CRITICAL(&streamMux);
  streamingNow = isStreamActive;
  lastOk = lastFrameOkMs;
  portEXIT_CRITICAL(&streamMux);

  unsigned long checkNow = millis();
  if (streamingNow && (long)(checkNow - lastOk) >= (long)DMA_STALL_TIMEOUT_MS) {
    Serial.println("[WDT] No frames captured during active stream! Rebooting...");
    Serial.flush();
    ESP.restart();
  }

  delay(20);
}
