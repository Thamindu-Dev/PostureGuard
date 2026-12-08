# PostureGuard – Project Progress Report

**Date:** December 2026  
**Status:** 100% Complete — End-to-End Tested & Successfully Presented  
**Architecture:** Distributed IoT & Edge Computer Vision  

---

## 1. Executive Summary

Prolonged sitting with poor posture causes chronic neck and back strain. Wearable sensors are uncomfortable, need frequent charging, and drift over time. 

PostureGuard is a non-wearable posture tracker using computer vision and IoT hardware:
1. **ESP32-CAM**: Streams video over local Wi-Fi.
2. **Local PC**: Uses MediaPipe to extract upper-body landmarks, calculates posture metrics, and compares them against a calibrated baseline.
3. **HiveMQ Cloud**: MQTT broker (TLS 8883) routing posture states and commands.
4. **ESP32 Desktop Controller**: Shows posture faces on an inverted 1.3" SH1106 OLED (`U8G2_R2`), drives a passive buzzer (`GPIO 26`), dual parallel 5050 RGB eye LED modules (`GPIO 25/27/14`), and a physical ear button for **POWER/STANDBY** (`GPIO 33`) inside a 3D-printed Wall-E robot enclosure, with remote **MUTE/SNOOZE** via Home Assistant.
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
| **Edge Vision & Analytics** | Python, MediaPipe, OpenCV | Verified | **100%** | `pc/main.py`, `posture_analyzer.py`, `video_stream.py`, and `mqtt_client.py` completed and verified end-to-end. |
| **Controller Firmware** | ESP32, Arduino C++, U8g2 | Verified | **100%** | 180°-rotated (`U8G2_R2`) 128×64 OLED faces, passive buzzer (`GPIO 26`, ~3.45s pulsed alert + 15s reminder), 2× parallel 5050 RGB eye LEDs (`GPIO 25/27/14`), `POWER` ear button (`GPIO 33`), `device/state` sync & MQTT mute/snooze. |
| **Controller Hardware** | 1.3" OLED, Buzzer, RGB Eyes, Button | Verified | **100%** | Assembled and verified inside the 3D-printed Wall-E enclosure per `docs/wiring.md`. |
| **Cloud Broker & Contract** | HiveMQ Cloud, TLS 8883 | Verified | **100%** | MQTT topic contract signed off; TLS connection and startup retained-command guard verified. |
| **Simulation Testbed** | Wokwi Simulator, Python Mock | Verified | **100%** | Virtual test circuit with display, buzzer, buttons, and metrics mock server working. |
| **ESP32-CAM Streamer** | ESP32-CAM, OV3660 | Verified | **100%** | Rule 3.1-compliant `esp32_cam_stream.ino` flashed and verified with live HTTP MJPEG streaming into `pc/main.py`. |
| **Home Assistant Dashboard** | Home Assistant Core, Lovelace | Verified | **100%** | Live dashboard with animated RoboGuard SVG mascot, calibrated gauges, 24h ApexCharts trends, and MQTT `MUTE`/`SNOOZE`/`RECALIBRATE` controls. |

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

### 4.3 Physical Controls, Eye LEDs & Firmware Logic
* **POWER / STANDBY Ear Button (GPIO 33)**: `6 × 6 × 6 mm` vertical tactile switch actuated via a 3D-printed external ear cap (`1.0–1.5 mm` gap, `0.3–0.5 mm` travel); toggles standby mode, blanking the OLED screen and turning off the RGB eyes to prevent burn-in and save power. (`MUTE` and `SNOOZE` are controlled remotely via Home Assistant MQTT; physical `BTN_MUTE` on `GPIO 32` was removed.)
* **2× LED 5050 RGB Modules 3.3V (`GPIO 25` R / `GPIO 27` G / `GPIO 14` B)**: Wired in parallel behind `0.8 mm` white PLA eye diffusers (`GOOD`: Green, `BAD`: Red, `CALIBRATING`: Blue, `SLEEP/OFFLINE`: Off).
* **Passive Buzzer (GPIO 26)**: Non-blocking PWM pulsed alert (~3.45 s pattern with 15 s reminder).
* **Inverted OLED Support (`U8G2_R2`)**: 1.3" SH1106 I2C OLED mounted upside down inside the enclosure and rotated 180° in firmware.
* **Non-blocking Loop**: Written purely with `millis()` timers (no `delay()`), keeping Wi-Fi and MQTT connections active at all times.
* **Internal Pull-Ups**: Uses `INPUT_PULLUP` on `GPIO 33`, connecting directly to ground without external resistors.

---

## 5. Hardware Connections

| Component | ESP32 Pin | Power | Notes |
| :--- | :--- | :---: | :--- |
| **ESP32-CAM (OV3660)** | Wi-Fi Stream | External 5V 2A | 100–470 µF capacitor across 5V/GND; heatsink with 0.5 mm thermal pad / GD900 + corner super glue; 2 mm pod vents. |
| **ESP32 DevKit V1** | Controller SoC (`55 × 28 mm`) | 5V / 3.3V | Runs desk unit firmware and MQTT client inside `68 × 62 × 64 mm` body (`63 × 57 × 59 mm` cavity). |
| **1.3" OLED Display** | I2C (`SDA: 21, SCL: 22`) | 3.3V | SH1106 driver, `0x3C`, `U8G2_R2` 180° rotation, `31 × 17 mm` front window (`36.5 × 34.5 mm` pocket). |
| **Passive Buzzer** | GPIO 26 | 3.3V | Non-blocking PWM pulsed alert + 5× Ø2.5 mm rear grille holes. |
| **2× LED 5050 RGB Modules** | `R: 25, G: 27, B: 14` | 3.3V | Wired in parallel behind `0.8 mm` PLA diffusers (`GOOD`: Green, `BAD`: Red, `CALIB`: Blue, `SLEEP`: Off). |
| **POWER / STANDBY Ear Button** | GPIO 33 to GND | Internal Pull-Up | `6 × 6 × 6 mm` internal tactile switch actuated by external ear cap (`1.0–1.5 mm` gap, `0.3–0.5 mm` travel). |

---

## 6. Completion & Presentation Summary

* **End-to-End Integration Testing:** Completed full-system testing across live ESP32-CAM HTTP MJPEG streaming, MediaPipe posture calibration/detection, encrypted HiveMQ Cloud MQTT telemetry, physical Wall-E OLED/RGB/buzzer feedback, and Home Assistant dashboard logging.
* **Presentation Day Success:** Delivered a live demonstration on presentation day with zero hardware or network failures, making a strong impression with both the edge-CV pipeline and the custom 3D-printed Wall-E enclosure.
