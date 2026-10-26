#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <U8g2lib.h>
#include "secrets.h"

#define BUZZER 26 // Rule: docs/wiring.md = GPIO 26
#define TOPIC_POSTURE "postureguard/posture"
#define TOPIC_STATUS "postureguard/status"

U8G2_SH1106_128X64_NONAME_F_HW_I2C u8g2(U8G2_R0, U8X8_PIN_NONE);
WiFiClientSecure secureClient;
PubSubClient mqtt(secureClient);

// PROGMEM Faces - Rule 3.2.2 No String, No Bitmaps in RAM
static const unsigned char PROGMEM bmp_happy[] = {0x3C,0x42,0xA5,0x81,0xA5,0x99,0x42,0x3C};
static const unsigned char PROGMEM bmp_sad[]   = {0x3C,0x42,0xA5,0x81,0x99,0xA5,0x42,0x3C};
static const unsigned char PROGMEM bmp_cal[]   = {0x3C,0x42,0x81,0x42,0x3C,0x00};

enum State { CAL, GOOD, BAD };
State current = CAL;
State lastDrawn = (State)-1;
unsigned long lastReconnect = 0;
unsigned long buzzerOffAt = 0;

void drawScreen(State s){
  u8g2.clearBuffer();
  u8g2.setFont(u8g2_font_6x10_tf);
  if(s==BAD){ u8g2.drawXBMP(50,0,24,8,bmp_sad); u8g2.drawStr(0,25,"BAD POSTURE!"); u8g2.drawStr(0,40,"Sit Straight!"); }
  else if(s==GOOD){ u8g2.drawXBMP(50,0,24,8,bmp_happy); u8g2.drawStr(0,25,"GOOD POSTURE"); u8g2.drawStr(0,40,"Keep it up!"); }
  else { u8g2.drawXBMP(50,0,24,8,bmp_cal); u8g2.drawStr(0,25,"Posture Guard"); u8g2.drawStr(0,40,"Waiting..."); }
  u8g2.drawStr(0,62,TOPIC_POSTURE);
  u8g2.sendBuffer();
}

void callback(char* topic, byte* payload, unsigned int len){
  StaticJsonDocument<256> doc;
  char buf[16]={0};
  if(deserializeJson(doc, payload, len)==DeserializationError::Ok){
    const char* v = doc["posture"] | doc["status"] | "";
    strncpy(buf, v, 15);
  } else {
    len = len>15?15:len;
    memcpy(buf, payload, len);
  }
  for(int i=0; buf[i]; i++) buf[i]=toupper(buf[i]);
  State next = current;
  if(strcmp(buf,"BAD")==0) next=BAD;
  else if(strcmp(buf,"GOOD")==0) next=GOOD;
  if(next!=current){
    current=next;
    if(current==BAD){ digitalWrite(BUZZER, HIGH); buzzerOffAt=millis()+200; }
  }
}

void setup(){
  pinMode(BUZZER, OUTPUT);
  digitalWrite(BUZZER, LOW);
  Wire.begin(21,22);
  u8g2.begin();
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  secureClient.setInsecure();
  mqtt.setServer(MQTT_BROKER, 8883);
  mqtt.setCallback(callback);
}

void loop(){
  if(WiFi.status()==WL_CONNECTED){
    if(!mqtt.connected()){
      if(millis()-lastReconnect > 5000){
        lastReconnect=millis();
        if(mqtt.connect("PostureGuard-ESP32", MQTT_USER, MQTT_PASS)){
          mqtt.subscribe(TOPIC_POSTURE);
          mqtt.subscribe(TOPIC_STATUS);
        }
      }
    } else { mqtt.loop(); }
  }
  if(current!=lastDrawn){ drawScreen(current); lastDrawn=current; }
  if(buzzerOffAt && millis()>buzzerOffAt){ digitalWrite(BUZZER, LOW); buzzerOffAt=0; }
}
