# PostureGuard Home Assistant Setup

This directory contains the complete Home Assistant configuration and Lovelace dashboard for the **PostureGuard IoT Ergonomic Monitoring System**.

---

## Directory Structure

```
homeassistant/
├── configuration.yaml       # Core HA config + MQTT sensor/switch/button entities
├── ui-lovelace.yaml         # Complete Lovelace dashboard (RoboGuard + ApexCharts + Gauges)
├── automations.yaml         # Sample automations (Persistent notification on BAD posture)
├── scripts.yaml             # Custom helper scripts (e.g., recalibrate routine)
├── scenes.yaml              # Scenes definition file
├── www/                     # RoboGuard animated SVG mascot assets (5 states)
└── README.md                # Setup and user guide
```

---

## MQTT Entity Reference

| Entity ID                                      | Component     | Topic                                       | Description                                     |
| :--------------------------------------------- | :------------ | :------------------------------------------ | :---------------------------------------------- |
| `sensor.postureguard_posture`                  | Sensor        | `postureguard/posture` (T2)                 | `GOOD`, `BAD`, or `UNKNOWN`                     |
| `sensor.postureguard_reason`                   | Sensor        | `postureguard/posture` (T2)                 | Alert reason (`HEAD_DROP`, `LEAN_IN`, etc.)     |
| `sensor.postureguard_status`                   | Sensor        | `postureguard/status` (T1)                  | `ACTIVE`, `CALIBRATING`, `SLEEP`                |
| `sensor.postureguard_lean_in`                  | Sensor        | `postureguard/metrics` (T3)                 | Torso forward-lean distance ratio               |
| `sensor.postureguard_head_drop`                | Sensor        | `postureguard/metrics` (T3)                 | Ear-to-shoulder vertical drop ratio             |
| `sensor.postureguard_shoulder_tilt`            | Sensor        | `postureguard/metrics` (T3)                 | Lateral shoulder tilt in degrees (°)            |
| `sensor.postureguard_fps`                      | Sensor        | `postureguard/metrics` (T3)                 | Vision pipeline frame rate                      |
| `binary_sensor.postureguard_pipeline_online`   | Binary Sensor | `postureguard/pipeline/availability` (T4)   | LWT status of PC Python pipeline                |
| `binary_sensor.postureguard_controller_online` | Binary Sensor | `postureguard/device/availability` (T6)     | LWT status of ESP32 controller                  |
| `button.postureguard_recalibrate`              | Button        | `postureguard/cmd` (T5)                     | Sends `{"v":1,"cmd":"RECALIBRATE"}`             |
| `button.postureguard_snooze`                   | Button        | `postureguard/cmd` (T5)                     | Sends `{"v":1,"cmd":"SNOOZE","duration_s":600}` |
| `switch.postureguard_mute`                     | Switch        | `postureguard/cmd` / `device/state` (T5/T7) | Sends and displays MUTE state                   |

---

## Quick Setup Instructions

### 1. Launch Home Assistant

From the project root directory:

```bash
docker compose up -d homeassistant
```

Open your browser and navigate to: [http://localhost:8123](http://localhost:8123)

### 2. Configure MQTT Integration

1. Go to **Settings** > **Devices & Services**.
2. Click **Add Integration** and search for **MQTT**.
3. Configure connection details matching your `.env`:
   - **Broker**: e.g., `broker.hivemq.com` (testing) or your HiveMQ Cloud cluster hostname.
   - **Port**: `1883` (plain) or `8883` (SSL/TLS).
   - **Username / Password**: Your broker credentials (if required).
4. Restart Home Assistant or reload MQTT entities via **Developer Tools** > **YAML** > **Manually configured MQTT entities**.

### 3. Load the Lovelace Dashboard

**Option A: Paste via Raw Configuration Editor (Recommended)**

1. In Home Assistant, open your default dashboard.
2. Click the three dots (⋮) in the top-right corner -> **Edit Dashboard**.
3. Click the three dots (⋮) again -> **Raw configuration editor**.
4. Select all, delete, and paste the entire contents of [`homeassistant/ui-lovelace.yaml`](ui-lovelace.yaml).
5. Click **Save** and exit edit mode.

**Option B: Use YAML Mode**
If you prefer managing Lovelace strictly via files, add the following to `configuration.yaml`:

```yaml
lovelace:
  mode: yaml
```

Home Assistant will then automatically load `ui-lovelace.yaml` as the main dashboard.
