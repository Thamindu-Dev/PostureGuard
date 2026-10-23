# Posture Guard – Project Rules Book
**Engineering, Firmware, Python Pipeline & Hardware Standards**

|                    |                                                                    |
| ------------------ | ------------------------------------------------------------------ |
| **Status**         | 📜 Official Engineering Standard v1.0                             |
| **Applies to**     | Python CV Pipeline · ESP32 Firmware · Hardware & Integration · Team |
| **Messaging Spec** | Governed separately in [`docs/mqtt_contract.md`](mqtt_contract.md) |

> [!IMPORTANT]
> This document establishes the **mandatory technical and process rules** for all Posture Guard development. It covers the Python processing server, ESP32 firmware, physical hardware deployment, and team engineering workflows. All MQTT topic and payload specifications are defined in [`docs/mqtt_contract.md`](mqtt_contract.md) and must not be altered here.

---

## 1. Core Architectural Principles

1. **Strict Component Segregation**:
   - **ESP32-CAM**: Video capture and streaming *only*. Contains zero computer vision, business logic, or MQTT code.
   - **Python Pipeline (PC)**: Video analysis, landmark extraction, metric computation, baseline calibration, and state decision making. Publishes state facts to MQTT.
   - **ESP32 Controller**: Subscribes to MQTT facts and translates them into physical outputs (display faces and buzzer tones). Does not calculate posture metrics.
   - **Home Assistant**: Passive observer and dashboard consumer. Logs metrics and issues user commands.
2. **HiveMQ Cloud Messaging**: The system routes all MQTT telemetry and commands through HiveMQ Cloud over secure TLS (port 8883), enabling seamless distributed team testing and integration without LAN router/firewall constraints. The high-bandwidth camera video stream remains directly over local Wi-Fi (2.4 GHz).
3. **Decoupled by Contract**: Software components interact exclusively through MQTT messages conforming to [`docs/mqtt_contract.md`](mqtt_contract.md). Teams must develop against mocks until integration phases.

---

## 2. Python Server & Computer Vision Pipeline Rules (`pc/`)

### 2.1 Video Stream Ingestion & Threading
- **Dedicated Ingestion Thread**: OpenCV `VideoCapture` must run inside an isolated background thread that continually consumes frames from the ESP32-CAM HTTP MJPEG stream.
- **Drop-Old Frame Policy**: The processing loop must always read the *latest* frame in a single-element buffer. Buffered stale frames lead to runaway latency and delayed alerts.
- **Auto-Reconnection**: If frame acquisition fails for $\ge 3$ consecutive seconds, the capture thread must release the stream, back off exponentially (1 s, 2 s, 4 s, max 10 s), and re-instantiate the HTTP stream.
- **Laptop Webcam Fallback**: Provide an environment flag (`DEV_CAMERA_SOURCE=0`) allowing developers to test against local webcams without physical ESP32-CAM hardware.

### 2.2 MediaPipe Pose & Landmark Extraction
- **Model Selection**: Use MediaPipe Pose with `model_complexity=1` (or `0` on low-power machines) and `enable_segmentation=False`. Full-body heavy models waste CPU without improving upper-body tracking.
- **Target Landmarks**: The pipeline depends on:
  - Landmark 0: Nose
  - Landmark 11: Left Shoulder
  - Landmark 12: Right Shoulder
- **Visibility Threshold**: Ignore any frame where the visibility score of the nose or either shoulder falls below `MIN_VISIBILITY = 0.65`.

### 2.3 Posture Geometry & Metric Extraction
- **Distance Normalisation**: Never rely on raw pixel displacements. Normalize vertical nose-to-shoulder distances by the instantaneous inter-shoulder pixel width:
  $$\text{Normalized Head Drop} = \frac{|Y_{\text{nose}} - Y_{\text{shoulder\_midpoint}}|}{\|P_{\text{shoulder\_left}} - P_{\text{shoulder\_right}}\|}$$
- **Depth (Z-Axis) Fusion**: MediaPipe Pose Z values are relative and noisy. Depth change must fuse the Z coordinate with apparent shoulder width scaling:
  $$\Delta Z_{\text{apparent}} = \alpha \cdot \frac{W_{\text{shoulder}}}{W_{\text{baseline\_shoulder}}} + (1 - \alpha) \cdot \Delta Z_{\text{mediapipe}}$$
- **Shoulder Tilt**: Calculate the angle of the shoulder vector relative to the horizontal axis:
  $$\theta_{\text{tilt}} = \left| \arctan2\left(Y_{\text{right}} - Y_{\text{left}}, X_{\text{right}} - X_{\text{left}}\right) \right| \times \frac{180^\circ}{\pi}$$

### 2.4 Signal Conditioning & Hysteresis
- **Noise Filtering**: Apply an Exponential Moving Average (EMA) or rolling median filter (window size = 5 frames) to each extracted signal before threshold comparison:
  $$S_t = \beta \cdot S_{t-1} + (1 - \beta) \cdot X_t, \quad \beta = 0.7$$
- **Hysteresis Banding**: To prevent threshold chatter at the boundary, enforce a dual-threshold hysteresis margin:
  - Enter `BAD` state when metric deviation exceeds $+15\%$ of baseline.
  - Return to `GOOD` state only when deviation falls below $+8\%$ of baseline.

### 2.5 Auto-Calibration Engine
- **Calibration Window**: Capture landmarks over a 5.0-second window while the user sits upright.
- **Median Aggregation**: Baseline values must be calculated using the **median** of all valid frames collected, discarding frames with visibility $< 0.8$.
- **Motion Rejection & Retry**: If the standard deviation of shoulder positions during calibration exceeds the movement threshold, discard the run, publish `reason: RETRY`, and prompt the user to hold still.
- **Mandatory Re-Calibration on Wake**: When the system transitions from `SLEEP` back to presence, a full re-calibration cycle must automatically execute.

### 2.6 Decision Logic & Debouncing
- **Debounce Timer**: Poor posture must persist continuously for `BAD_DEBOUNCE_S` (default 10 s) before publishing `posture: BAD`. Transient movements (scratching nose, stretching) must reset the debounce counter.
- **State Machine Integrity**: The pipeline must adhere strictly to the states `CALIBRATING`, `ACTIVE`, and `SLEEP`.

### 2.7 Python Code Quality & Architecture
- **Language & Runtime**: Python 3.10 to 3.12.
- **Code Style**: Strictly follow PEP 8. Use type annotations (`typing`) across all pipeline functions and classes.
- **Dependencies**: Pin all dependencies in `pc/requirements.txt` (`opencv-python`, `mediapipe`, `numpy`, `paho-mqtt`, `python-dotenv`).
- **Configuration**: Load all configurable thresholds, IP addresses, and MQTT settings from `.env` via `pydantic-settings` or `python-dotenv`. Never hardcode IP addresses or secrets in Python code.
- **Logging**: Use Python's built-in `logging` module with structured formats (timestamp, level, module, message). Do not use raw `print()` statements in production code.

---

## 3. Arduino & ESP32 Firmware Rules (`firmware/`)

### 3.1 ESP32-CAM Firmware Standards (`firmware/esp32_cam_stream/`)
1. **Single Responsibility**: The ESP32-CAM firmware must only initialize the camera sensor, connect to Wi-Fi, and serve HTTP MJPEG streams. No image processing, no MQTT client, and no peripheral logic.
2. **Resolution & Thermal Budget**: Default resolution must be configured to **SVGA (800×600)** or **VGA (640×480)** at JPEG quality 12. Higher resolutions (e.g., UXGA) cause severe thermal throttling, frame rate collapse, and brown-out reboots.
3. **Fixed Camera Settings**: Disable auto-exposure pumping after initial startup if lighting is stable. Fluctuating auto-exposure introduces noise into MediaPipe landmark coordinates.
4. **Single Client Guard**: Reject or drop secondary HTTP stream connections. The ESP32-CAM cannot sustain multiple video streaming sockets simultaneously.
5. **Watchdog & Recovery**: Enable the hardware Task Watchdog Timer (WDT) with an 8-second timeout. If the camera DMA frame buffer stalls, trigger a clean hardware reboot.

### 3.2 ESP32 Controller Firmware Standards (`firmware/esp32_controller/`)

#### Rule 1: Strict Non-Blocking Execution
- **`delay()` is Strictly Forbidden**: The use of `delay()` anywhere inside `loop()` or event handlers is a critical violation.
- **`millis()` Timers Only**: All intervals, buzzer beeps, cooldown periods, and screen redraws must be tracked using timestamp arithmetic:
  ```cpp
  if (millis() - lastActionTime >= ACTION_INTERVAL) {
      lastActionTime = millis();
      // execute task
  }
  ```
- **MQTT Keepalive Preservation**: Long-running loops starve the MQTT client's background `loop()` call, triggering broker disconnects. `mqttClient.loop()` must execute every iteration without blocking.

#### Rule 2: Memory & Flash Optimization
- **PROGMEM Bitmaps**: All image2cpp graphics arrays (faces, icons) must be declared with `const unsigned char PROGMEM` to reside in Flash memory (`.rodata`), never in dynamic RAM:
  ```cpp
  const unsigned char epd_bitmap_happy[] PROGMEM = { 0x00, 0x1f, ... };
  ```
- **Zero Heap Fragmentation**: Avoid dynamic `String` concatenation in `loop()`. Use static character buffers (`char buf[64]`) and `snprintf()`.
- **Static JSON Allocation**: For `ArduinoJson`, use `StaticJsonDocument<256>` sized to match the maximum contract payload ($< 200\text{ bytes}$). Do not use dynamic memory allocations on the heap.

#### Rule 3: Display Driver & Redraw Rules
- **Redraw Only on State Change**: Never redraw the display on every frame or on recurring MQTT heartbeat messages. Store `currentView` and only execute screen updates when `targetView != currentView`.
- **Differential / Area Drawing**: Clear or overwrite only the display area that changed to eliminate visual display flickering.

#### Rule 4: Buzzer Behavior & Acoustic Fatigue
- **Acoustic Restraint**: Buzzer alerts must consist of 2 short beeps (150 ms on, 100 ms off, 150 ms on). Continuous or screeching tones are strictly prohibited.
- **Enforced Cooldown**: When posture remains `BAD`, repeat reminder beeps only after `BUZZER_COOLDOWN_S` ($\ge 60\text{ s}$).
- **Hardware & Software Mute**: Honor both the MQTT `MUTE` command and any optional physical mute toggle switch connected to a GPIO pin.

#### Rule 5: Defensive Parsing & Fault Recovery
- **Defensive JSON Checks**: Always verify that required keys exist before reading values. If a payload is malformed or an unknown enum value is received, ignore it gracefully without crashing or rebooting.
- **Network Auto-Reconnect**: If Wi-Fi or MQTT disconnects, the firmware must non-blockingly attempt reconnection every 5 seconds while keeping display state unchanged.
- **Hardware Watchdog**: Initialize `esp_task_wdt` with a 10-second timeout to recover from unexpected hardware lockups.

---

## 4. Hardware, Electrical & Physical Deployment Rules

### 4.1 Power Delivery & Decoupling
- **External 5 V 2 A Supply Mandatory**: Power both ESP32 boards from a dedicated regulated 5 V / 2 A external power supply. **Never power the ESP32-CAM from a laptop USB port or cheap unpowered hub during video streaming**, as current spikes up to 450 mA cause brown-out resets (`Brownout detector was triggered`).
- **Decoupling Capacitor**: Solder or seat a **100 µF to 470 µF electrolytic capacitor** directly across the 5 V and GND pins of the ESP32-CAM board to absorb Wi-Fi RF power transmission surges.
- **Cable Gauge**: Use short, high-quality USB/power cables ($\le 1\text{ m}$) with thick conductors (24 AWG or better) to avoid voltage drop under load.

### 4.2 Thermal Management
- **Mandatory Heatsink**: Affix an aluminum ceramic heatsink with thermal tape directly onto the metal RF shielding/SoC of the ESP32-CAM.
- **Airflow**: Do not enclose the ESP32-CAM in an airtight container. Provide ventilation slots above and below the board for convection cooling.

### 4.3 Buzzer & Peripheral Circuitry
- **Buzzer Current Limit**: If using an active buzzer drawing $> 15\text{ mA}$, drive it via an NPN transistor (e.g., 2N2222) with a $1\text{ k}\Omega$ base resistor. Do not sink excessive current directly through ESP32 GPIO pins.
- **Display & Hardware Wiring**: Document all pin connections clearly (see [`docs/wiring.md`](wiring.md) and circuit schematic [`assets/posture_detector_circuit.png`](assets/posture_detector_circuit.png)) and verify 3.3 V logic level compatibility.

### 4.4 Camera Placement & Ergonomics
- **Mounting Position**: Mount the ESP32-CAM centered directly on top of the primary computer monitor at eye level.
- **Angle & Distance**: Tilt the lens downward by $5^\circ$ to $10^\circ$, keeping the user's upper torso, neck, and head centered in frame at a distance of 50 cm to 80 cm.
- **Lighting Conditions**: Maintain even diffuse front lighting. Avoid sitting with strong background lighting (e.g., an open window directly behind the user), which causes silhouette landmark failure.

---

## 5. Home Assistant Integration Rules (`homeassistant/`)

1. **Repository Sanitization**: Never commit Home Assistant databases (`home-assistant_v2.db`), cache folders (`.storage`), or authentication keys.
2. **Secrets File**: All broker credentials and internal network IPs in Home Assistant YAML must reference `!secret` variables mapped to a git-ignored `secrets.yaml`. Commit `secrets.yaml.example` as a template.
3. **Entity Discovery & Configuration**:
   - Model the pipeline availability via `binary_sensor` with device class `connectivity`.
   - Posture status and metrics must be published as standard sensors with appropriate `icon` attributes and unit representations.
4. **Database Retention**: Do not record high-frequency raw metric data (T3) indefinitely. Configure `recorder` filters to retain posture state changes (T2) while expiring raw floating-point metrics after 24 hours.

---

## 6. Testing, Verification & Quality Assurance

### 6.1 Parallel Development Mocking
- **Firmware Development Without Python**: Test ESP32 display faces and buzzer logic by injecting commands using the HiveMQ Web Client or `pc/tests/postureguard-server.py`.
- **Python Development Without ESP32**: Validate pose extraction using recorded MP4 test clips or the laptop webcam, outputting metrics to the terminal and MQTT with a dummy subscriber (HiveMQ Web Client or Python test script).

### 6.2 Test Datasets & Scenario Testing
- **Test Session Recordings**: Record 5 reference test videos covering:
  1. *Baseline Upright Sitting* (ideal calibration)
  2. *Forward Slouch / Head Drop*
  3. *Screen Lean-In* (depth compression)
  4. *Sideways Slump / Shoulder Tilt*
  5. *Seat Vacancy* (auto-sleep trigger)
- **Automated Logic Testing**: Maintain unit tests in `tests/` that feed synthetic metric streams into the posture decision state machine to verify thresholding and debounce math.

### 6.3 Soak & Resilience Testing
- **Continuous Soak Test**: The complete system must run unattended for $\ge 2\text{ hours}$ without memory leaks in Python, ESP32 brown-outs, or Wi-Fi dropped frames.
- **Disorderly Boot Test**: Verify system auto-recovery when power-cycling devices in random sequences:
  - Restart broker while pipeline and controller run.
  - Reboot ESP32-CAM while Python pipeline is running.
  - Reboot ESP32 controller while Python pipeline is running.
  - The system must resume full operation without manual user intervention.

---

## 7. Team Workflow, Git & Version Control Rules

### 7.1 Branching Strategy
- **`main`**: Production-ready, stable, tagged releases only. Direct commits and force pushes are strictly prohibited.
- **`dev`**: Main integration branch for sprint deliverables.
- **`feat/<area>-<description>`**: Feature branches (e.g., `feat/cv-depth-filter`, `feat/esp32-display-driver`, `feat/ha-dashboard`).
- **`fix/<area>-<issue>`**: Bug fix branches.

### 7.2 Pull Requests & Review Standards
- Every PR into `dev` or `main` requires **at least one approving code review** from another team member.
- PRs must pass code quality checks (no syntax errors, linted code, no extraneous files).
- Keep pull requests small and focused on a single task from [`docs/ROADMAP.md`](ROADMAP.md).

### 7.3 Secrets Prevention Policy
- **Strictly No Secrets in Git**:
  - Wi-Fi SSIDs and passwords
  - MQTT broker usernames and passwords
  - IP addresses containing private network credentials
- **Template Files Required**: Every configuration requiring credentials must provide a tracked `.example` template:
  - `pc/.env.example`
  - `firmware/esp32_controller/secrets.h.example`
  - `firmware/esp32_cam_stream/secrets.h.example`
  - `homeassistant/secrets.yaml.example`
- **Pre-Push Inspection**: Verify `git status` and `git diff --staged` before every commit to ensure no `.env` or `secrets.h` files are staged.

### 7.4 Live Demonstration Rules
- **Rehearsals**: The live presentation demo must be rehearsed end-to-end at least twice on the target router.
- **Emergency Offline Router**: Campus/university Wi-Fi networks block device-to-device traffic (client isolation). Always bring a dedicated local Wi-Fi router for live demonstrations.
- **Backup Demo Video**: Record a high-definition video walkthrough of the full working system at the end of Phase 9 to guarantee demonstration credit in case of hardware failure on demo day.

---

## 8. Role Responsibilities

| Role | Primary Deliverables | Rule Enforcement |
|---|---|---|
| **CV & Python Engineer** | `pc/` pipeline, MediaPipe tuning, calibration logic | Stream threading, PEP 8, metric normalisation |
| **Firmware Engineer** | `firmware/` code for ESP32-CAM and ESP32 Controller | Non-blocking `millis()`, `PROGMEM`, buzzer safety |
| **Network & HA Specialist** | HiveMQ Cloud broker setup, Home Assistant dashboard, router QoS | TLS 8883 security, DHCP reservations, HA sanitization |
| **Hardware & QA Lead** | Circuit assembly, heatsinks, power supply, test recordings | 5 V 2 A PSU, decoupling capacitor, soak testing |
