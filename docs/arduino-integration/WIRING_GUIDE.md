# WIRING GUIDE: Arduino Nano Perimeter Awareness Hardware

**Board Model:** Arduino Nano (ATmega328P, 5V Logic)  
**Last Updated:** 2026-10-13 21:16 PKT  

---

## 1. Safety Rules & Precautions
> [!CAUTION]
> 1. **Always unplug the USB cable** before inserting or moving jumper wires. Never rewire a live circuit.
> 2. **Never connect an LED directly to 5V or a GPIO pin without a resistor.** LEDs have minimal internal resistance and will burn out or damage the Arduino pin without a current-limiting resistor (such as the 220-ohm resistor provided).
> 3. **Never short 5V or VIN directly to GND.**

---

## 2. Hardware Component Reference

### A. Arduino Nano Pinout Summary
```
                     +---[ USB ]---+
        [TX1]  D1  - |             | - VIN
        [RX0]  D0  - |             | - GND    <-- Ground Pin
              RESET -|             | - RESET
                GND -|             | - +5V
        [INT0] D2  - |   ARDUINO   | - A7
        [INT1] D3  - |    NANO     | - A6
               D4  - |             | - A5
               D5  - |             | - A4
               D6  - |             | - A3
               D7  - |             | - A2
               D8  - |             | - A1
               D9  - |             | - A0
               D10 - |             | - AREF
[BUZZER]       D11 - |             | - 3V3
[LED]          D12 - |   [L]       | - D13    <-- Onboard LED (LED_BUILTIN)
                     +-------------+
```

### B. White LED (5mm) Polarity
- **Anode (+):** Longer leg. Connects toward the digital pin (via 220Ω resistor).
- **Cathode (-):** Shorter leg (and flatter rim edge on the plastic body). Connects toward Arduino `GND`.

### C. 220-Ohm Resistor Identification
- **Color Bands:** Red - Red - Brown - Gold (or Red - Red - Black - Black - Brown for 5-band).
- **Function:** Limits current to ~10-15 mA, protecting both the LED and the ATmega328P microcontroller pin.

---

## 3. Circuit Schematics & Wire Connections

#### Circuit 1: Red Alert LED (Stage 3) - VERIFIED ON BREADBOARD
```
Arduino Nano [Pin D12] 
      │ (Wire 2: White Jumper Wire)
      ▼
Breadboard [Row 16] (Resistor Leg 2)
      │
      [ 220Ω Resistor ]
      │
Breadboard [Row 10] (Resistor Leg 1 + LED Long Leg / Anode +)
      │
      [ Red 5mm LED Body ]
      │
Breadboard [Row 11] (LED Short Leg / Cathode -)
      │ (Wire 1: Black Jumper Wire)
      ▼
Arduino Nano [GND Pin]
```

#### Circuit 2: 5V Active Buzzer (Stage 4) - VERIFIED ON BREADBOARD
```
Arduino Nano [Pin D11] 
      │ (Wire 3: Brown Jumper Wire)
      ▼
Breadboard [Row 22] (Buzzer Positive [+] Leg)
      │
      [ 5V Active Buzzer ]
      │
Breadboard [Row 25] (Buzzer Negative [-] Leg)
      │ (Wire 4: Orange Ground Bridge Jumper Wire)
      ▼
Breadboard [Row 11] (Common Ground connected via Wire 1 to Arduino GND)
```

#### Circuit 3: Blue LED (System Active / All Clear - Stage 8) - VERIFIED ON BREADBOARD
```
Arduino Nano [Pin D10] 
      │ (Wire 5: Blue Jumper Wire)
      ▼
Breadboard [Row 7] (Resistor Leg 2)
      │
      [ 220Ω Resistor ]
      │
Breadboard [Row 1] (Resistor Leg 1 + Blue LED Long Leg / Anode +)
      │
      [ Blue 5mm LED Body - Glowing Intense Blue ]
      │
Breadboard [Row 2] (Blue LED Short Leg / Cathode -)
      │ (Wire 6: Red Ground Bridge Jumper Wire)
      ▼
Breadboard [Row 11] (Common Ground connected via Wire 1 to Arduino GND)
```

#### Circuit 4: Yellow/Amber Warning LED (Stage 8) - VERIFIED ON BREADBOARD
```
Arduino Nano [Pin D9] 
      │ (Wire 7: Yellow Jumper Wire)
      ▼
Breadboard [Row 20, f-j section] (Resistor Leg 2)
      │
      [ 220Ω Resistor ]
      │
Breadboard [Row 12, f-j section] (Resistor Leg 1 + Yellow LED Long Leg / Anode +)
      │
      [ Yellow 5mm LED Body ]
      │
Breadboard [Row 13, f-j section] (Yellow LED Short Leg / Cathode -)
      │ (Wire 8: Green Ground Bridge Jumper Wire across center trough)
      ▼
Breadboard [Row 11, a-e section] (Common Ground connected via Wire 1 to Arduino GND)
```

#### Circuit 5: Full Physical Panel Blueprint (Exact Match to Sample Diorama Model)
```
┌─────────────────────────────────────────────────────────────────────────────┐
│                         ARDUINO OUTPUT FRONT PANEL                          │
│                                                                             │
│   ( BLUE / GREEN )          ( YELLOW / AMBER )      (  RED  )    [ BUZZER ] │
│   [OK / ALL CLEAR]              [WARNING]            [ALERT]      (Alarm)   │
│          │                          │                   │            │      │
│  Pin D10 (via 220Ω)          Pin D9 (via 220Ω)   Pin D12 (via 220Ω) Pin D11 │
│  Row 1 & 2                   Row 12 & 13         Row 10 & 11     Row 22 & 25│
│          │                          │                   │            │      │
│          └──────────────────────────┴───────────────────┴────────────┘      │
│                                     │                                       │
│                           Common Ground (GND)                               │
│                         Breadboard Row 11 (a-e)                             │
└─────────────────────────────────────────────────────────────────────────────┘
```

---

## 4. Complete Wire Map (All 8 Wires)
| Wire # | Color | From | To | Purpose |
|:---|:---|:---|:---|:---|
| **Wire 1** | **Black** | Arduino `GND` (Pin 4) | Breadboard `Row 11` (a-e) | Master Ground Bus |
| **Wire 2** | **Red / White** | Arduino `D12` (Pin 15) | Breadboard `Row 16` (a-e) | Red Alert LED Signal |
| **Wire 3** | **Brown** | Arduino `D11` (Pin 14) | Breadboard `Row 22` (a-e) | Buzzer Positive (+) Signal |
| **Wire 4** | **Orange** | Breadboard `Row 11` | Breadboard `Row 25` (a-e) | Buzzer Negative (-) Ground Bridge |
| **Wire 5** | **Blue** | Arduino `D10` | Breadboard `Row 7` (a-e) | Blue OK/Secure LED Signal |
| **Wire 6** | **Red** | Breadboard `Row 2` | Breadboard `Row 11` (a-e) | Blue LED Ground Bridge |
| **Wire 7** | **Yellow** | Arduino `D9` | Breadboard `Row 20` (f-j) | Yellow Warning LED Signal |
| **Wire 8** | **Green** | Breadboard `Row 13` (f-j) | Breadboard `Row 11` (a-e) | Yellow LED Ground Bridge |


