/*
 * AI-POWERED PERIMETER SITUATIONAL AWARENESS SYSTEM
 * Production Physical Hardware Firmware - Arduino Nano
 * 
 * Target Board: Arduino Nano (ATmega328P, 5V, 16MHz)
 * Front Panel Actuator Pinout (Matches Sample Diorama Panel Exactly):
 *   - Pin D10: GREEN LED (OK / All Clear) via 220-ohm resistor
 *   - Pin D9 : AMBER LED (WARNING / Suspicious) via 220-ohm resistor
 *   - Pin D12: RED LED   (ALERT / Intrusion) via 220-ohm resistor
 *   - Pin D11: 5V Active Buzzer (+)
 *   - Pin D13: Onboard Status / Heartbeat LED (LED_BUILTIN)
 *   - GND    : Common Ground Reference
 * 
 * Serial Protocol: 115200 Baud, newline-terminated ASCII:
 *   - "OK\n"      : Perimeter safe. GREEN ON, AMBER OFF, RED OFF, BUZZER OFF.
 *   - "WARN\n"    : Warning status. GREEN OFF, AMBER ON (strobe), RED OFF, BUZZER OFF.
 *   - "ALERT\n"   : Critical intrusion breach! GREEN OFF, AMBER OFF, RED RAPID FLASH + BUZZER PULSE!
 *   - "SILENCE\n" : Mute buzzer alarm, maintain visual alert state.
 *   - "TEST\n"    : Full panel self-test (Cycle Green -> Amber -> Red + Chirp).
 */

const int GREEN_LED_PIN = 10;
const int AMBER_LED_PIN = 9;
const int RED_LED_PIN   = 12;
const int BUZZER_PIN    = 11;
const int HEARTBEAT_PIN = 13;

enum SystemState { STATE_OK, STATE_WARN, STATE_ALERT };
SystemState currentState = STATE_OK;
bool buzzerMuted = false;

// Non-blocking timing variables
unsigned long lastBlinkTime = 0;
unsigned long lastHeartbeatTime = 0;
unsigned long lastCommandTime = 0;
bool toggleState = false;
bool heartbeatState = false;

const unsigned long TIMEOUT_MS = 10000; // 10s safety timeout to OK

void setup() {
  pinMode(GREEN_LED_PIN, OUTPUT);
  pinMode(AMBER_LED_PIN, OUTPUT);
  pinMode(RED_LED_PIN, OUTPUT);
  pinMode(BUZZER_PIN, OUTPUT);
  pinMode(HEARTBEAT_PIN, OUTPUT);

  // Initial safe state: All OFF
  digitalWrite(GREEN_LED_PIN, LOW);
  digitalWrite(AMBER_LED_PIN, LOW);
  digitalWrite(RED_LED_PIN, LOW);
  digitalWrite(BUZZER_PIN, LOW);
  digitalWrite(HEARTBEAT_PIN, LOW);

  Serial.begin(115200);

  // Power-on self-test chirp
  runSelfTest();

  // Set default initial state: OK (Green ON)
  setActuatorState(STATE_OK);
  lastCommandTime = millis();
  Serial.println("PERIMETER_NANO_READY:115200");
}

void loop() {
  unsigned long currentMillis = millis();

  // 1. Read USB Serial Commands from Python
  if (Serial.available() > 0) {
    String command = Serial.readStringUntil('\n');
    command.trim();
    command.toUpperCase();

    if (command.length() > 0) {
      lastCommandTime = currentMillis;

      if (command == "OK") {
        currentState = STATE_OK;
        buzzerMuted = false;
        setActuatorState(STATE_OK);
        Serial.println("ACK:OK");
      } 
      else if (command == "WARN") {
        currentState = STATE_WARN;
        buzzerMuted = false;
        setActuatorState(STATE_WARN);
        Serial.println("ACK:WARN");
      } 
      else if (command == "ALERT") {
        currentState = STATE_ALERT;
        buzzerMuted = false;
        setActuatorState(STATE_ALERT);
        Serial.println("ACK:ALERT");
      } 
      else if (command == "SILENCE") {
        buzzerMuted = true;
        digitalWrite(BUZZER_PIN, LOW);
        Serial.println("ACK:SILENCED");
      } 
      else if (command == "TEST") {
        runSelfTest();
        setActuatorState(currentState);
        Serial.println("ACK:TEST_COMPLETE");
      } 
      else {
        Serial.print("ERR:UNKNOWN_COMMAND:");
        Serial.println(command);
      }
    }
  }

  // 2. Safety Watchdog Timeout: If Python disconnects for >10s, return to safe OK
  if (currentMillis - lastCommandTime > TIMEOUT_MS && currentState != STATE_OK) {
    currentState = STATE_OK;
    setActuatorState(STATE_OK);
  }

  // 3. Actuator execution patterns (Non-blocking)
  if (currentState == STATE_OK) {
    digitalWrite(GREEN_LED_PIN, HIGH); // Solid Green for OK
    digitalWrite(AMBER_LED_PIN, LOW);
    digitalWrite(RED_LED_PIN, LOW);
    digitalWrite(BUZZER_PIN, LOW);

    // Heartbeat on onboard Nano LED
    if (currentMillis - lastHeartbeatTime >= 500) {
      lastHeartbeatTime = currentMillis;
      heartbeatState = !heartbeatState;
      digitalWrite(HEARTBEAT_PIN, heartbeatState ? HIGH : LOW);
    }
  } 
  else if (currentState == STATE_WARN) {
    digitalWrite(GREEN_LED_PIN, LOW);
    digitalWrite(RED_LED_PIN, LOW);
    digitalWrite(BUZZER_PIN, LOW);

    // Amber/Yellow LED warning strobe (300ms cycle) on Pin D9
    if (currentMillis - lastBlinkTime >= 300) {
      lastBlinkTime = currentMillis;
      toggleState = !toggleState;
      digitalWrite(AMBER_LED_PIN, toggleState ? HIGH : LOW);
    }
  } 
  else if (currentState == STATE_ALERT) {
    digitalWrite(GREEN_LED_PIN, LOW);
    digitalWrite(AMBER_LED_PIN, LOW);

    // Red LED + Buzzer rapid urgent alarm (100ms cycle)
    if (currentMillis - lastBlinkTime >= 100) {
      lastBlinkTime = currentMillis;
      toggleState = !toggleState;
      digitalWrite(RED_LED_PIN, toggleState ? HIGH : LOW);
      if (!buzzerMuted) {
        digitalWrite(BUZZER_PIN, toggleState ? HIGH : LOW);
      }
      digitalWrite(HEARTBEAT_PIN, toggleState ? HIGH : LOW);
    }
  }
}

void setActuatorState(SystemState state) {
  if (state == STATE_OK) {
    digitalWrite(GREEN_LED_PIN, HIGH);
    digitalWrite(AMBER_LED_PIN, LOW);
    digitalWrite(RED_LED_PIN, LOW);
    digitalWrite(BUZZER_PIN, LOW);
  } else if (state == STATE_WARN) {
    digitalWrite(GREEN_LED_PIN, LOW);
    digitalWrite(AMBER_LED_PIN, HIGH);
    digitalWrite(RED_LED_PIN, LOW);
    digitalWrite(BUZZER_PIN, LOW);
  } else if (state == STATE_ALERT) {
    digitalWrite(GREEN_LED_PIN, LOW);
    digitalWrite(AMBER_LED_PIN, LOW);
    digitalWrite(RED_LED_PIN, HIGH);
    if (!buzzerMuted) digitalWrite(BUZZER_PIN, HIGH);
  }
}

void runSelfTest() {
  // Cycle Green
  digitalWrite(GREEN_LED_PIN, HIGH);
  delay(120);
  digitalWrite(GREEN_LED_PIN, LOW);

  // Cycle Amber
  digitalWrite(AMBER_LED_PIN, HIGH);
  delay(120);
  digitalWrite(AMBER_LED_PIN, LOW);

  // Cycle Red + Buzzer chirp
  digitalWrite(RED_LED_PIN, HIGH);
  digitalWrite(BUZZER_PIN, HIGH);
  delay(120);
  digitalWrite(RED_LED_PIN, LOW);
  digitalWrite(BUZZER_PIN, LOW);
}
