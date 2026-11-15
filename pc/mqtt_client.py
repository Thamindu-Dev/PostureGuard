import os
import json
import paho.mqtt.client as mqtt
import time
import logging
from pathlib import Path
from dotenv import load_dotenv
from typing import List, Optional, Callable, Union

# Logging configuration
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

class PostureGuardMQTT:
    def __init__(self):
        env_path = Path(__file__).resolve().parent / ".env"
        if env_path.exists():
            load_dotenv(dotenv_path=env_path)
        else:
            load_dotenv()

        # Defined and initialised global variables from .env file
        self.broker = os.getenv("MQTT_BROKER", "CLUSTER_ID.s1.eu.hivemq.cloud")
        self.port = int(os.getenv("MQTT_PORT", 8883))
        self.client_id = os.getenv("MQTT_CLIENT_ID", "postureguard-pipeline")
        self.username = os.getenv("MQTT_USERNAME", "username")
        self.password = os.getenv("MQTT_PASSWORD", "password")

        # MQTT Topics
        self.t1_status = "postureguard/status"
        self.t2_posture = "postureguard/posture"
        self.t3_metrics = "postureguard/metrics"
        self.t4_availability = "postureguard/pipeline/availability"
        self.t5_cmd = "postureguard/cmd"

        # variables for callback functions
        self.on_recalibrate_callback: Optional[Callable[[], None]] = None

        # Creating MQTT client
        self.client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION1, self.client_id)
        self.client.username_pw_set(self.username, self.password)
        if self.port == 8883:
            self.client.tls_set()  # Required for HiveMQ Cloud TLS (port 8883)

        # LWT (Last Will and Testament) to notify when the client goes offline
        self.client.will_set(self.t4_availability, "offline", qos=1, retain=True)

        self.client.on_connect = self.on_connect
        self.client.on_message = self.on_message

    # on_connect callback function.
    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            logger.info("Connected to MQTT broker")
            client.publish(self.t4_availability, "online", qos=1, retain=True)
            client.subscribe(self.t5_cmd)
        else:
            logger.error(f"Failed to connect, return code {rc}")

    # on_message callback function.
    def on_message(self, client, userdata, msg):
        if msg.topic == self.t5_cmd:
            try:
                payload = json.loads(msg.payload.decode())
                if payload.get("cmd") == "RECALIBRATE" and self.on_recalibrate_callback:
                    logger.info("Command received: RECALIBRATE. Triggering recalibration callback...")
                    self.on_recalibrate_callback()
            except Exception as e:
                logger.error(f"Error processing command: {e}")

    # connect_and_start function.
    def connect_and_start(self):
        self.client.connect(self.broker, self.port, 60)
        self.client.loop_start()

    # stop function.
    def stop(self):
        self.client.publish(self.t4_availability, "offline", qos=1, retain=True)
        time.sleep(1)  # Ensure the message is sent before disconnecting
        self.client.loop_stop()
        self.client.disconnect()
        logger.info("Disconnected from MQTT broker")

    # ------ Functions for Computer Vision (CV) Pipeline ------

    # T1: publish_status function.
    def publish_status(self, status: str, reason: Optional[str] = None):
        """T1: Publish system status (CALIBRATING, ACTIVE, SLEEP)."""
        payload = {"v": 1, "status": status, "ts": int(time.time())}
        if reason:
            payload["reason"] = reason
        self.client.publish(self.t1_status, json.dumps(payload), qos=1, retain=True)
        logger.info(f"Published status: {payload}")

    # T2: publish_posture function.
    def publish_posture(self, posture: str, reason: Optional[Union[str, List[str]]] = None):
        """T2: Publish posture information (GOOD, BAD, UNKNOWN) with reasons."""
        payload = {"v": 1, "posture": posture, "ts": int(time.time())}
        if reason and posture == "BAD":
            if isinstance(reason, list):
                payload["reasons"] = reason
                if reason:
                    payload["reason"] = reason[0]
            else:
                payload["reason"] = reason
                payload["reasons"] = [reason]
        self.client.publish(self.t2_posture, json.dumps(payload), qos=1, retain=True)
        logger.info(f"Published posture: {payload}")

    # T3: publish_metrics function.
    def publish_metrics(self, lean_in: float, head_drop: float, shoulder_tilt_deg: float, visibility: float, fps: float):
        """T3: Publish metrics information (NO RETAIN)."""
        payload = {
            "v": 1,
            "lean_in": round(lean_in, 3),
            "head_drop": round(head_drop, 3),
            "shoulder_tilt_deg": round(shoulder_tilt_deg, 1),
            "visibility": round(visibility, 2),
            "fps": round(fps, 1),
            "ts": int(time.time())
        }
        self.client.publish(self.t3_metrics, json.dumps(payload), qos=1, retain=False)
