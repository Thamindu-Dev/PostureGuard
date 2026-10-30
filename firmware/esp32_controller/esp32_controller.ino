#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <U8g2lib.h>
#include "secrets.h"
#include "assets/bitmaps.h"

#define BUZZER 26
#define I2C_SDA 21
#define I2C_SCL 22

// MQTT Topics
#define TOPIC_POSTURE      "postureguard/posture"
#define TOPIC_STATUS       "postureguard/status"
#define TOPIC_PIPE_AVAIL   "postureguard/pipeline/availability"
#define TOPIC_CMD          "postureguard/cmd"
#define TOPIC_DEV_AVAIL    "postureguard/device/availability"

U8G2_SH1106_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);

WiFiClientSecure secureClient;
PubSubClient mqtt(secureClient);

enum State { CAL, GOOD, BAD, OFFLINE, SLEEP };
State current = CAL;
State lastDrawn = (State)-1;

// Timers & Alert suppression
unsigned long lastReconnect = 0;
unsigned long buzzerOffAt = 0;
unsigned long snoozeUntil = 0;
bool isMuted = false;

void drawScreen(State s) {
  u8g2.clearBuffer();

  // Sleep mode
  if (s == SLEEP) {
    u8g2.sendBuffer();
    return;
  }

  u8g2.setFont(u8g2_font_6x10_tf);

  if (s == BAD) {
    u8g2.drawXBMP(60, 2, 8, 8, bmp_sad);
    u8g2.drawStr(0, 25, "BAD POSTURE!");
    u8g2.drawStr(0, 40, isMuted ? "[MUTED]" : "Sit Straight!");
  } else if (s == GOOD) {
    u8g2.drawXBMP(60, 2, 8, 8, bmp_happy);
    u8g2.drawStr(0, 25, "GOOD POSTURE");
    u8g2.drawStr(0, 40, "Keep it up!");
  } else if (s == OFFLINE) {
    u8g2.drawXBMP(60, 2, 8, 8, bmp_cal);
    u8g2.drawStr(0, 25, "PC Offline");
    u8g2.drawStr(0, 40, "Waiting for stream...");
  } else {
    u8g2.drawXBMP(60, 2, 8, 8, bmp_cal);
    u8g2.drawStr(0, 25, "Posture Guard");
    u8g2.drawStr(0, 40, "Calibrating...");
  }

  u8g2.drawStr(0, 62, isMuted ? "ALERT: MUTED" : (millis() < snoozeUntil ? "ALERT: SNOOZED" : TOPIC_POSTURE));
  u8g2.sendBuffer();
}

void callback(char* topic, byte* payload, unsigned int len) {
  StaticJsonDocument<256> doc;

  // Availability Topic (online / offline)
  if (strcmp(topic, TOPIC_PIPE_AVAIL) == 0) {
    char avail[16] = {0};
    memcpy(avail, payload, len < 15 ? len : 15);
    if (strcmp(avail, "offline") == 0) {
      current = OFFLINE;
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;
    }
    return;
  }

  // Command Topic ( MUTE / SNOOZE)
  if (strcmp(topic, TOPIC_CMD) == 0) {
    if (deserializeJson(doc, payload, len) == DeserializationError::Ok) {
      const char* cmd = doc["cmd"] | "";
      if (strcmp(cmd, "MUTE") == 0) {
        isMuted = doc["value"] | false;
        if (isMuted) digitalWrite(BUZZER, LOW);
      } else if (strcmp(cmd, "SNOOZE") == 0) {
        int duration = doc["duration_s"] | 600; // default 10 min
        snoozeUntil = millis() + (unsigned long)duration * 1000;
        digitalWrite(BUZZER, LOW);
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

  State next = current;
  if (strcmp(buf, "BAD") == 0) next = BAD;
  else if (strcmp(buf, "GOOD") == 0) next = GOOD;
  else if (strcmp(buf, "CALIBRATING") == 0) next = CAL;
  else if (strcmp(buf, "SLEEP") == 0) next = SLEEP;

  if (next != current) {
    current = next;

    // Trigger buzzer only if not muted and not snoozed
    if (current == BAD && !isMuted && millis() >= snoozeUntil) {
      digitalWrite(BUZZER, HIGH);
      buzzerOffAt = millis() + 200;
    } else {
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;
    }
  }
}

void setup() {
  Serial.begin(115200);
  pinMode(BUZZER, OUTPUT);
  digitalWrite(BUZZER, LOW);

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

  secureClient.setInsecure();
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setCallback(callback);
}

void loop() {
  // Wi-Fi Auto-Reconnect Guard
  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      WiFi.reconnect();
    }
    return;
  }

  // MQTT Connection Guard
  if (!mqtt.connected()) {
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      String clientId = "PostureGuard-ESP32-" + String((uint32_t)ESP.getEfuseMac(), HEX);

      if (mqtt.connect(clientId.c_str(), MQTT_USERNAME, MQTT_PASSWORD, TOPIC_DEV_AVAIL, 1, true, "offline")) {
        mqtt.publish(TOPIC_DEV_AVAIL, "online", true);
        mqtt.subscribe(TOPIC_POSTURE);
        mqtt.subscribe(TOPIC_STATUS);
        mqtt.subscribe(TOPIC_PIPE_AVAIL);
        mqtt.subscribe(TOPIC_CMD);
      }
    }
  } else {
    mqtt.loop();
  }

  if (current != lastDrawn) {
    drawScreen(current);
    lastDrawn = current;
  }

  if (buzzerOffAt && (long)(millis() - buzzerOffAt) >= 0) {
    digitalWrite(BUZZER, LOW);
    buzzerOffAt = 0;
  }
}
