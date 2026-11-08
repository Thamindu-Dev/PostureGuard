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
# BROKER = os.getenv("MQTT_BROKER", "CLUSTER_ID.s1.eu.hivemq.cloud")
# PORT = int(os.getenv("MQTT_PORT", 8883)) # HiveMQ Cloud TLS port
# CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "postureguard-pipeline")
# USERNAME = os.getenv("MQTT_USERNAME", "username")
# PASSWORD = os.getenv("MQTT_PASSWORD", "password") 

# MQTT Configuration for Wokwi Testing
BROKER = "broker.hivemq.com"
PORT = 1883
CLIENT_ID = "postureguard-pipeline-tester"
USERNAME = ""
PASSWORD = ""


# MQTT Topics
TOPIC_STATUS = "postureguard/status" # publish alerts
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

    if msg.topic == TOPIC_CMD:
        try:
            payload = json.loads(msg.payload.decode())

            if payload.get("cmd") == "RECALIBRATE":

                print("[CMD] Received RECALIBRATE -> Publishing CALIBRATING status")

                # 1. Publish CALIBRATING
                cal_payload = json.dumps({
                    "v": 1,
                    "status": "CALIBRATING",
                    "reason": "MANUAL",
                    "ts": int(time.time())
                })

                client.publish(
                    TOPIC_STATUS,
                    cal_payload,
                    qos=1,
                    retain=True
                )

                # 2. Wait 5 seconds
                time.sleep(5)

                # 3. Return to ACTIVE status
                client.publish(
                    TOPIC_STATUS,
                    json.dumps({
                        "v": 1,
                        "status": "ACTIVE",
                        "ts": int(time.time())
                    }),
                    qos=1,
                    retain=True
                )

                # 4. Publish GOOD posture
                client.publish(
                    TOPIC_POSTURE,
                    json.dumps({
                        "v": 1,
                        "posture": "GOOD",
                        "ts": int(time.time())
                    }),
                    qos=1,
                    retain=True
                )

                print("[CMD] Calibration completed -> Published ACTIVE & GOOD")

        except Exception as e:
            print(f"Error processing command: {e}")
    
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

         
try:
    while True:

        print("\n========== POSTUREGUARD TEST MENU ==========")
        print("1. Send GOOD Posture")
        print("2. Send BAD Posture (Head drop)")
        print("3. Send BAD Posture (Lean in)")
        print("4. Send CALIBRATING")
        print("5. Send SLEEP")
        print("6. Send MUTE Command")
        print("q. Disconnect & Exit")
        print("============================================")

        choice = input("Enter your choice: ").strip().lower()

        # Option 1: GOOD Posture
        if choice == "1":

            status_payload = json.dumps({
                "v": 1,
                "status": "ACTIVE",
                "ts": int(time.time())
            })

            posture_payload = json.dumps({
                "v": 1,
                "posture": "GOOD",
                "ts": int(time.time())
            })

            client.publish(TOPIC_STATUS, status_payload, qos=1, retain=True)
            client.publish(TOPIC_POSTURE, posture_payload, qos=1, retain=True)

            print("GOOD posture published!")

        # Option 2: BAD Posture - Head Drop
        elif choice == "2":

            status_payload = json.dumps({
                "v": 1,
                "status": "ACTIVE",
                "ts": int(time.time())
            })

            posture_payload = json.dumps({
                "v": 1,
                "posture": "BAD",
                "reasons": ["HEAD_DROP"],
                "ts": int(time.time())
            })

            client.publish(TOPIC_STATUS, status_payload, qos=1, retain=True)
            client.publish(TOPIC_POSTURE, posture_payload, qos=1, retain=True)

            print("BAD posture (HEAD_DROP) published!")

        # Option 3: BAD Posture - Lean In
        elif choice == "3":

            status_payload = json.dumps({
                "v": 1,
                "status": "ACTIVE",
                "ts": int(time.time())
            })

            posture_payload = json.dumps({
                "v": 1,
                "posture": "BAD",
                "reasons": ["LEAN_IN"],
                "ts": int(time.time())
            })

            client.publish(TOPIC_STATUS, status_payload, qos=1, retain=True)
            client.publish(TOPIC_POSTURE, posture_payload, qos=1, retain=True)

            print("BAD posture (LEAN_IN) published!")

        # Option 4: CALIBRATING
        elif choice == "4":

            status_payload = json.dumps({
                "v": 1,
                "status": "CALIBRATING",
                "ts": int(time.time())
            })

            client.publish(TOPIC_STATUS, status_payload, qos=1, retain=True)

            print("CALIBRATING status published!")

        # Option 5: SLEEP
        elif choice == "5":

            status_payload = json.dumps({
                "v": 1,
                "status": "SLEEP",
                "ts": int(time.time())
            })

            client.publish(TOPIC_STATUS, status_payload, qos=1, retain=True)

            print("SLEEP status published!")

        # Option 6: MUTE Command
        elif choice == "6":

            command_payload = json.dumps({
                "cmd": "MUTE",
                "value": True
            })

            client.publish(TOPIC_CMD, command_payload, qos=1)

            print("MUTE command published!")

        # Exit
        elif choice == "q":

            print("Disconnecting...")

            client.publish(
                TOPIC_AVAILABILITY,
                "offline",
                qos=1,
                retain=True
            )

            client.disconnect()
            client.loop_stop()

            print("Disconnected successfully!")
            break

        else:
            print("Invalid choice! Please try again.")

except KeyboardInterrupt:

    print("\nDisconnecting...")

    client.publish(
        TOPIC_AVAILABILITY,
        "offline",
        qos=1,
        retain=True
    )

    client.disconnect()
    client.loop_stop()

    print("Disconnected successfully!")
