#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <U8g2lib.h>
#include "bitmaps.h"

#define BUZZER   26
#define I2C_SDA  21
#define I2C_SCL  22

// Physical Buttons
#define BTN_MUTE 32
#define BTN_PWR  33

#define TOPIC_POSTURE      "postureguard/posture"
#define TOPIC_STATUS       "postureguard/status"
#define TOPIC_PIPE_AVAIL   "postureguard/pipeline/availability"
#define TOPIC_CMD          "postureguard/cmd"
#define TOPIC_DEV_AVAIL    "postureguard/device/availability"

U8G2_SSD1306_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);

const char* WIFI_SSID   = "Wokwi-GUEST";
const char* WIFI_PASS   = "";
const char* MQTT_BROKER = "broker.hivemq.com";
const int   MQTT_PORT   = 1883;

WiFiClient espClient;
PubSubClient mqtt(espClient);

enum State { CAL, GOOD, BAD, OFFLINE, SLEEP };
State current = CAL; 
State lastDrawn = (State)-1;

unsigned long lastReconnect = 0;
unsigned long buzzerOffAt = 0;
unsigned long snoozeUntil = 0;
bool isMuted = false;
bool isStandby = false;

// Button debounce tracking
unsigned long lastMutePress = 0;
unsigned long lastPwrPress = 0;
int lastMuteBtnState = HIGH;
int lastPwrBtnState = HIGH;

void drawScreen(State s) {
  u8g2.clearBuffer();

  if (s == SLEEP || isStandby) {
    u8g2.sendBuffer();
    return;
  }

  if (s == BAD) {
    u8g2.drawBitmap(0, 0, 16, 64, bmp_sad);
    u8g2.setFont(u8g2_font_6x10_tf);
    if (isMuted) {
      u8g2.drawStr(46, 62, "[MUTED]");
    } else if (millis() < snoozeUntil) {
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

  if (strcmp(topic, TOPIC_PIPE_AVAIL) == 0) {
    char avail[16] = {0};
    memcpy(avail, payload, len < 15 ? len : 15);
    if (strcmp(avail, "offline") == 0) {
      Serial.println("[Event] Pipeline OFFLINE");
      current = OFFLINE;
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;
    }
    return;
  }

  if (strcmp(topic, TOPIC_CMD) == 0) {
    if (deserializeJson(doc, payload, len) == DeserializationError::Ok) {
      const char* cmd = doc["cmd"] | "";
      if (strcmp(cmd, "MUTE") == 0) {
        isMuted = doc["value"] | false;
        Serial.printf("[Command] MUTE: %s\n", isMuted ? "ON" : "OFF");
        if (isMuted) digitalWrite(BUZZER, LOW);
      } else if (strcmp(cmd, "SNOOZE") == 0) {
        int duration = doc["duration_s"] | 600;
        snoozeUntil = millis() + (unsigned long)duration * 1000;
        Serial.printf("[Command] SNOOZE for %d sec\n", duration);
        digitalWrite(BUZZER, LOW);
      }
      lastDrawn = (State)-1;
    }
    return;
  }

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

  if (next != current) {
    current = next;

    if (current == BAD && !isMuted && millis() >= snoozeUntil) {
      Serial.println("[Alert] BAD Posture! Buzzer Beep.");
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

  pinMode(BTN_MUTE, INPUT_PULLUP);
  pinMode(BTN_PWR, INPUT_PULLUP);

  Wire.begin(I2C_SDA, I2C_SCL);
  u8g2.begin();
  drawScreen(CAL);
  lastDrawn = CAL;

  Serial.println("PostureGuard Wokwi Simulation Ready");

  WiFi.mode(WIFI_STA);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while (WiFi.status() != WL_CONNECTED) {
    delay(200);
    Serial.print(".");
  }

  Serial.println("");
  Serial.println("WiFi Connected to Wokwi-GUEST");
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setBufferSize(512);
  mqtt.setCallback(callback);
}

void loop() {
  unsigned long now = millis();

  // Physical Button Polling
  int muteRead = digitalRead(BTN_MUTE);
  if (muteRead == LOW && lastMuteBtnState == HIGH && (now - lastMutePress > 200)) {
    lastMutePress = now;
    isMuted = !isMuted;
    if (isMuted) {
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;
    }
    lastDrawn = (State)-1;
    Serial.printf("[BUTTON] Mute toggled: %s\n", isMuted ? "MUTED" : "UNMUTED");
  }
  lastMuteBtnState = muteRead;

  int pwrRead = digitalRead(BTN_PWR);
  if (pwrRead == LOW && lastPwrBtnState == HIGH && (now - lastPwrPress > 200)) {
    lastPwrPress = now;
    isStandby = !isStandby;
    if (isStandby) {
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;
      u8g2.clearBuffer();
      u8g2.sendBuffer();
      lastDrawn = SLEEP;
    } else {
      lastDrawn = (State)-1;
    }
    Serial.printf("[BUTTON] Power/Standby toggled: %s\n", isStandby ? "STANDBY" : "ACTIVE");
  }
  lastPwrBtnState = pwrRead;

  if (WiFi.status() != WL_CONNECTED) {
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      WiFi.reconnect();
    }
    return;
  }

  if (!mqtt.connected()) {
    if (millis() - lastReconnect > 5000) {
      lastReconnect = millis();
      String clientId = "PG-Wokwi-" + String((uint32_t)ESP.getEfuseMac(), HEX);

      Serial.print("[MQTT] Connecting to broker...");
      if (mqtt.connect(clientId.c_str(), TOPIC_DEV_AVAIL, 1, true, "offline")) {
        Serial.println(" Connected!");
        mqtt.publish(TOPIC_DEV_AVAIL, "online", true);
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

  if (Serial.available()) {
    char key = Serial.read();
    if (key == 'g') {
      current = GOOD;
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;
      Serial.println("[Key] GOOD Posture Face");
    } else if (key == 'b') {
      current = BAD;
      if (!isMuted && millis() >= snoozeUntil) {
        digitalWrite(BUZZER, HIGH);
        buzzerOffAt = millis() + 200;
      }
      Serial.println("[Key] BAD Posture Face + Buzzer");
    } else if (key == 'm') {
      isMuted = !isMuted;
      if (isMuted) digitalWrite(BUZZER, LOW);
      lastDrawn = (State)-1;
      Serial.printf("[Key] MUTE -> %s\n", isMuted ? "MUTED" : "UNMUTED");
    } else if (key == 'z') {
      snoozeUntil = millis() + 10000;
      digitalWrite(BUZZER, LOW);
      lastDrawn = (State)-1;
      Serial.println("[Key] SNOOZE 10s");
    } else if (key == 'o') {
      current = OFFLINE;
      digitalWrite(BUZZER, LOW);
      Serial.println("[Key] PC OFFLINE");
    } else if (key == 'c') {
      current = CAL;
      digitalWrite(BUZZER, LOW);
      Serial.println("[Key] CALIBRATING");
    }
  }

  if (!isStandby && current != lastDrawn) {
    drawScreen(current);
    lastDrawn = current;
  }

  if (buzzerOffAt && (long)(millis() - buzzerOffAt) >= 0) {
    digitalWrite(BUZZER, LOW);
    buzzerOffAt = 0;
  }
}
