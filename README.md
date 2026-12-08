# 🪑 Posture Guard

**A non-wearable, computer-vision-based posture monitoring system built on ESP32, MediaPipe and HiveMQ Cloud MQTT broker.**

Posture Guard watches you through a low-cost ESP32-CAM, analyses your posture on a local PC with MediaPipe Pose, and – when poor posture persists – instantly nudges you with a **sad-face display and a buzzer** on a separate ESP32 board. Video streaming runs over local Wi-Fi, and messaging communicates securely over **HiveMQ Cloud**.

> 🎓 **University group project – IoT & Computer Vision.**  
> ✅ **Project Status:** **100% Complete** — End-to-end tested and successfully presented (December 2026).

---

## Table of Contents

1. [Features](#-features)
2. [System Architecture](#-system-architecture)
3. [Hardware](#-hardware)
4. [Software Stack](#-software-stack)
5. [How Posture Detection Works](#-how-posture-detection-works)
6. [MQTT Topics & Payloads](#-mqtt-topics--payloads)
7. [Repository Structure](#-repository-structure)
8. [Setup Instructions](#-setup-instructions)
9. [Usage](#-usage)
10. [Troubleshooting](#-troubleshooting)
11. [Project Roadmap](#-project-roadmap)
12. [Team](#-team)
13. [License](#-license)

---

## ✨ Features

- **Non-wearable** – nothing to strap on; just sit in front of the camera.
- **Three-factor posture analysis** designed to overcome the limits of a frontal 2D camera:
  - **Depth tracking (Z-axis)** – nose distance to the camera (leaning in).
  - **Head drop (Y-axis)** – vertical compression between the nose and shoulder midpoint.
  - **Shoulder tilt** – angle between left and right shoulders (leaning sideways).
- **5-second auto-calibration** – captures your personal baseline when you sit down.
- **Debounced alerts** – feedback only fires after poor posture is detected _continuously_, avoiding false alarms.
- **Real-time hardware feedback** – pixel/emoji happy/sad face on a 1.3" 128×64 White I2C OLED display + active buzzer.
- **Presence detection & auto-sleep** – no landmarks for 60 s → display cleared; wakes automatically when you return.
- **Home Assistant dashboard** – logs posture state and device status via MQTT.
- **Cloud messaging via HiveMQ Cloud** – encrypted telemetry over TLS (port 8883) enables distributed team testing.

---

## 🏗 System Architecture

![Posture Guard System Architecture](docs/assets/posture_detector_wireframe.png)

> 📐 _Editable diagram source: [`docs/assets/posture_detector_wireframe.drawio`](docs/assets/posture_detector_wireframe.drawio)_

**Data flow**

1. The **ESP32-CAM** captures frames and serves them as an HTTP MJPEG stream (it does _nothing else_).
2. The **Python pipeline** on the PC reads the stream, runs MediaPipe Pose, and computes posture metrics.
3. The pipeline publishes the resulting **state** to the **HiveMQ Cloud** broker over TLS.
4. The **ESP32 Dev Board** subscribes over TLS and drives the **display** and **buzzer**.
5. **Home Assistant** subscribes to the same topics to log history and show live status.

---

## 🔧 Hardware

| Component                                               | Role                                                                                                             |
| ------------------------------------------------------- | ---------------------------------------------------------------------------------------------------------------- |
| **ESP32-CAM (OV3660, 3 MP)**                            | Captures and streams video over HTTP – nothing else                                                              |
| **ESP32-CAM Adapter Board (MB Shield)**                 | Easy USB flashing and stable power for the ESP32-CAM                                                             |
| **ESP32 DevKit V1 (WROOM-32, `55 × 28 mm`)**            | MQTT receiver and hardware controller                                                                            |
| **1.3" OLED Display Module (128×64, White, I2C / IIC)** | Shows pixel/emoji happy & sad faces (`SDA: GPIO 21`, `SCL: GPIO 22`, 180° rotated via `U8G2_R2`) |
| **Passive buzzer (`GPIO 26`)**                          | Non-blocking PWM pulsed audible alert (~3.45 s pattern, 15 s reminder)                            |
| **2× LED 5050 RGB Module 3.3V (`GPIO 25 / 27 / 14`)**    | Wired in parallel behind `0.8 mm` diffusers (`GOOD`: Green, `BAD`: Red, `CALIB`: Blue, `SLEEP`: Off) |
| **1× `6 × 6 × 6 mm` Tactile Push Button (`GPIO 33`)**    | Side "ear" **POWER / STANDBY** control (`INPUT_PULLUP`); `MUTE` & `SNOOZE` handled via Home Assistant MQTT |
| **5 V / 2 A external power supply**                     | Stable power for the ESP32 boards                                                                                |
| **Heatsink(s) + `0.5 mm` Silicone Pad / GD900 Grease**  | Thermal dissipation for ESP32-CAM & main ESP32 metal shields (corner-secured with super glue + `2 mm` pod vents) |
| **3D-Printed Wall-E Enclosure (`110 × 96 × 132 mm`)**   | Wide rectangular head, `36 × 32 × 8 mm` neck block (`Ø 12 mm` bore), `68 × 62 × 64 mm` body, Wall-E treads       |

> ⚡ **Power note:** Streaming video draws bursts of current. Use a quality **5 V 2 A** supply (not a weak USB port) and fit a **heatsink** on the ESP32-CAM to avoid brown-outs, resets and thermal throttling.

> 📝 _A servo motor was considered earlier and has been removed from the project scope._

### Wiring

![Posture Guard Circuit Diagram](docs/assets/posture_detector_circuit.png)

> 🔌 _Full pin assignments, breadboard wiring, and electrical specifications are documented in [`docs/wiring.md`](docs/wiring.md). Editable schematic source: [`docs/assets/posture_detector_circuit.ckt`](docs/assets/posture_detector_circuit.ckt)._

---

## 💻 Software Stack

| Layer               | Technology                                                           |
| ------------------- | -------------------------------------------------------------------- |
| Video capture       | ESP32-CAM firmware (Arduino/C++, HTTP MJPEG server)                  |
| Computer vision     | Python 3.10–3.12, OpenCV, MediaPipe Pose, NumPy                      |
| Messaging           | HiveMQ Cloud (MQTT broker over TLS, port 8883), paho-mqtt            |
| Hardware controller | Arduino/C++ on ESP32 Dev Board (MQTT client, display driver, buzzer) |
| Dashboard           | Home Assistant (MQTT integration)                                    |

---

## 🧠 How Posture Detection Works

A frontal 2D camera cannot directly measure slouching, so Posture Guard combines three signals, each compared against **your own calibrated baseline** rather than fixed absolute values.

| Signal            | What is measured                                                    | Indicates                      |
| ----------------- | ------------------------------------------------------------------- | ------------------------------ |
| **Depth (Z)**     | Nose distance relative to the camera (MediaPipe Z / apparent scale) | Leaning toward the screen      |
| **Head drop (Y)** | Vertical distance between nose and shoulder midpoint                | Head dropping / forward slouch |
| **Shoulder tilt** | Angle of the line between left and right shoulders                  | Leaning sideways               |

### Auto-Calibration

When you first sit down, a **5-second calibration sequence** records your upright posture and stores the baseline values for all three signals. Later readings are evaluated as deviations from that baseline.

### Decision logic

- Posture is flagged **BAD** only when one or more signals exceed their threshold **continuously** for a configured duration (debounce).
- Posture returns to **GOOD** once metrics recover to within tolerance.

### Presence Detection & Auto-Sleep

- No landmarks detected for **60 seconds** → Python publishes `{"status": "SLEEP"}`.
- The ESP32 Dev Board **clears the display** to save power.
- When a user is detected again, the system **wakes automatically** (and re-calibrates if required).

---

## 📡 MQTT Topics & Payloads

> Summary only. The full specification (payload schemas, state machine, controller behaviour, timings, test commands) is in **[`docs/mqtt_contract.md`](docs/mqtt_contract.md)**, which is the single source of truth for both the Python and ESP32 sides.

| Topic                                | Publisher             | Subscribers             | QoS / Retain | Purpose                                                |
| ------------------------------------ | --------------------- | ----------------------- | ------------ | ------------------------------------------------------ |
| `postureguard/status`                | Python                | ESP32 Dev Board, HA     | 1 / ✅       | `CALIBRATING` · `ACTIVE` · `SLEEP`                     |
| `postureguard/posture`               | Python                | ESP32 Dev Board, HA     | 1 / ✅       | Debounced verdict `GOOD` · `BAD` · `UNKNOWN` + reasons |
| `postureguard/metrics`               | Python                | HA                      | 0 / ❌       | Numeric signals for graphs & tuning                    |
| `postureguard/pipeline/availability` | Python (LWT)          | ESP32 Dev Board, HA     | 1 / ✅       | `online` / `offline`                                   |
| `postureguard/cmd`                   | HA / PC               | Python, ESP32 Dev Board | 1 / ❌ never | `RECALIBRATE` · `SNOOZE` · `MUTE`                      |
| `postureguard/device/availability`   | ESP32 Dev Board (LWT) | HA                      | 1 / ✅       | `online` / `offline`                                   |
| `postureguard/device/state`          | ESP32 Dev Board       | HA                      | 0–1 / ✅     | Muted, snoozed, current display view                   |

**Conventions:** Python re-publishes status and posture every 10 s as a heartbeat (the controller shows a "no data" view if it stops). JSON payloads carry a schema version `"v"`, and a missing `v` means `1`. Receivers ignore unknown fields.

**Example payloads**

```json
{ "status": "SLEEP" }
```

```json
{
  "v": 1,
  "posture": "BAD",
  "reasons": ["HEAD_DROP", "SHOULDER_TILT"],
  "ts": 1791648120
}
```

---

## 📁 Repository Structure

```
PostureGuard/
├── README.md
├── LICENSE
├── .gitignore
├── docs/
│   ├── assets/                 # Architecture wireframes, schematics & 3D STL reference
│   │   ├── posture_detector_circuit.ckt
│   │   ├── posture_detector_circuit.png
│   │   ├── posture_detector_wireframe.drawio
│   │   ├── posture_detector_wireframe.png
│   │   └── postureguard_robot_reference.stl
│   ├── 01_ROADMAP.md           # Step-by-step project roadmap
│   ├── 02_DESIGN_GUIDELINES.md # Recommendations for CV, firmware, network, HA, hardware
│   ├── 03_Project_Rules_Book.md# Engineering standards & project rules
│   ├── PROJECT_PROGRESS_REPORT.md # Current subsystem completion & hardware status
│   ├── postureguard_3d_reference.html # Interactive 3D enclosure viewer (1:1 mm)
│   ├── wiring.md               # Pin mappings, 3D enclosure specs, BOM & wiring diagrams
│   └── mqtt_contract.md        # Topics & payload schema
├── pc/                         # Python computer-vision pipeline
│   ├── requirements.txt
│   ├── .env.example
│   └── src/
├── firmware/
│   ├── esp32_cam_stream/       # ESP32-CAM: HTTP stream only
│   └── esp32_controller/       # ESP32 Dev Board: MQTT + display + buzzer
│       ├── secrets.h.example
│       └── assets/             # image2cpp-generated face bitmaps
├── homeassistant/              # Sanitised HA configuration + www/ RoboGuard SVGs
├── mosquitto/                  # (Optional) Local broker backup config (mosquitto.conf)
└── tests/                      # Offline tests for posture logic
```

> The structure above is the target layout; folders are created as each phase is completed.

---

## 🚀 Setup Instructions

### 0. Prerequisites

- A **local Wi-Fi router** (2.4 GHz enabled – ESP32 does not support 5 GHz).
- A PC (Windows/macOS/Linux) on the same network.
- **Arduino IDE** (or PlatformIO) with the **ESP32 board package** installed.
- **Python 3.10 – 3.12** and `git`.
- Hardware from the [Hardware](#-hardware) table, with the 5 V 2 A supply.

### 1. Clone the repository

```bash
git clone https://github.com/Thamindu-Dev/PostureGuard.git
cd PostureGuard
```

### 2. Network preparation

1. Connect the PC, ESP32-CAM, and ESP32 Dev Board to your Wi-Fi network (**2.4 GHz**).
2. Ensure devices have internet access to reach HiveMQ Cloud.
3. Note the **ESP32-CAM's IP** – this is used for the camera video stream URL (`http://<CAM_IP>:81/stream`).

### 3. Set up HiveMQ Cloud Broker

1. Sign up for a free tier cluster at [HiveMQ Cloud](https://www.hivemq.com/mqtt-cloud-broker/).
2. In the HiveMQ Cloud console, navigate to **Access Management** and create client credentials (username and password) for the components (e.g., `pipeline`, `esp32_controller`, `homeassistant`).
3. Note your **Cluster URL** (e.g. `YOUR_CLUSTER_ID.s1.eu.hivemq.cloud`) and TLS port (`8883`).
4. Verify the cluster using the built-in **HiveMQ Web Client** to confirm you can publish and subscribe to test topics.

### 4. Flash the ESP32-CAM (stream firmware)

1. Seat the ESP32-CAM on the **MB Shield** and connect via USB.
2. Copy `firmware/esp32_cam_stream/secrets.h.example` → `secrets.h` and fill in your Wi-Fi credentials.
3. In the Arduino IDE select board **AI Thinker ESP32-CAM**, then upload.
4. Open the Serial Monitor to read the assigned IP, then open the stream URL in a browser to confirm video.
5. Attach the **heatsink** and power from the **5 V 2 A** supply.

### 5. Flash the ESP32 Dev Board (controller firmware)

1. Wire the **1.3" I2C OLED display**, **passive buzzer**, **diffused RGB eye LED**, and **`6×6×6 mm` tactile ear buttons** per [`docs/wiring.md`](docs/wiring.md).
2. Copy `firmware/esp32_controller/secrets.h.example` → `secrets.h` and fill in Wi-Fi credentials, your **HiveMQ Cloud Cluster URL**, port `8883`, and HiveMQ credentials.
3. Generate happy/sad face bitmaps with **image2cpp** (sized 128×64 for the OLED), and place the output C-arrays in `assets/`.
4. Install the required Arduino libraries (PubSubClient, ArduinoJson, and OLED driver e.g. U8g2), select **ESP32 Dev Module**, then upload.
5. Verify by publishing test messages via the HiveMQ Web Client or `pc/tests/postureguard-server.py` and watching the display and buzzer react.

### 6. Set up the Python CV pipeline

```bash
cd pc
python -m venv .venv

# Windows
.venv\Scripts\activate
# macOS / Linux
source .venv/bin/activate

pip install -r requirements.txt
cp .env.example .env      # Windows: copy .env.example .env
```

Edit `.env` with the **ESP32-CAM stream URL** and **HiveMQ Cloud cluster URL / credentials**.

### 7. Set up Home Assistant

1. Install Home Assistant on your host machine.
2. Add the **MQTT integration** configured with your HiveMQ Cloud cluster URL, port `8883`, TLS enabled, and your MQTT credentials.
3. Add the MQTT entities (posture state, status, availability) from `homeassistant/` and build a dashboard card.
4. Keep credentials in `secrets.yaml` (git-ignored).

---

## ▶️ Usage

1. Power on the router, then the **ESP32-CAM** and **ESP32 Dev Board** (5 V 2 A supply).
2. Confirm your **HiveMQ Cloud** cluster is online and reachable.
3. Launch the **Python pipeline** from the `pc/` directory.
4. **Sit upright** in front of the camera and hold still for the **5-second calibration**.
5. Work normally. Slouch, lean in or tilt for too long and the display turns **sad** and the buzzer sounds.
6. Walk away for 60 s – the display clears. Come back – the system **wakes automatically**.
7. Open Home Assistant to view live status and history.

---

## 🛠 Troubleshooting

| Symptom                               | Likely cause / fix                                                                              |
| ------------------------------------- | ----------------------------------------------------------------------------------------------- |
| ESP32-CAM keeps rebooting / brown-out | Insufficient power – use the 5 V 2 A supply and a good cable                                    |
| ESP32-CAM stream lags or drops        | Overheating (add heatsink), weak Wi-Fi signal, or resolution too high                           |
| Devices can't reach the broker        | Incorrect cluster URL, bad credentials, outbound port 8883 blocked, or no internet connectivity |
| Device can't connect to Wi-Fi         | Router must broadcast **2.4 GHz**                                                               |
| Display shows garbage / blank         | Wrong OLED driver (SH1106 vs SSD1306), wrong I2C address (0x3C), or incorrect pins (GPIO 21/22) |
| Frequent false "BAD" posture          | Re-calibrate, improve lighting/camera angle, tune thresholds and debounce time                  |
| MediaPipe fails to install            | Use a supported Python version (3.10–3.12) in a fresh virtual environment                       |

---

## 🗺 Project Roadmap

See [`docs/01_ROADMAP.md`](docs/01_ROADMAP.md) for the full phased plan.

---

## 📄 License

Distributed under the license in the [LICENSE](LICENSE) file.
