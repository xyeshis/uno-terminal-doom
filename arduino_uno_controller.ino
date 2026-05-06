// Limit-mode controller for terminal_doom.py
// Buttons: pin -> button -> GND (INPUT_PULLUP)
// 2=W, 3=A, 4=S, 5=D, 6=Q, 7=E, 8=FIRE, 9=EXIT
//
// Sends compact binary packets:
//   [0xA5][mask]
// mask bits: 0=W,1=A,2=S,3=D,4=Q,5=E,6=F,7=X
// Packet is emitted on state changes and as heartbeat.

const uint8_t SYNC_BYTE = 0xA5;
const uint8_t PINS[8] = {2, 3, 4, 5, 6, 7, 8, 9};

uint8_t lastMask = 0;
unsigned long lastHeartbeatAt = 0;
const unsigned long HEARTBEAT_MS = 30;

void setup() {
  Serial.begin(250000);
  for (int i = 0; i < 8; i++) {
    pinMode(PINS[i], INPUT_PULLUP);
  }
  lastMask = 0;
  lastHeartbeatAt = millis();
}

void loop() {
  unsigned long now = millis();
  uint8_t mask = 0;

  for (int i = 0; i < 8; i++) {
    bool pressed = (digitalRead(PINS[i]) == LOW);
    if (pressed) {
      mask |= (1 << i);
    }
  }

  if (mask != lastMask || (now - lastHeartbeatAt) >= HEARTBEAT_MS) {
    Serial.write(SYNC_BYTE);
    Serial.write(mask);
    lastMask = mask;
    lastHeartbeatAt = now;
  }

  delay(2);
}
