import os
import json
import time
from pathlib import Path
from dotenv import load_dotenv
import paho.mqtt.client as mqtt

# Load .env configuration from pc/.env or environment
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

# MQTT Configuration (HiveMQ Cloud TLS)
BROKER = os.getenv("MQTT_BROKER", "CLUSTER_ID.s1.eu.hivemq.cloud")
PORT = int(os.getenv("MQTT_PORT", 8883)) # HiveMQ Cloud TLS port
CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "postureguard-pipeline")
USERNAME = os.getenv("MQTT_USERNAME", "username")
PASSWORD = os.getenv("MQTT_PASSWORD", "password") 

# MQTT Configuration for Wokwi Testing
# BROKER = "broker.hivemq.com"
# PORT = 1883
# CLIENT_ID = "postureguard-pipeline-tester"
# USERNAME = ""
# PASSWORD = ""


# MQTT Topics
TOPIC_STATUS = "postureguard/alerts" # publish alerts
TOPIC_POSTURE = "postureguard/posture" # publish posture data
TOPIC_AVAILABILITY = "postureguard/pipeline/availability" # publish availability status
TOPIC_CMD = "postureguard/cmd" # subscribe to commands

# Funtion to send oline status to MQTT broker
def on_connect(client, userdata, flags, rc):

    if rc == 0:
        print("Connected to MQTT broker")
        client.publish(TOPIC_AVAILABILITY, "online", qos=1, retain=True)
        client.subscribe(TOPIC_CMD)
    else:
        print(f"Failed to connect, return code {rc}")


# Funtion to get Commands via TOPIC_CMD
def on_message(client, userdata, msg):

    # T5 Topic: postureguard/cmd
    if msg.topic == TOPIC_CMD:
        try:
           payload = json.loads(msg.payload.decode())
           if payload.get("cmd") == "RECALIBRATE":
               print("Command received: RECALIBRATE. Starting recalibration process...")

                # We add calibration logic here. For now, we just print a message.

               print("Recalibration process completed.")
    
        except Exception as e:
              print(f"Error processing command: {e}")


client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, CLIENT_ID)
client.username_pw_set(USERNAME, PASSWORD)
# client.tls_set() # Required for HiveMQ Cloud TLS (port 8883)

# LWT (Last Will and Testament) to notify when the client goes offline
client.will_set(TOPIC_AVAILABILITY, "offline", qos=1, retain=True)
client.on_connect = on_connect
client.on_message = on_message

client.connect(BROKER, PORT, 60)
client.loop_start()

try:
    while True:

        # Send active status to test active status in MQTT broker
        status_payload = json.dumps({"V": 1, "status": "ACTIVE", "ts": int(time.time())})
        client.publish(TOPIC_STATUS, status_payload, qos=1, retain=True)

        # Send Bad posture status to test in MQTT broker
        posture_payload = json.dumps({"V": 1, "posture": "BAD", "reason": "HEAD_DEOP", "ts": int(time.time())})
        client.publish(TOPIC_POSTURE, posture_payload, qos=1, retain=True)

        print("Heartbeat published...")
        time.sleep(10) # HEARTBEAT_S (S = SLEEP)

except KeyboardInterrupt:
    print("Disconnecting...")
    client.publish(TOPIC_AVAILABILITY, "offline", qos=1, retain=True)
    client.disconnect()
    client.loop_stop()
    print("Disconnected.")