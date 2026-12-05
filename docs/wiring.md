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

#### C. Passive Buzzer

| Buzzer Pin                | ESP32 WROOM-32 Pin | Wire Color           | Description                              |
| ------------------------- | ------------------ | -------------------- | ---------------------------------------- |
| **Positive (+ / Signal)** | **GPIO 27**        | Peach / Light Orange | Alert signal output (PWM `tone()` drive) |
| **Negative (- / Ground)** | **GND**            | Dark Blue            | System ground                            |

> ⚠️ **Note**: If using a buzzer that draws $> 15\text{ mA}$, drive it using an NPN transistor (e.g., 2N2222) with a 1 kΩ base resistor to protect the ESP32 GPIO pin.

#### D. Physical Side "Ear" Push Buttons (Mute & Power/Mode)

Two **`6 × 6 × 6 mm` vertical tactile push buttons** (momentary, 4-pin THT) mounted rigidly against the inside of the left and right flat head walls, actuated via 3D-printed external ear caps with inner plunger stems. The firmware enables the ESP32 internal pull-up resistors (`INPUT_PULLUP`), eliminating the need for external pull-up resistors.

| Button Function | ESP32 WROOM-32 Pin | Return Pin | Wire Color | Debounce & Operational Behavior |
| :--- | :--- | :--- | :--- | :--- |
| **MUTE / SNOOZE** | **GPIO 32** | **GND** | 🔵 Light Blue | Active LOW. Toggles acoustic alert mute state. Immediately cuts buzzer on press. |
| **POWER / MODE** | **GPIO 33** | **GND** | ⚪ White | Active LOW. Toggles OLED display / standby mode and silences alerts to prevent burn-in & save energy. |

#### E. Diffused RGB Eye Status LED

`1×` Diffused RGB LED mounted at the center-back inside the head enclosure, paired with `2× 0.8 mm` white PLA eye diffuser discs and an internal aluminum foil reflector to illuminate both `Ø 16 mm` eyes evenly.

| LED Function | ESP32 WROOM-32 Pin | Series Resistor | Status Color Mapping |
| :--- | :--- | :--- | :--- |
| **Eye Status Indicator** | **GPIO 25** *(or RGB channels)* | **`220 Ω – 330 Ω`** | **GOOD:** Green · **BAD:** Red *(or Amber/Orange)* · **CALIBRATING:** Blue / Cyan · **SLEEP / STANDBY / OFFLINE:** Off |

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
| 🟧 **Light Orange**   | Buzzer Signal     | ESP32 (GPIO 27) | Passive Buzzer (+)                         |
| 🔵 **Light Blue**     | Mute Button       | ESP32 (GPIO 32) | 6×6×6 mm Tactile Button 1 (MUTE)           |
| ⚪ **White**          | Power/Mode Button | ESP32 (GPIO 33) | 6×6×6 mm Tactile Button 2 (POWER/MODE)     |
| 🟢 **Green / Accent** | Eye Status LED    | ESP32 (GPIO 25) | Diffused RGB LED (via 220–330 Ω resistor)  |

---

## 5. Critical Hardware & Assembly Checklist

Per [`03_Project_Rules_Book.md`](03_Project_Rules_Book.md):

- [ ] **Power Supply**: Dedicated 5 V / 2 A external power supply used (not unpowered USB ports).
- [ ] **Decoupling**: 100 µF – 470 µF capacitor seated across ESP32-CAM 5V and GND.
- [ ] **Thermal Management (Heatsink Mounting)**: Attach a compact aluminum/copper heatsink onto the ESP32-CAM (OV3660) and main ESP32 metal shield using a thin cut-to-size electrically insulating **silicone thermal pad (`0.5 mm`)** or **GD900 thermal grease** in the center, secured at the four outer corners of the metal shield with tiny drops of super glue (keeping glue off the thermal interface and PCB pins). Ensure the top-of-head ESP32-CAM pod includes **`2 mm` side convection ventilation slots** for heatsink airflow.
- [ ] **Camera Positioning**: Mounted top-center of monitor at eye level (or in the optional top-of-head pod), angled $5^\circ$–$10^\circ$ downward at 50–80 cm distance.
- [ ] **Firmware Non-blocking**: Timers use `millis()` only (no `delay()`) to keep MQTT heartbeat active.

---

## 6. 3D-Printed Enclosure Specifications (Wall-E Style)

Interactive 3D Viewer: [`postureguard_3d_reference.html`](postureguard_3d_reference.html) | 1:1 mm STL Blockout: [`assets/postureguard_robot_reference.stl`](assets/postureguard_robot_reference.stl)

* **Overall Footprint:** `110 mm (W) × 96 mm (D) × 132 mm (H)` *(without optional top camera pod; `158 mm` tall with top pod)*
* **Nominal Wall Thickness:** `2.5 mm` | **Clearance / Tolerance:** `+0.3 mm to +0.4 mm` on pockets, lids, and holes.

### 6.1 Head — Wide Rectangular Face
* **Outer Dimensions:** `110 mm (W) × 62 mm (H) × 68 mm (D)` | **Internal Cavity:** `105 × 57 × 63 mm`
* **Front Eye Cutouts:** `2× Ø 16 mm` circular openings spaced `70 mm` center-to-center (`±35 mm` from center)
* **Single-LED Glow Chamber:** `2×` thin white PLA diffuser discs (`0.8 mm` thick, `Ø 17–18 mm` backing fit) behind each eye + `1×` diffused RGB LED at center-back facing a small aluminum foil reflector.
* **Side "Ear" Push-Button Mechanism:**
  * **Internal Switches:** `2× 6 × 6 × 6 mm` vertical tactile push buttons (momentary, 4-pin THT) mounted rigidly against the inside of the flat left and right head walls.
  * **External Ear Caps:** 3D-printed ear caps with an inner plunger stem passing through the flat side walls to actuate the tactile switches, leaving a **`1.0 mm – 1.5 mm` clearance gap** from the side wall and an **inner retention lip/stopper** so the cap cannot fall out (`~0.3–0.5 mm` actuation travel).
* **Neck Wire Pass-Through:** `Ø 12 mm` (`1.2 cm`) center hole on the bottom of the head.
* **Top-of-Head Camera Dock:** `48 mm (W) × 36 mm (D) × 1.5 mm` shallow landing recess for the optional snap-on ESP32-CAM pod (`46 × 34 × 26 mm` outer, `Ø 21 mm` front lens cutout, `2 mm` side convection vents).

### 6.2 Neck / Connect Block
* **Outer Dimensions:** `36 mm (W) × 32 mm (D) × 8 mm (H)`, centered between the `110 × 68 mm` head and `68 × 64 mm` body to preserve the `132 mm` overall height.
* **Wire Pass-Through Bore:** `Ø 12 mm` (`1.2 cm`) center bore aligned across the head bottom, neck block, and body top for routing LED, tactile button, and common GND leads.

### 6.3 Body / Stomach — Electronics Compartment
* **Outer Dimensions:** `68 mm (W) × 62 mm (H) × 64 mm (D)` | **Internal Cavity:** `63 × 57 × 59 mm`
* **Front 1.3" OLED Cutout:** `31 mm (W) × 17 mm (H)` through-cut viewing window; `36.5 mm × 34.5 mm` internal mounting pocket with `4×` corner standoffs.
* **Rear Panel:** `4×` vertical ventilation slots (`2.5 × 22 mm`), `5× Ø 2.5 mm` passive buzzer grille holes, `14 × 10 mm` bottom-rear USB power cutout, and a removable rear lid (`2× M3` screws or snap-fit).

### 6.4 Base — Wall-E Style Triangular Treads (Static Feet)
* **Each Tread:** `96 mm (L) × 18 mm (W) × 44 mm (H)`
* **Total Track Stance Width:** `104 mm` (`68 mm` body + `2× 18 mm` treads)

---

## 7. Bill of Materials (Hardware Components)

| Component | Specification | Pin / Interface |
| :--- | :--- | :--- |
| **Main Controller** | ESP32 DevKit V1 (`55 × 28 mm`) | Wi-Fi + MQTT TLS 8883 |
| **Camera Module** | ESP32-CAM (`OV3660`) | 5 V / 2 A PSU + HTTP MJPEG |
| **Display** | 1.3" I2C OLED Display (`128 × 64`, `0x3C`) | `SDA: GPIO 21`, `SCL: GPIO 22` |
| **Eye Indicator** | `1×` Diffused RGB LED + `2× 0.8 mm` white PLA diffusers + foil reflector | `GPIO 25` (`220 Ω – 330 Ω` resistor) |
| **Audio Alert** | `1×` Passive Buzzer | `GPIO 27` (PWM tone) |
| **Side Ear Controls** | `2× 6 × 6 × 6 mm` Vertical Tactile Push Buttons (4-pin THT) | `MUTE: GPIO 32`, `POWER: GPIO 33` (`INPUT_PULLUP`) |
| **Cooling** | Aluminum/Copper Heatsink(s) + `0.5 mm` Silicone Thermal Pad / GD900 Grease | Center thermal interface + corner super glue |
