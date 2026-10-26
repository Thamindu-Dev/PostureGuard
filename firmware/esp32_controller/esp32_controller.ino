#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <U8g2lib.h>
#include "secrets.h"         // Wi-Fi and HiveMQ Cloud credentials
#include "assets/bitmaps.h"  // Face bitmaps

#define BUZZER 26  // Buzzer GPIO
#define I2C_SDA 21 // I2C SDA
#define I2C_SCL 22 // I2C SCL

// MQTT Topics
#define TOPIC_POSTURE "postureguard/posture"
#define TOPIC_STATUS  "postureguard/status"

// Display Driver
U8G2_SH1106_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);

WiFiClientSecure secureClient;
PubSubClient mqtt(secureClient);

// System States
enum State { CAL, GOOD, BAD };
State current = CAL;
State lastDrawn = (State)-1;

// Timers
unsigned long lastReconnect = 0;
unsigned long buzzerOffAt = 0;

// Screen Redraw Function
void drawScreen(State s) {
  u8g2.clearBuffer();
  u8g2.setFont(u8g2_font_6x10_tf);

  if (s == BAD) {
    u8g2.drawXBMP(60, 2, 8, 8, bmp_sad);
    u8g2.drawStr(0, 25, "BAD POSTURE!");
    u8g2.drawStr(0, 40, "Sit Straight!");
  } else if (s == GOOD) {
    u8g2.drawXBMP(60, 2, 8, 8, bmp_happy);
    u8g2.drawStr(0, 25, "GOOD POSTURE");
    u8g2.drawStr(0, 40, "Keep it up!");
  } else {
    u8g2.drawXBMP(60, 2, 8, 8, bmp_cal);
    u8g2.drawStr(0, 25, "Posture Guard");
    u8g2.drawStr(0, 40, "Waiting...");
  }

  u8g2.drawStr(0, 62, TOPIC_POSTURE);
  u8g2.sendBuffer();
}

// MQTT Message Callback
void callback(char* topic, byte* payload, unsigned int len) {
  StaticJsonDocument<256> doc;
  char buf[16] = { 0 };

  if (deserializeJson(doc, payload, len) == DeserializationError::Ok) {
    const char* v = doc["posture"] | doc["status"] | "";
    strncpy(buf, v, 15);
  } else {
    len = len > 15 ? 15 : len;
    memcpy(buf, payload, len);
  }

  // Convert to uppercase
  for (int i = 0; buf[i]; i++) buf[i] = toupper(buf[i]);

  // Serial print received message
  Serial.print("[MQTT] Topic: ");
  Serial.print(topic);
  Serial.print(" | Value: ");
  Serial.println(buf);

  State next = current;
  if (strcmp(buf, "BAD") == 0) {
    next = BAD;
  } else if (strcmp(buf, "GOOD") == 0) {
    next = GOOD;
  } else if (strcmp(buf, "CALIBRATING") == 0) {
    next = CAL;
  }

  // Trigger alerts on state change
  if (next != current) {
    current = next;
    
    if (current == BAD) {
      Serial.println("[Alert] BAD Posture! Buzzer ON.");
      digitalWrite(BUZZER, HIGH);
      buzzerOffAt = millis() + 200; // Turn off in 200ms

    } else if (current == GOOD) {
      Serial.println("[State] Posture restored.");
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;

    } else if (current == CAL) {
      Serial.println("[State] Calibrating...");
      digitalWrite(BUZZER, LOW);
      buzzerOffAt = 0;
    }
  }
}

void setup() {
  Serial.begin(115200);
  delay(500);
  Serial.println("\n--- PostureGuard Controller Starting ---");

  // Initialize Buzzer
  pinMode(BUZZER, OUTPUT);
  digitalWrite(BUZZER, LOW);

  // Initialize Display
  Wire.begin(I2C_SDA, I2C_SCL);
  u8g2.begin();
  drawScreen(CAL);
  Serial.println("[Display] OLED Started.");

  // Connect to Wi-Fi
  Serial.print("[Wi-Fi] Connecting to ");
  Serial.println(WIFI_SSID);
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);

  while (WiFi.status() != WL_CONNECTED) {
    delay(300);
    Serial.print(".");
  }

  Serial.println("\n[Wi-Fi] Connected!");
  Serial.print("[Wi-Fi] IP Address: ");
  Serial.println(WiFi.localIP());

  // Configure HiveMQ Cloud connection
  secureClient.setInsecure();
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setCallback(callback);
}

// Main Loop
void loop() {
  // Maintain Wi-Fi & MQTT connection
  if (WiFi.status() == WL_CONNECTED) {

    if (!mqtt.connected()) {

      if (millis() - lastReconnect > 5000) { // Retry every 5 sec

        lastReconnect = millis();
        Serial.print("[MQTT] Connecting to HiveMQ Cloud...");

        if (mqtt.connect("PostureGuard-ESP32-Dev", MQTT_USERNAME, MQTT_PASSWORD)) {
          Serial.println(" Connected!");
          mqtt.subscribe(TOPIC_POSTURE);
          mqtt.subscribe(TOPIC_STATUS);
          Serial.println("[MQTT] Subscribed to posture & status topics.");

        } else {
          Serial.printf(" Failed, rc=%d\n", mqtt.state());
        }
      }
    } else {
      mqtt.loop(); // Service MQTT packets
    }
  }

  // Redraw screen only if state changed
  if (current != lastDrawn) {
    drawScreen(current);
    lastDrawn = current;
  }

  // buzzer auto-shutoff
  if (buzzerOffAt && millis() > buzzerOffAt) {
    digitalWrite(BUZZER, LOW);
    buzzerOffAt = 0;
  }
}
