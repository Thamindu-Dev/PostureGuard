# Posture Guard – Project Roadmap

Ordered task list. Complete each phase's **exit criteria** before moving on. Items marked 🔀 can be done in parallel by different team members.

> 💡 See [`02_DESIGN_GUIDELINES.md`](02_DESIGN_GUIDELINES.md) for per-area recommendations (CV, firmware, network, Home Assistant, hardware, process) to apply while working through each phase.

---

## Phase 0 – Planning & Repository Setup

- [x] Assign roles: CV/Python · ESP32 firmware · Networking/MQTT/HA · Hardware & docs.
- [x] Add `README.md`, `.gitignore`, `docs/ROADMAP.md` to the repo.
- [x] Agree on branching (`main` stable, `dev`, feature branches) and PR review rules.
- [x] Create the folder structure (`pc/`, `firmware/`, `homeassistant/`, `mosquitto/`, `docs/`, `tests/`).
- [x] Create GitHub Issues/Project board from this roadmap.
- [x] Verify all hardware has arrived (ESP32-CAM, MB Shield, ESP32 Dev Board, display, buzzer, 5V 2A PSU, heatsink, jumper wires).

**Exit:** Everyone can clone, branch and push; roles assigned.

---

## Phase 1 – Network & MQTT Foundation

- [x] Set up Wi-Fi router (2.4 GHz) and ESP32-CAM DHCP reservation.
- [x] Set up HiveMQ Cloud cluster (TLS port 8883) and generate team access credentials.
- [x] Test HiveMQ Cloud connection with HiveMQ Web Client or MQTT CLI.
- [x] **Review & sign off the MQTT contract** in [`docs/pdf/04_mqtt_contract.pdf`](pdf/04_mqtt_contract.pdf), confirming:
  - Topic names, payload JSON schema, QoS, retained flags.
  - States: `ACTIVE`, `CALIBRATING`, `SLEEP`, posture `GOOD`/`BAD`.
  - Heartbeat interval, "no data" timeout, schema version field (`"v"`).
  - Command topic (`RECALIBRATE`, `SNOOZE`, `MUTE`).
  - Last-Will (LWT) for the ESP32 controller availability.

**Exit:** Messages flow securely through HiveMQ Cloud; contract signed off by all members.

---

## Phase 2 – ESP32-CAM Video Streaming 🔀

- [ ] Mount ESP32-CAM on MB Shield; confirm flashing works.
- [ ] Flash an HTTP MJPEG stream firmware (camera only – no other logic) — firmware finalized in `firmware/esp32_cam_stream/esp32_cam_stream.ino`.
- [x] Keep Wi-Fi credentials in a git-ignored `secrets.h`; commit `secrets.h.example`.
- [x] Tune resolution/quality/frame-rate for the OV3660 (balance latency vs. detail).
- [ ] Attach heatsink; run the stream for ≥ 30 min on the 5V 2A supply and note stability/temperature.
- [ ] Decide camera placement (monitor top, eye level, ~50–80 cm) and document it.

**Exit:** Stable stream readable from the PC for 30+ minutes without reboots or heavy lag.

---

## Phase 3 – CV Pipeline Prototyping (PC) 🔀

_Develop first with the laptop webcam, then switch to the ESP32-CAM stream._

- [x] Create Python venv, `requirements.txt` (OpenCV, MediaPipe, NumPy, paho-mqtt).
- [x] Read the ESP32-CAM stream with OpenCV; handle reconnects and dropped frames.
- [x] Run MediaPipe Pose; visualise landmarks; confirm nose + both shoulders are reliably detected.
- [x] Implement metric extraction (design on paper first):
  - **Depth (Z)** – nose depth/apparent scale relative to baseline.
  - **Head drop (Y)** – nose-to-shoulder-midpoint vertical distance, normalised by shoulder width.
  - **Shoulder tilt** – angle of the shoulder line.
- [x] Apply **smoothing** (moving average / EMA) and landmark-visibility filtering to reduce jitter.
- [x] Design **auto-calibration**: 5-second window, discard low-visibility frames, take median as baseline, handle failure/retry.
- [x] Define thresholds as **deviations from baseline** (not absolute numbers) and a **debounce timer** for "continuous" bad posture.
- [ ] Record test sessions (good posture, slouch, lean-in, tilt, leaving the seat) and tune thresholds.
- [ ] Add unit tests for the decision logic using recorded/synthetic metric sequences.

**Exit:** Offline pipeline classifies GOOD/BAD correctly on the team's test scenarios with acceptable false-alarm rate.

---

## Phase 4 – Presence Detection & Sleep/Wake Logic

- [x] Implement a **no-landmark timer**; 60 s → state `SLEEP`.
- [x] On reappearance → wake, and decide whether to **re-calibrate** (recommended after SLEEP).
- [ ] Define behaviour for edge cases: partial occlusion, very low light, multiple people, user standing.
- [ ] Add a state machine diagram: `CALIBRATING → ACTIVE ⇄ SLEEP` to `docs/`.

**Exit:** State machine behaves correctly in tests, with transitions logged.

---

## Phase 5 – ESP32 Controller Hardware 🔀

- [x] Wire 1.3" I2C OLED display and active buzzer per [`wiring.md`](wiring.md).
- [x] Confirm OLED controller/address (SH1106 vs SSD1306, 0x3C) and test drawing 128×64 bitmaps.
- [x] Design happy/sad pixel/emoji faces; export via **image2cpp** as 128×64 C-arrays for the OLED.
- [x] Verify buzzer pattern (short beeps; avoid annoying continuous tone) and add a mute/cooldown idea.
- [x] Display states needed: happy, sad, (optional) calibrating indicator, **cleared/off** for SLEEP.

**Exit:** Each face and the buzzer can be triggered manually from the board.

---

## Phase 6 – ESP32 MQTT Integration

- [x] Connect the controller to Wi-Fi and the broker; implement auto-reconnect.
- [x] Subscribe to the contract topics; parse JSON payloads safely.
- [x] Map: `GOOD` → happy face; `BAD` → sad face + buzzer; `SLEEP` → clear display; wake on next valid message.
- [x] Publish availability (online + LWT offline).
- [x] Test with HiveMQ Web Client or test script before connecting the Python pipeline.

**Exit:** Controller reacts correctly to every contract message, and recovers from Wi-Fi/broker outages.

---

## Phase 7 – Python → MQTT Integration

- [x] Add paho-mqtt publisher to the pipeline; **publish on state change** (plus a slow heartbeat), not every frame.
- [x] Load broker/stream settings from `.env` (not hard-coded).
- [x] Handle broker disconnects with automatic reconnection.
- [ ] End-to-end test: ESP32-CAM → Python → HiveMQ Cloud → ESP32 display/buzzer.
- [ ] Measure end-to-end latency (slouch → feedback); target a few seconds including debounce.

**Exit:** Full loop works live with both ESP32 boards.

---

## Phase 8 – Home Assistant Dashboard

- [x] Install Home Assistant (configured to connect to HiveMQ Cloud over TLS 8883).
- [x] Add MQTT integration; create entities for posture state, system status, controller availability.
- [x] Build dashboard: current state, history graph, bad-posture event count / time-in-bad-posture.
- [x] Export sanitised config to `homeassistant/` (no secrets/databases).

**Exit:** Dashboard shows live data and history during a full session.

---

## Phase 9 – Hardening & Reliability

- [ ] Soak test: multi-hour continuous run (ESP32-CAM temperature, memory leaks, reconnects).
- [ ] Power-cycle tests: start devices in random order; system must recover without manual steps.
- [ ] Test varied lighting, clothing, chairs and different users.
- [ ] Add logging (git-ignored) for debugging; add a simple way to trigger re-calibration.
- [ ] Review security: broker authentication, no secrets in repo (`git log` check).

**Exit:** System runs unattended for a full work session with no intervention.

---

## Phase 10 – Documentation, Demo & Submission

- [ ] Complete `docs/mqtt_contract.md`, state-machine diagram, final architecture diagram (see [`assets/posture_detector_wireframe.png`](assets/posture_detector_wireframe.png)).
- [ ] Update README with real pin tables, screenshots/photos and a demo GIF.
- [ ] Tag release `v1.0`.
- [ ] Prepare the demo script (calibrate → slouch → alert → leave → sleep → return → wake).
- [ ] Prepare a backup plan for demo day (recorded video, spare cables/PSU, phone hotspot-free local router).
- [ ] Write the final report: design decisions, limitations (frontal 2D view), future work.

**Exit:** Demo rehearsed twice; repository clean and complete.

---

## Key Risks & Mitigations

| Risk                                               | Mitigation                                                                                          |
| -------------------------------------------------- | --------------------------------------------------------------------------------------------------- |
| Frontal 2D camera gives noisy depth/slouch signals | Per-user calibration, smoothing, 3-signal fusion, debounce                                          |
| ESP32-CAM overheating / brown-out                  | Heatsink + dedicated 5V 2A supply + quality cable                                                   |
| Router/IP changes break links                      | DHCP reservations; configurable addresses via `.env` / `secrets.h`                                  |
| Broker unreachable from ESP32s                     | Verify HiveMQ cluster URL, port 8883, TLS, and credentials; test early (Phase 1)                    |
| Display driver mismatch                            | Confirm exact OLED controller (SH1106 vs SSD1306) and I2C address (0x3C) in U8g2 / Adafruit library |
| False alarms annoy users                           | Tunable thresholds and debounce; buzzer cooldown                                                    |
| Secrets leaked to GitHub                           | `.gitignore` + `*.example` templates + review before first push                                     |
