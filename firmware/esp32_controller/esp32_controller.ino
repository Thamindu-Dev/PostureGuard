#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <U8g2lib.h>
#include "secrets.h"
#include "assets/bitmaps.h"

#define BUZZER 26
#define BUZZER_FREQ 2500
#define BAD_REMINDER_INTERVAL_MS 15000UL
#define I2C_SDA 21
#define I2C_SCL 22

// 2x LED 5050 RGB Module 3.3V (wired in parallel)
#define LED_R 25
#define LED_G 27
#define LED_B 14
#define RGB_COMMON_ANODE false

// Physical Button
#define BTN_PWR  33

// MQTT Topics
#define TOPIC_POSTURE      "postureguard/posture"
#define TOPIC_STATUS       "postureguard/status"
#define TOPIC_PIPE_AVAIL   "postureguard/pipeline/availability"
#define TOPIC_CMD          "postureguard/cmd"
#define TOPIC_DEV_AVAIL    "postureguard/device/availability"
#define TOPIC_DEV_STATE    "postureguard/device/state"

U8G2_SH1106_128X64_NONAME_F_HW_I2C u8g2(U8G2_R2, U8X8_PIN_NONE);

WiFiClientSecure secureClient;
PubSubClient mqtt(secureClient);

enum State { CAL, GOOD, BAD, OFFLINE, SLEEP };
State current = CAL;
State lastDrawn = (State)-1;

// Timers & Alert suppression
unsigned long lastReconnect = 0;
unsigned long mqttConnectedAtMs = 0;
unsigned long snoozeUntil = 0;
unsigned long lastBadAlertMs = 0;
int beepStep = 0; // 0=idle, 1=beep on, 2=gap off
int beepCount = 0;
unsigned long beepTimer = 0;
bool isMuted = false;
bool isStandby = false;

// Button state tracking
unsigned long lastPwrPress = 0;
int lastPwrBtnState = HIGH;

void publishDeviceState() {
  if (!mqtt.connected()) return;
  char stateBuf[128];
  bool isSnoozed = (snoozeUntil > 0);
  snprintf(
    stateBuf,
    sizeof(stateBuf),
    "{\"v\":1,\"muted\":%s,\"snoozed\":%s,\"standby\":%s}",
    isMuted ? "true" : "false",
    isSnoozed ? "true" : "false",
    isStandby ? "true" : "false"
  );
  mqtt.publish(TOPIC_DEV_STATE, stateBuf, true);
}

void stopBuzzer() {
  noTone(BUZZER);
  digitalWrite(BUZZER, LOW);
  beepStep = 0;
  beepCount = 0;
}

void startBuzzerAlert() {
  tone(BUZZER, BUZZER_FREQ);
  beepStep = 1;
  beepCount = 1;
  beepTimer = millis() + 450;
  lastBadAlertMs = millis();
}

void updateBuzzer(unsigned long now) {
  if (beepStep == 1 && (long)(now - beepTimer) >= 0) {
    noTone(BUZZER);
    digitalWrite(BUZZER, LOW);
    if (beepCount >= 6) {
      stopBuzzer();
    } else {
      beepStep = 2;
      beepTimer = now + 150;
    }
  } else if (beepStep == 2 && (long)(now - beepTimer) >= 0) {
    beepCount++;
    tone(BUZZER, (beepCount % 2 == 0) ? 2800 : BUZZER_FREQ);
    beepStep = 1;
    beepTimer = now + 450;
  }
}

void setEyeColor(uint8_t r, uint8_t g, uint8_t b) {
  if (RGB_COMMON_ANODE) {
    r = 255 - r;
    g = 255 - g;
    b = 255 - b;
  }
  analogWrite(LED_R, r);
  analogWrite(LED_G, g);
  analogWrite(LED_B, b);
}

void updateEyeLeds(State s) {
  if (isStandby || s == SLEEP || s == OFFLINE) {
    setEyeColor(0, 0, 0);        // Off
  } else if (s == BAD) {
    setEyeColor(255, 0, 0);      // Red alert
  } else if (s == GOOD) {
    setEyeColor(0, 220, 0);      // Green good posture
  } else {
    setEyeColor(0, 120, 255);    // Blue/Cyan calibrating
  }
}

void drawScreen(State s) {
  updateEyeLeds(s);
  u8g2.clearBuffer();

  // Sleep or Standby mode
  if (s == SLEEP || isStandby) {
    u8g2.sendBuffer();
    return;
  }

  if (s == BAD) {
    u8g2.drawBitmap(0, 0, 16, 64, bmp_sad);
    u8g2.setFont(u8g2_font_6x10_tf);
    if (isMuted) {
      u8g2.drawStr(46, 62, "[MUTED]");
    } else if (snoozeUntil > 0) {
      u8g2.drawStr(38, 62, "[SNOOZED]");
    }
  } else if (s == GOOD) {
    u8g2.drawBitmap(0, 0, 16, 64, bmp_happy);
  } else if (s == OFFLINE) {
    u8g2.drawBitmap(0, 0, 16, 64, bmp_cal);
    u8g2.setFont(u8g2_font_6x10_tf);
    u8g2.drawStr(34, 62, "PC OFFLINE");
  } else {
    u8g2.drawBitmap(0, 0, 16, 64, bmp_cal);
    u8g2.setFont(u8g2_font_6x10_tf);
    u8g2.drawStr(30, 62, "CALIBRATING");
  }

  u8g2.sendBuffer();
}

void callback(char* topic, byte* payload, unsigned int len) {
  StaticJsonDocument<256> doc;

  // Availability Topic (online / offline)
  if (strcmp(topic, TOPIC_PIPE_AVAIL) == 0) {
    char avail[16] = {0};
    memcpy(avail, payload, len < 15 ? len : 15);
    Serial.printf("[MQTT] %s -> %s\n", topic, avail);
    if (strcmp(avail, "offline") == 0) {
      current = OFFLINE;
      stopBuzzer();
    } else if (strcmp(avail, "online") == 0 && current == OFFLINE) {
      current = CAL;
    }
    return;
  }

  // Command Topic (MUTE / SNOOZE / UNSNOOZE)
  if (strcmp(topic, TOPIC_CMD) == 0) {
    // Ignore stale retained command messages delivered right on MQTT connect
    if (millis() - mqttConnectedAtMs < 2000UL) {
      Serial.println("[CMD] Ignored retained startup command.");
      return;
    }
    if (deserializeJson(doc, payload, len) == DeserializationError::Ok) {
      const char* cmd = doc["cmd"] | "";
      if (strcmp(cmd, "MUTE") == 0) {
        isMuted = doc["value"] | false;
        if (isMuted) stopBuzzer();
        Serial.printf("[CMD] MUTE -> %s\n", isMuted ? "ON" : "OFF");
        publishDeviceState();
      } else if (strcmp(cmd, "UNSNOOZE") == 0) {
        snoozeUntil = 0;
        Serial.println("[CMD] UNSNOOZE");
        publishDeviceState();
      } else if (strcmp(cmd, "SNOOZE") == 0) {
        int duration = doc["duration_s"] | 600; // default 10 min
        if (duration <= 0 || snoozeUntil > 0) {
          snoozeUntil = 0;
          Serial.println("[CMD] SNOOZE -> OFF (Un-snoozed)");
        } else {
          snoozeUntil = millis() + (unsigned long)duration * 1000;
          stopBuzzer();
          Serial.printf("[CMD] SNOOZE -> %ds\n", duration);
        }
        publishDeviceState();
      }
      lastDrawn = (State)-1; // force screen redraw
    }
    return;
  }

  // Posture & Status Topics
  char buf[16] = { 0 };
  if (deserializeJson(doc, payload, len) == DeserializationError::Ok) {
    const char* v = doc["posture"] | doc["status"] | "";
    strncpy(buf, v, sizeof(buf) - 1);
  } else {
    unsigned int copyLen = len > 15 ? 15 : len;
    memcpy(buf, payload, copyLen);
    buf[copyLen] = '\0';
  }

  for (int i = 0; buf[i]; i++) buf[i] = toupper(buf[i]);
  Serial.printf("[MQTT] %s -> %s\n", topic, buf);

  State next = current;
  if (strcmp(buf, "BAD") == 0) next = BAD;
  else if (strcmp(buf, "GOOD") == 0) next = GOOD;
  else if (strcmp(buf, "CALIBRATING") == 0) next = CAL;
  else if (strcmp(buf, "SLEEP") == 0) next = SLEEP;

  if (next != current) {
    current = next;

    // Trigger buzzer only if not muted, not in standby, and not snoozed
    if (current == BAD && !isMuted && !isStandby && snoozeUntil == 0) {
      startBuzzerAlert();
    } else {
      stopBuzzer();
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(BUZZER, OUTPUT);
  digitalWrite(BUZZER, LOW);

  // Passive buzzer startup self-test chirp
  tone(BUZZER, BUZZER_FREQ);
  delay(120);
  noTone(BUZZER);
  digitalWrite(BUZZER, LOW);

  // Setup 2x LED 5050 RGB Modules
  pinMode(LED_R, OUTPUT);
  pinMode(LED_G, OUTPUT);
  pinMode(LED_B, OUTPUT);
  setEyeColor(0, 120, 255);

  // Setup Physical Power/Standby Push Button (Active LOW with internal pullup)
  pinMode(BTN_PWR, INPUT_PULLUP);

  Wire.begin(I2C_SDA, I2C_SCL);
  u8g2.begin();
  drawScreen(CAL);
  lastDrawn = CAL;

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
    Serial.print(".");
  }
  Serial.printf("\n[Wi-Fi] Connected! IP: %s\n", WiFi.localIP().toString().c_str());

  secureClient.setInsecure();
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setCallback(callback);
}

void loop() {
  unsigned long now = millis();

  // --- Physical POWER / Standby Toggle Button (GPIO 33) ---
  int pwrRead = digitalRead(BTN_PWR);
  if (pwrRead == LOW && lastPwrBtnState == HIGH && (now - lastPwrPress > 200)) {
    lastPwrPress = now;
    isStandby = !isStandby;
    if (isStandby) {
      stopBuzzer();
      setEyeColor(0, 0, 0); // Turn off RGB eyes immediately
      u8g2.clearBuffer();
      u8g2.sendBuffer(); // Blank screen immediately
      lastDrawn = SLEEP;
    } else {
      lastDrawn = (State)-1; // Force screen redraw on wake
    }
    if (mqtt.connected()) {
      mqtt.publish(TOPIC_CMD, isStandby ? "{\"cmd\":\"STANDBY\",\"value\":true}" : "{\"cmd\":\"STANDBY\",\"value\":false}");
      publishDeviceState();
    }
    Serial.printf("[BUTTON] Power/Standby toggled: %s\n", isStandby ? "STANDBY" : "ACTIVE");
  }
  lastPwrBtnState = pwrRead;

  // Clear expired snooze timer cleanly
  if (snoozeUntil > 0 && (long)(now - snoozeUntil) >= 0) {
    snoozeUntil = 0;
    lastDrawn = (State)-1;
    publishDeviceState();
  }

  // Wi-Fi Auto-Reconnect Guard
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      WiFi.reconnect();
    }
    updateBuzzer(now);
    return;
  }

  // MQTT Connection Guard
  if (!mqtt.connected()) {
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      String clientId = "PostureGuard-ESP32-" + String((uint32_t)ESP.getEfuseMac(), HEX);

      Serial.print("[MQTT] Connecting to broker...");
      if (mqtt.connect(clientId.c_str(), MQTT_USERNAME, MQTT_PASSWORD, TOPIC_DEV_AVAIL, 1, true, "offline")) {
        Serial.println(" Connected!");
        mqttConnectedAtMs = millis();
        mqtt.publish(TOPIC_DEV_AVAIL, "online", true);
        publishDeviceState();
        mqtt.subscribe(TOPIC_POSTURE);
        mqtt.subscribe(TOPIC_STATUS);
        mqtt.subscribe(TOPIC_PIPE_AVAIL);
        mqtt.subscribe(TOPIC_CMD);
      } else {
        Serial.printf(" Failed, rc=%d\n", mqtt.state());
      }
    }
  } else {
    mqtt.loop();
  }

  if (!isStandby && current != lastDrawn) {
    drawScreen(current);
    lastDrawn = current;
  }

  // Periodic reminder beep while BAD posture persists
  if (current == BAD && !isMuted && !isStandby && snoozeUntil == 0 && beepStep == 0) {
    if (now - lastBadAlertMs >= BAD_REMINDER_INTERVAL_MS) {
      startBuzzerAlert();
    }
  }

  updateBuzzer(now);
}
