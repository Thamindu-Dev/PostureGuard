# PostureGuard – Project Progress Report

**Date:** November 2026  
**Status:** ~75% Complete  
**Architecture:** Distributed IoT & Edge Computer Vision  

---

## 1. Executive Summary

Prolonged sitting with poor posture causes chronic neck and back strain. Wearable sensors are uncomfortable, need frequent charging, and drift over time. 

PostureGuard is a non-wearable posture tracker using computer vision and IoT hardware:
1. **ESP32-CAM**: Streams video over local Wi-Fi.
2. **Local PC**: Uses MediaPipe to extract upper-body landmarks, calculates posture metrics, and compares them against a calibrated baseline.
3. **HiveMQ Cloud**: MQTT broker (TLS 8883) routing posture states and commands.
4. **ESP32 Desktop Controller**: Shows posture faces on a 1.3" OLED and beeps an active buzzer, with physical buttons for **MUTE** and **POWER/STANDBY**.
5. **Home Assistant**: Records session data and daily posture compliance.

---

## 2. System Architecture

![PostureGuard Architecture](assets/roadmap1.png)

* **Tier 1 (Capture)**: ESP32-CAM streaming HTTP MJPEG video.
* **Tier 2 (Vision)**: Local PC running OpenCV and MediaPipe Pose with a drop-old frame buffer.
* **Tier 3 (Cloud)**: HiveMQ Cloud broker using encrypted TLS port 8883.
* **Tier 4 (Controller)**: ESP32 WROOM-32 with 1.3" OLED, active buzzer, and push buttons.
* **Tier 5 (Dashboard)**: Home Assistant container logging daily posture history.

---

## 3. Current Subsystem Status

| Subsystem | Tech Stack | Status | Completion | Notes |
| :--- | :--- | :---: | :---: | :--- |
| **Edge Vision & Analytics** | Python, MediaPipe, OpenCV | Working Test | **90%** | Reference pipeline tested and verified; template stubs ready in `pc/src/`. |
| **Controller Firmware** | ESP32, Arduino C++, U8g2 | Verified | **95%** | Non-blocking loop, OLED faces, 200 ms beep pulse, button debounce logic. |
| **Controller Hardware** | 1.3" OLED, Buzzer, Buttons | Verified | **100%** | Schematic and wiring table completed in `docs/wiring.md`. |
| **Cloud Broker & Contract** | HiveMQ Cloud, TLS 8883 | Verified | **100%** | MQTT topic contract signed off; TLS connection verified. |
| **Simulation Testbed** | Wokwi Simulator, Python Mock | Verified | **100%** | Virtual test circuit with display, buzzer, and buttons working. |
| **ESP32-CAM Streamer** | ESP32-CAM, OV3660 | In Progress | **60%** | Basic stream verified; streaming firmware needs completion. |
| **Home Assistant Dashboard** | Home Assistant Core, Docker | In Progress | **50%** | Docker Compose configured; sensor entity YAML drafted. |

---

## 4. Key Technical Highlights

### 4.1 Posture Metric Normalization
A single 2D camera cannot measure absolute distance. The system normalizes metrics against instantaneous shoulder width ($W$):
* **Head Drop**: Ratio of vertical nose-to-shoulder distance over shoulder width.
* **Lean-In**: Combines shoulder width changes with MediaPipe relative $Z$ depth.
* **Shoulder Tilt**: Angle between left and right shoulders to detect uneven slouching.

### 4.2 Jitter Filtering & Hysteresis
* MediaPipe runs in `VIDEO` mode with coordinate smoothing and metric EMA ($\beta = 0.80$).
* Slouch detection triggers when deviation exceeds $+15\%$ of baseline, but only resets to good when returning below $+8\%$. This prevents rapid alert toggling near the boundary.
* 5-second calibration captures baseline posture on startup, rejecting calibration if movement is too high ($\text{std} > 20\text{ px}$).

### 4.3 Physical Controls & Firmware Logic
* **MUTE Button (GPIO 32)**: Cuts buzzer alert instantly and updates display status.
* **POWER Button (GPIO 33)**: Puts device into standby, blanking the OLED screen to prevent burn-in and save power.
* **Non-blocking Loop**: Written purely with `millis()` timers (no `delay()`), keeping Wi-Fi and MQTT connections active at all times.
* **Internal Pull-Ups**: Uses `INPUT_PULLUP` on GPIO 32 and 33, connecting directly to ground without external resistors.

---

## 5. Hardware Connections

| Component | ESP32 Pin | Power | Notes |
| :--- | :--- | :---: | :--- |
| **ESP32-CAM** | Wi-Fi Stream | External 5V 2A | 100–470 µF capacitor across 5V/GND; heatsink required. |
| **ESP32 Dev Board** | Controller SoC | 5V / 3.3V | Runs desk unit firmware and MQTT client. |
| **1.3" OLED Display** | I2C (SDA: 21, SCL: 22) | 3.3V | SH1106 driver, address `0x3C`. |
| **Active Buzzer** | GPIO 26 | 3.3V / 5V | 200 ms pulse per alert. |
| **MUTE Button** | GPIO 32 to GND | Internal Pull-Up | Active LOW, debounced in code. |
| **POWER Button** | GPIO 33 to GND | Internal Pull-Up | Active LOW, toggles standby mode. |

---

## 6. Remaining Tasks

* **Finalize CV MediaPipe Code**: The reference test pipeline in `pc/cv_backup/` works sharply. The CV developer needs to complete and verify their modular implementation in `pc/src/posture_analyzer.py` and `pc/src/video_stream.py`.
* **Complete ESP32-CAM Firmware**: Finish and flash `firmware/esp32_cam_stream/esp32_cam_stream.ino` to provide a stable, long-running HTTP MJPEG stream over local Wi-Fi.
* **Physical Assembly**: Attach the heatsink to the ESP32-CAM and mount the controller breadboard with display and buttons into a desk enclosure.
* **Home Assistant Setup**: Finalize MQTT sensor entity YAML templates and add posture trend cards to the dashboard.
* **Soak Testing**: Run a 2-hour continuous test on physical hardware to check thermal stability, memory use, and auto-reconnect handling.
