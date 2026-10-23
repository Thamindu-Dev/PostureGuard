# Posture Guard – Design Guidelines & Recommendations

Practical recommendations for every part of the system. All of them work within the finalized hardware stack. Items tagged **[Contract]** affect the MQTT message format, so agree on them in Phase 1.

---

## 1. Computer Vision (Python)

- **Normalise by shoulder width.** Pixel values change with distance, camera angle and body size. Head drop divided by shoulder width stays stable.
- **Don't treat MediaPipe Z as metric depth.** It is relative and noisy. Fuse it with a second cue (shoulder width in pixels or face size, which grow when the user leans in).
- **Filter by landmark visibility.** Ignore frames where the nose or shoulders have low visibility scores.
- **Smooth signals** (exponential moving average or median filter) before thresholding.
- **Use hysteresis.** Enter BAD at a higher deviation than the one needed to return to GOOD (e.g. 15 % in, 8 % out). This prevents flicker near thresholds.
- **Robust calibration.** Use the **median** over the 5 s window. Reject and retry if the user moves too much. Re-calibrate after every SLEEP.
- **Manual re-calibrate trigger** (MQTT command and/or key press). **[Contract]**
- **Threading.** Read the stream in its own thread and always process the _latest_ frame, otherwise buffered frames cause growing latency.
- **Model choice.** The lite/full pose model is enough (upper body only). 5–10 FPS is plenty.
- **Record test footage** (good, slouch, lean-in, tilt, leave) and replay it offline to tune thresholds repeatably.

## 2. ESP32-CAM Firmware

- Keep it **stream-only**, with no extra logic.
- Use a **moderate resolution** (VGA/SVGA). It reduces heat, bandwidth and lag, and is enough for MediaPipe.
- Enable **Wi-Fi auto-reconnect** and a watchdog/reboot if streaming stalls.
- If the picture flickers, **fix exposure/white-balance** settings. Auto-exposure pumping destabilises landmarks.
- Allow **one stream client at a time**. A second connection can starve the board.

## 3. ESP32 Controller Firmware

- **Non-blocking design.** Drive buzzer and display with `millis()` timers, not `delay()`, so MQTT keeps running.
- **LWT + retained "online" message** for availability. **[Contract]**
- **Subscribe to a retained state topic** so the correct face is restored right after a reboot. **[Contract]**
- **Buzzer pattern and cooldown.** For example 2 short beeps, then silence for ≥ 60 s. Without it, users will switch the device off.
- **Physical mute button** if a spare GPIO is available.
- Store faces in **PROGMEM**. Redraw the display **only on state change**.
- **Validate JSON defensively.** Ignore malformed or unknown payloads.
- **No-data state.** If no heartbeat arrives within a timeout (Python died), show a distinct "no data" indicator instead of a stale face. **[Contract]**

## 4. Networking & MQTT

- **DHCP reservations** for ESP32-CAM and ESP32 Dev Board.
- **QoS 1 + retained** for state messages. **[Contract]**
- **Publish on state change plus a slow heartbeat** (every 5–10 s). Never publish per frame. **[Contract]**
- Add a **schema version** field (`"v": 1`). **[Contract]**
- **HiveMQ Cloud with TLS (port 8883)**: Always enforce encrypted connections with credentials. The ESP32 uses `WiFiClientSecure` with `espClient.setInsecure()`, and Python uses `client.tls_set()`.
- Beware **AP/client isolation** on campus or public routers. While HiveMQ Cloud routes over WAN, local client isolation can block the direct HTTP camera stream from ESP32-CAM to the PC. Bring a dedicated 2.4 GHz router or mobile hotspot for demos.

## 5. Home Assistant

- Use **MQTT Discovery** or well-structured YAML so entities appear cleanly.
- Useful metrics: **minutes in bad posture per hour**, alerts per day, seated time per session.
- Add a **"Recalibrate" button** that publishes an MQTT command. **[Contract]**
- Add an **alert snooze** (e.g. during meetings). **[Contract]**
- **Decide the HA host early.** It must be able to connect out to HiveMQ Cloud on TLS port 8883.

## 6. Hardware

- Use a **good 5 V 2 A supply and short quality cables**. Poor cables cause most brown-outs.
- Add a **100–470 µF capacitor** near the ESP32-CAM supply if it resets when streaming starts.
- Check the **buzzer current**. Use a transistor if it exceeds safe GPIO current.
- **Camera placement** matters most. Mount it centred on top of the monitor at eye level, angled slightly down, with even front lighting and no strong backlight.
- Leave **airflow** around the ESP32-CAM, with the heatsink on the main chip.
- **Label** boards and cables so credentials and firmware don't get mixed up.
- Follow the official wiring schematics and pin assignments in [`wiring.md`](wiring.md) (schematic: [`assets/posture_detector_circuit.png`](assets/posture_detector_circuit.png)).

## 7. Team & Process

- **Finish the MQTT contract first (Phase 1)** so Python and firmware work can proceed independently.
- **Mock for parallel work:** firmware tests with the HiveMQ Web Client or `pc/tests/postureguard-server.py`; the CV developer tests with a laptop webcam and a dummy subscriber.
- **Never commit credentials.** Use `*.example` templates and check `git log` before the first push.
- **Short branches + PRs**, with at least one reviewer.
- **Record a backup demo video early** and rehearse the demo at least twice.
- **State limitations honestly** in the report: a frontal 2D camera uses proxy signals (lean-in, head drop, tilt), not true spinal posture, and calibration quality limits accuracy.

## 8. Optional Extras (if time allows)

- Posture-score trend in Home Assistant.
- Calibration-in-progress animation on the display.
- Per-user stored baselines to skip re-calibration at startup.

---

## Proposed MQTT Additions (summary of **[Contract]** items)

> These are now specified in detail in [`mqtt_contract.md`](mqtt_contract.md).

| Item           | Suggestion                                              |
| -------------- | ------------------------------------------------------- |
| Heartbeat      | Python publishes state every 5–10 s, plus on change     |
| No-data state  | Controller shows "no data" if the heartbeat times out   |
| QoS / retain   | QoS 1, retained for latest state                        |
| Schema version | `"v": 1` in every payload                               |
| Commands       | `postureguard/cmd` with `RECALIBRATE`, `SNOOZE`, `MUTE` |
| Availability   | Controller LWT on `postureguard/device/availability`    |
