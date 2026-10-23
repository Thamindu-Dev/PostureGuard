#include <WiFi.h>
#include <WiFiClientSecure.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include "secrets.h"

// Objects for connect to WiFi and HiveMQ Cloud
WiFiClientSecure espClient;
PubSubClient mqttClient(espClient);

//For non-blocking reconnect
unsigned long lastReconnectAttempt = 0;

// Function for Connect ESP32 to the network
void setup_wifi() {
  Serial.print("Connecting to Wi-Fi...");
  WiFi.begin(WIFI_SSID, WIFI_PASSWORD);
  while (WiFi.status() != WL_CONNECTED) {
    delay(500);
    Serial.print(".");
  }
  Serial.println("\nWiFi Connected.");
}


// Callback Function to get data from MQTT
void callback(char* topic, byte* payload, unsigned int length) {
  Serial.print("Message arrived on topic: ");
  Serial.println(topic);

  // Ready JSON message to prase using static allocation to avoid memory issues and stop code if any
  StaticJsonDocument<256> doc;
  DeserializationError error = deserializeJson(doc, payload, length);

  if (error) {
    Serial.print("JSON parse error: ");
    Serial.println(error.c_str());
    return;
  }

  // Identify incomming topic
  if (strcmp(topic, "postureguard/posture") == 0) {
    // Nileesha: posture logic
  } 

  else if (strcmp(topic, "postureguard/status") == 0) {
    // Nileesha: status logic
  }

  else if (strcmp(topic, "postureguard/pipeline/availability") == 0) {
    // Nileesha: offline | NO_DATA logic
  }

  else if (strcmp(topic, "postureguard/cmd") == 0) {
    // Nileesha: MUTE and SNOOZE logic
  }

}


void setup() {
  Serial.begin(115200);
  espClient.setInsecure(); // Required for HiveMQ Cloud TLS (port 8883)
  setup_wifi();
  mqttClient.setServer(MQTT_BROKER, MQTT_PORT);
  mqttClient.setCallback(callback);
}


void loop() {

  // Reconnect and topic subscribe is for Oshala 






  // =============================================================
  // After Oshala, here is were Nileesha's and Malika's display/buzzer codes goes.





}
