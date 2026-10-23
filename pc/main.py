from mqtt_client import PostureGuardMQTT
import time

# Create mqtt client
mqtt = PostureGuardMQTT()

# What happen when receved RECALIBRATE command from Home Assistant (HA)
def start_calibration():
    print("CV System is restarting calibration...") # CV means Computer Vision
    mqtt.publish_status("CALIBRATING", "MANUAL")

mqtt.on_recalibrate_callback = start_calibration

# Connect
mqtt.connect_and_start()

# Mediapipe Loop
try:
    mqtt.publish_status("ACTIVE")
    while True:

        
        # Calculations goes here
        
        time.sleep(5) # HEARTBEAT
except KeyboardInterrupt:
    mqtt.stop()