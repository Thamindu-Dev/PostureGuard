# Posture Guard – Hardware Wiring & Circuit Schematics

**Official Pin Mappings, Schematics & Electrical Specifications**

| Component                       | Target File / Reference                                                                |
| ------------------------------- | -------------------------------------------------------------------------------------- |
| **Circuit Schematic**           | [`assets/posture_detector_circuit.png`](assets/posture_detector_circuit.png)           |
| **Circuit CAD File**            | [`assets/posture_detector_circuit.ckt`](assets/posture_detector_circuit.ckt)           |
| **Architecture Wireframe**      | [`assets/posture_detector_wireframe.png`](assets/posture_detector_wireframe.png)       |
| **Architecture Diagram Source** | [`assets/posture_detector_wireframe.drawio`](assets/posture_detector_wireframe.drawio) |
| **Standards & Rules**           | [`03_Project_Rules_Book.md`](03_Project_Rules_Book.md)                                 |

---

## 1. Circuit Schematic Diagram

The physical wiring diagram below illustrates the exact connections for the Posture Guard hardware units, including power delivery, I2C display connections, and buzzer signalling.

![Posture Guard Circuit Diagram](assets/posture_detector_circuit.png)

> 💡 **CAD File**: The editable circuit schematic file is located at [`assets/posture_detector_circuit.ckt`](assets/posture_detector_circuit.ckt).

---

## 2. System Hardware Wireframe Overview

The system architecture diagram showing network and hardware flow:

![Posture Guard Architecture Wireframe](assets/posture_detector_wireframe.png)

---

## 3. Pin Connection Tables

### 3.1 Unit 1: ESP32-CAM (Video Capture Unit)

The ESP32-CAM serves exclusively as an HTTP MJPEG video stream source and is powered directly from the dedicated external 5 V power supply.

| ESP32-CAM Pin     | Connection / Source     | Wire Color (in Schematic) | Notes                                                    |
| ----------------- | ----------------------- | ------------------------- | -------------------------------------------------------- |
| **5V**            | External 5 V Supply (+) | Dark Green                | Direct connection to regulated 5 V rail                  |
| **GND**           | External 5 V Supply (-) | Crimson / Maroon          | Common system ground                                     |
| **Capacitor (+)** | 5V Pin                  | —                         | 100 µF – 470 µF electrolytic capacitor                   |
| **Capacitor (-)** | GND Pin                 | —                         | Solder close to the board to buffer Wi-Fi current bursts |

> ⚠️ **Warning**: Never power the ESP32-CAM from an unpowered USB hub or weak PC port during video streaming. Sudden current draw (up to 450 mA) will trigger the internal brownout detector.

---

### 3.2 Unit 2: ESP32 Controller (Desk Feedback Unit)

The ESP32 Dev Board (WROOM-32) subscribes to MQTT posture status topics and drives visual and acoustic alerts.

#### A. Power Supply

| ESP32 Dev Board Pin | Connection / Source     | Wire Color           | Notes                      |
| ------------------- | ----------------------- | -------------------- | -------------------------- |
| **VIN / 5V**        | External 5 V Supply (+) | Peach / Light Orange | Regulated 5 V supply input |
| **GND**             | External 5 V Supply (-) | Dark Blue            | Common system ground rail  |

#### B. 1.3" 128×64 OLED Display Module (White I2C / IIC)

The system uses a **1.3 inch 128×64 White OLED Display Module** communicating over the I2C (IIC) bus.

- **Display Specs**: 1.3" Diagonal, 128×64 resolution, White monochrome OLED
- **Controller IC**: SH1106 (or SSD1306)
- **Default I2C Address**: `0x3C`
- **Recommended Library**: `U8g2` (e.g. `U8G2_SH1106_128X64_NONAME_F_HW_I2C`) or `Adafruit_SH1106G` / `Adafruit_SSD1306`

| Display Pin | ESP32 WROOM-32 Pin | Wire Color       | Description              |
| ----------- | ------------------ | ---------------- | ------------------------ |
| **GND**     | **GND**            | Dark Blue        | Ground                   |
| **VCC**     | **3V3**            | Yellow           | 3.3 V logic power        |
| **SCL**     | **GPIO 22**        | Magenta / Purple | Hardware I2C Clock (SCL) |
| **SDA**     | **GPIO 21**        | Cyan / Blue      | Hardware I2C Data (SDA)  |

#### C. Active Buzzer

| Buzzer Pin                | ESP32 WROOM-32 Pin | Wire Color           | Description                         |
| ------------------------- | ------------------ | -------------------- | ----------------------------------- |
| **Positive (+ / Signal)** | **GPIO 26**        | Peach / Light Orange | Alert signal output (PWM / digital) |
| **Negative (- / Ground)** | **GND**            | Dark Blue            | System ground                       |

> ⚠️ **Note**: If using a buzzer that draws $> 15\text{ mA}$, drive it using an NPN transistor (e.g., 2N2222) with a 1 kΩ base resistor to protect the ESP32 GPIO pin.

#### D. Physical Push Buttons (Mute & Power/Standby)

Tactile momentary push buttons connected directly between ESP32 GPIOs and Ground (GND). The firmware enables the ESP32 internal pull-up resistors (`INPUT_PULLUP`), eliminating the need for external pull-up resistors.

| Button Function | ESP32 WROOM-32 Pin | Return Pin | Wire Color | Debounce & Operational Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **MUTE / SNOOZE** | **GPIO 32** | **GND** | 🔵 Light Blue | Active LOW. Toggles acoustic alert mute state. Immediately cuts buzzer on press. |
| **POWER / STANDBY** | **GPIO 33** | **GND** | ⚪ White | Active LOW. Toggles OLED display on/off and silences alerts to prevent burn-in & save energy. |

---

## 4. Wire Color Reference Summary

| Color               | Function          | Source          | Destination                 |
| ------------------- | ----------------- | --------------- | --------------------------- |
| 🟩 **Dark Green**   | 5 V Power (+)     | Power Supply    | ESP32-CAM (5V)              |
| 🟥 **Crimson**      | Power Ground (-)  | Power Supply    | ESP32-CAM (GND)             |
| 🟨 **Yellow**       | 3.3 V Logic Power | ESP32 (3V3)     | 1.3" OLED (VCC)             |
| 🟦 **Dark Blue**    | Common Ground     | ESP32 (GND)     | 1.3" OLED (GND), Buzzer (-), Buttons (GND) |
| 🟪 **Magenta**      | I2C Clock (SCL)   | ESP32 (GPIO 22) | 1.3" OLED (SCL)             |
| 🔷 **Cyan / Blue**  | I2C Data (SDA)    | ESP32 (GPIO 21) | 1.3" OLED (SDA)             |
| 🟧 **Light Orange** | Buzzer Signal     | ESP32 (GPIO 26) | Buzzer (+)                  |
| 🔵 **Light Blue**   | Mute Button       | ESP32 (GPIO 32) | Tactile Button 1 (MUTE)     |
| ⚪ **White**        | Power Button      | ESP32 (GPIO 33) | Tactile Button 2 (POWER)    |

---

## 5. Critical Hardware & Assembly Checklist

Per [`03_Project_Rules_Book.md`](03_Project_Rules_Book.md):

- [ ] **Power Supply**: Dedicated 5 V / 2 A external power supply used (not unpowered USB ports).
- [ ] **Decoupling**: 100 µF – 470 µF capacitor seated across ESP32-CAM 5V and GND.
- [ ] **Thermal Management**: Heatsink affixed to ESP32-CAM SoC with adequate ventilation slots.
- [ ] **Camera Positioning**: Mounted top-center of monitor at eye level, angled $5^\circ$–$10^\circ$ downward at 50–80 cm distance.
- [ ] **Firmware Non-blocking**: Timers use `millis()` only (no `delay()`) to keep MQTT heartbeat active.
