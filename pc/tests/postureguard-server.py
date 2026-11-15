import os
import json
import time
import math
import random
from pathlib import Path
from dotenv import load_dotenv
import paho.mqtt.client as mqtt

# Load .env configuration from pc/.env or environment
env_path = Path(__file__).resolve().parent.parent / ".env"
if env_path.exists():
    load_dotenv(dotenv_path=env_path)
else:
    load_dotenv()

# MQTT Configuration (Defaults to .env / HiveMQ Cloud, fallback to Wokwi public broker)
BROKER = os.getenv("MQTT_BROKER", "broker.hivemq.com")
PORT = int(os.getenv("MQTT_PORT", 1883))
CLIENT_ID = os.getenv("MQTT_CLIENT_ID", "postureguard-pipeline-tester")
USERNAME = os.getenv("MQTT_USERNAME", "")
PASSWORD = os.getenv("MQTT_PASSWORD", "")

# MQTT Topics
TOPIC_STATUS = "postureguard/status"
TOPIC_POSTURE = "postureguard/posture"
TOPIC_METRICS = "postureguard/metrics"
TOPIC_AVAILABILITY = "postureguard/pipeline/availability"
TOPIC_CMD = "postureguard/cmd"

def on_connect(client, userdata, flags, rc):
    if rc == 0:
        print(f"[MQTT] Connected successfully to {BROKER}:{PORT}")
        client.publish(TOPIC_AVAILABILITY, "online", qos=1, retain=True)
        client.subscribe(TOPIC_CMD)
    else:
        print(f"[MQTT] Failed to connect, return code {rc}")

def on_message(client, userdata, msg):
    if msg.topic == TOPIC_CMD:
        try:
            payload = json.loads(msg.payload.decode())
            if payload.get("cmd") == "RECALIBRATE":
                print("[CMD] Received RECALIBRATE -> Publishing CALIBRATING status...")

                # 1. Publish CALIBRATING
                cal_payload = json.dumps({
                    "v": 1,
                    "status": "CALIBRATING",
                    "reason": "MANUAL",
                    "ts": int(time.time())
                })
                client.publish(TOPIC_STATUS, cal_payload, qos=1, retain=True)

                # 2. Wait 5 seconds simulation window
                time.sleep(5)

                # 3. Return to ACTIVE status
                client.publish(
                    TOPIC_STATUS,
                    json.dumps({"v": 1, "status": "ACTIVE", "ts": int(time.time())}),
                    qos=1,
                    retain=True
                )

                # 4. Publish GOOD posture
                client.publish(
                    TOPIC_POSTURE,
                    json.dumps({"v": 1, "posture": "GOOD", "ts": int(time.time())}),
                    qos=1,
                    retain=True
                )
                print("[CMD] Calibration completed -> Published ACTIVE & GOOD")
        except Exception as e:
            print(f"[ERROR] Processing command: {e}")

# Setup MQTT Client
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, CLIENT_ID)
if USERNAME:
    client.username_pw_set(USERNAME, PASSWORD)

# Step 2: Auto-enable TLS for port 8883 (HiveMQ Cloud)
if PORT == 8883:
    client.tls_set()

# LWT (Last Will and Testament)
client.will_set(TOPIC_AVAILABILITY, "offline", qos=1, retain=True)
client.on_connect = on_connect
client.on_message = on_message

print(f"[MQTT] Connecting to {BROKER}:{PORT}...")
client.connect(BROKER, PORT, 60)
client.loop_start()

# Helper function to avoid repeating publish code
def publish_test_state(status="ACTIVE", posture=None, reasons=None, lean_in=1.0, head_drop=1.0, shoulder_tilt_deg=0.0, fps=30.0):
    ts = int(time.time())
    status_payload = json.dumps({"v": 1, "status": status, "ts": ts})
    client.publish(TOPIC_STATUS, status_payload, qos=1, retain=True)

    if posture:
        p_data = {"v": 1, "posture": posture, "ts": ts}
        if reasons:
            p_data["reasons"] = reasons
        client.publish(TOPIC_POSTURE, json.dumps(p_data), qos=1, retain=True)

    if status == "ACTIVE":
        metrics_payload = json.dumps({
            "v": 1,
            "lean_in": round(lean_in, 3),
            "head_drop": round(head_drop, 3),
            "shoulder_tilt_deg": round(shoulder_tilt_deg, 1),
            "visibility": 0.95,
            "fps": round(fps, 1),
            "ts": ts
        })
        client.publish(TOPIC_METRICS, metrics_payload, qos=1, retain=True)

    print(f">> Sent: Status={status} | Posture={posture} ({reasons or ''}) | LeanIn={lean_in} HeadDrop={head_drop} Tilt={shoulder_tilt_deg}° FPS={fps}")

try:
    while True:
        print("\n========== POSTUREGUARD TEST MENU ==========")
        print("1. Send GOOD Posture (Metrics: 1.0, 1.0, 0.0°)")
        print("2. Send BAD Posture (Head drop: 0.70)")
        print("3. Send BAD Posture (Lean in: 1.30)")
        print("4. Send CALIBRATING")
        print("5. Send SLEEP")
        print("6. Send MUTE Command")
        print("7. Stream Live Posture Simulation (15 seconds)")
        print("q. Disconnect & Exit")
        print("============================================")

        choice = input("Enter your choice: ").strip().lower()

        if choice == "1":
            publish_test_state(status="ACTIVE", posture="GOOD", lean_in=1.0, head_drop=1.0, shoulder_tilt_deg=0.5, fps=30.0)
        elif choice == "2":
            publish_test_state(status="ACTIVE", posture="BAD", reasons=["HEAD_DROP"], lean_in=1.02, head_drop=0.70, shoulder_tilt_deg=1.5, fps=30.0)
        elif choice == "3":
            publish_test_state(status="ACTIVE", posture="BAD", reasons=["LEAN_IN"], lean_in=1.30, head_drop=0.98, shoulder_tilt_deg=-2.0, fps=30.0)
        elif choice == "4":
            publish_test_state(status="CALIBRATING")
        elif choice == "5":
            publish_test_state(status="SLEEP")
        elif choice == "6":
            mute_payload = json.dumps({"cmd": "MUTE", "value": True})
            client.publish(TOPIC_CMD, mute_payload, qos=1)
            print(">> Sent: MUTE command published!")
        elif choice == "7":
            print("Streaming 15 seconds of simulated posture data...")
            for i in range(15):
                sim_lean = 0.95 + 0.1 * math.sin(i * 0.5)
                sim_head = 0.95 + 0.05 * (i % 2)
                sim_tilt = float(random.randint(-4, 4))
                publish_test_state(status="ACTIVE", posture="GOOD", lean_in=sim_lean, head_drop=sim_head, shoulder_tilt_deg=sim_tilt, fps=29.5)
                time.sleep(1)
            print("Live stream completed!")
        elif choice == "q":
            print("Disconnecting...")
            client.publish(TOPIC_AVAILABILITY, "offline", qos=1, retain=True)
            client.disconnect()
            client.loop_stop()
            print("Disconnected successfully!")
            break
        else:
            print("Invalid choice! Please try again.")

except KeyboardInterrupt:
    print("\nDisconnecting...")
    client.publish(TOPIC_AVAILABILITY, "offline", qos=1, retain=True)
    client.disconnect()
    client.loop_stop()
    print("Disconnected successfully!")
