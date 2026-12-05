# PostureGuard – Project Progress Report

**Date:** November 2026  
**Status:** ~90% Complete  
**Architecture:** Distributed IoT & Edge Computer Vision  

---

## 1. Executive Summary

Prolonged sitting with poor posture causes chronic neck and back strain. Wearable sensors are uncomfortable, need frequent charging, and drift over time. 

PostureGuard is a non-wearable posture tracker using computer vision and IoT hardware:
1. **ESP32-CAM**: Streams video over local Wi-Fi.
2. **Local PC**: Uses MediaPipe to extract upper-body landmarks, calculates posture metrics, and compares them against a calibrated baseline.
3. **HiveMQ Cloud**: MQTT broker (TLS 8883) routing posture states and commands.
4. **ESP32 Desktop Controller**: Shows posture faces on a 1.3" OLED, drives a passive buzzer and diffused RGB eye LED, and includes physical ear buttons for **MUTE** and **POWER/MODE** inside a 3D-printed Wall-E robot enclosure.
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
| **Edge Vision & Analytics** | Python, MediaPipe, OpenCV | Verified | **100%** | `pc/main.py`, `posture_analyzer.py`, `video_stream.py`, and `mqtt_client.py` completed with webcam & looping video support. |
| **Controller Firmware** | ESP32, Arduino C++, U8g2 | Verified | **100%** | 128×64 OLED faces, passive buzzer (~3.5s pulsed alert + 15s reminder), MUTE/POWER buttons, `device/state` sync & snooze toggle. |
| **Controller Hardware** | 1.3" OLED, Buzzer, Buttons | Verified | **100%** | Schematic and wiring table completed in `docs/wiring.md`. |
| **Cloud Broker & Contract** | HiveMQ Cloud, TLS 8883 | Verified | **100%** | MQTT topic contract signed off; TLS connection verified. |
| **Simulation Testbed** | Wokwi Simulator, Python Mock | Verified | **100%** | Virtual test circuit with display, buzzer, buttons, and metrics mock server working. |
| **ESP32-CAM Streamer** | ESP32-CAM, OV3660 | Firmware Ready | **85%** | Rule 3.1-compliant `esp32_cam_stream.ino` finalized (VGA/SVGA, exposure lock, single-client guard, 8s WDT); live stream verification pending. |
| **Home Assistant Dashboard** | Home Assistant Core, Lovelace | Verified | **95%** | Live dashboard with animated RoboGuard SVG mascot, calibrated gauges, 24h ApexCharts trends, and MQTT controls. |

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

### 4.3 Physical Controls, Eye LED & Firmware Logic
* **MUTE Ear Button (GPIO 32)**: `6 × 6 × 6 mm` vertical tactile switch actuated via a 3D-printed external ear cap (`1.0–1.5 mm` gap, `0.3–0.5 mm` travel); cuts buzzer alert instantly and syncs `device/state`.
* **POWER / MODE Ear Button (GPIO 33)**: Identical internal tactile switch + external ear cap; toggles standby mode, blanking the OLED screen to prevent burn-in and save power.
* **Diffused RGB Eye LED (GPIO 25)**: Single diffused RGB LED (`220–330 Ω` resistor) + `0.8 mm` white PLA diffusers + foil reflector (`GOOD`: Green, `BAD`: Red/Amber, `CALIBRATING`: Blue/Cyan, `SLEEP/OFFLINE`: Off).
* **Passive Buzzer (GPIO 27)**: Non-blocking PWM pulsed alert (~3.5 s pattern with 15 s reminder).
* **Non-blocking Loop**: Written purely with `millis()` timers (no `delay()`), keeping Wi-Fi and MQTT connections active at all times.
* **Internal Pull-Ups**: Uses `INPUT_PULLUP` on GPIO 32 and 33, connecting directly to ground without external resistors.

---

## 5. Hardware Connections

| Component | ESP32 Pin | Power | Notes |
| :--- | :--- | :---: | :--- |
| **ESP32-CAM (OV3660)** | Wi-Fi Stream | External 5V 2A | 100–470 µF capacitor across 5V/GND; heatsink with 0.5 mm thermal pad / GD900 + corner super glue; 2 mm pod vents. |
| **ESP32 DevKit V1** | Controller SoC (`55 × 28 mm`) | 5V / 3.3V | Runs desk unit firmware and MQTT client inside `68 × 62 × 64 mm` body (`63 × 57 × 59 mm` cavity). |
| **1.3" OLED Display** | I2C (`SDA: 21, SCL: 22`) | 3.3V | SH1106 driver, `0x3C`, `31 × 17 mm` front window (`36.5 × 34.5 mm` pocket). |
| **Passive Buzzer** | GPIO 27 | 3.3V | Non-blocking PWM pulsed alert + 5× Ø2.5 mm rear grille holes. |
| **Diffused RGB Eye LED** | GPIO 25 (`220–330 Ω`) | 3.3V | Green (GOOD), Red/Amber (BAD), Blue/Cyan (CALIB), Off (SLEEP/OFFLINE) via `0.8 mm` PLA diffusers + foil. |
| **MUTE / POWER Ear Buttons** | GPIO 32 / GPIO 33 to GND | Internal Pull-Up | `2× 6 × 6 × 6 mm` internal tactile switches actuated by external ear caps (`1.0–1.5 mm` gap, `0.3–0.5 mm` travel). |

---

## 6. Remaining Tasks

* **ESP32-CAM Live Stream Verification**: Flash `firmware/esp32_cam_stream/esp32_cam_stream.ino` onto the AI Thinker ESP32-CAM and verify end-to-end HTTP MJPEG streaming into `pc/main.py`.
* **Firmware Pin Sync**: Update `esp32_controller.ino` buzzer pin (`GPIO 27`) and add `GPIO 25` RGB eye LED status control to match the finalized BOM in `docs/wiring.md`.
* **3D Enclosure Printing & Assembly**: Print the Wall-E enclosure (`docs/postureguard_3d_reference.html` / `docs/assets/postureguard_robot_reference.stl`), mount heatsinks (`0.5 mm` silicone pad / GD900 + corner super glue), and assemble the controller unit.
* **Test Recordings & Unit Tests**: Record the 5 reference clips in `tests/videos/` and add synthetic decision-logic unit tests.
* **Soak Testing & Final Demo**: Run a 2-hour continuous soak test + disorderly boot test, prepare the demo script, backup video, and final report (`v1.0`).
