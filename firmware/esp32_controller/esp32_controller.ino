#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <Wire.h>
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>

#define BUZZER 23
#define OLED_ADDR 0x3C
Adafruit_SSD1306 display(128, 64, &Wire, -1);
WiFiClient espClient;
PubSubClient mqtt(espClient);

const char* WIFI_SSID = "Wokwi-GUEST";
const char* WIFI_PASS = "";
const char* MQTT_BROKER = "broker.emqx.io";
const int MQTT_PORT = 1883;
const char* MQTT_TOPIC = "posture/guard/status";

String lastPosture = "";
unsigned long lastDisplay = 0;
bool needDisplay = true;

void callback(char* topic, byte* payload, unsigned int len) {
  StaticJsonDocument<200> doc;
  DeserializationError err = deserializeJson(doc, payload, len);
  if (err) return;
  String posture = doc["posture"] | "";
  lastPosture = posture;
  needDisplay = true;
}

void showDisplay() {
  display.clearDisplay();
  display.setTextSize(1);
  display.setTextColor(SSD1306_WHITE);
  display.setCursor(0,0);
  if(lastPosture == "bad"){
    display.println("BAD POSTURE!");
    display.println("Sit Straight!");
    digitalWrite(BUZZER, HIGH);
  } else if(lastPosture == "good"){
    display.println("GOOD POSTURE");
    display.println("Keep it up!");
    digitalWrite(BUZZER, LOW);
  } else {
    display.println("Posture Guard");
    display.println("Waiting...");
    display.print(MQTT_TOPIC);
    digitalWrite(BUZZER, LOW);
  }
  display.display();
  if(lastPosture == "bad"){
    delay(200); // short beep allowed
    digitalWrite(BUZZER, LOW);
  }
}

void setup(){
  pinMode(BUZZER, OUTPUT);
  Wire.begin(21,22);
  display.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
  WiFi.begin(WIFI_SSID, WIFI_PASS);
  while(WiFi.status() != WL_CONNECTED) delay(200);
  mqtt.setServer(MQTT_BROKER, MQTT_PORT);
  mqtt.setCallback(callback);
}

void loop(){
  if(!mqtt.connected()){
    mqtt.connect("PostureGuard-ESP32-1234");
    mqtt.subscribe(MQTT_TOPIC);
  }
  mqtt.loop();
  if(needDisplay || millis() - lastDisplay > 1000){
    showDisplay();
    needDisplay = false;
    lastDisplay = millis();
  }
}
