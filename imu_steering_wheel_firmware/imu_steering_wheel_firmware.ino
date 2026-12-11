
#include <Wire.h>

#define ACC_ADDR  0x19
#define GYRO_ADDR 0x6B

// ---- Orientation (assumes pin header DOWN, board face toward you) ----
// If header is UP, set FLIP = -1. If steering/throttle are inverted, flip the signs.
const int   FLIP       = 1;
const float STEER_SIGN = -1;   // right turn = positive
const float PITCH_SIGN = -1;    // top tilted away from you = throttle

// ---- Tuning ----
const float ALPHA      = 0.98;
const float SMOOTH     = 0.15;
const float STEER_DEAD = 5.0;
const float STEER_MAX  = 90.0;
const float PITCH_FREE = 12.0;  // free zone between gas and brake
const float PITCH_MAX  = 40.0;

float steerAng = 0, pitchAng = 0;
float steerOff = 0, pitchOff = 0;
float sSteer = 0, sThr = 0, sBrk = 0;
unsigned long tPrev;

void writeReg(uint8_t addr, uint8_t reg, uint8_t val) {
  Wire.beginTransmission(addr); Wire.write(reg); Wire.write(val); Wire.endTransmission();
}

void readXYZ(uint8_t addr, uint8_t reg, int16_t &x, int16_t &y, int16_t &z) {
  Wire.beginTransmission(addr); Wire.write(reg | 0x80); Wire.endTransmission();
  Wire.requestFrom(addr, (uint8_t)6);
  uint8_t b[6];
  for (int i = 0; i < 6; i++) b[i] = Wire.read();
  x = (int16_t)(b[0] | (b[1] << 8));
  y = (int16_t)(b[2] | (b[3] << 8));
  z = (int16_t)(b[4] | (b[5] << 8));
}

void readAngles(float dt) {
  int16_t ax, ay, az, gx, gy, gz;
  readXYZ(ACC_ADDR, 0x28, ax, ay, az);
  readXYZ(GYRO_ADDR, 0x28, gx, gy, gz);

  float fx = ax * FLIP, fy = ay * FLIP, fz = az;

  // Wheel rotation about Z axis
  float accSteer = atan2(fx, fy) * 57.2958;
  // Tilt toward/away from you
  float accPitch = atan2(fz, sqrt(fx * fx + fy * fy)) * 57.2958;

  float gSteer = gz * 0.00875 * FLIP;
  float gPitch = -gx * 0.00875;

  steerAng = ALPHA * (steerAng + gSteer * dt) + (1 - ALPHA) * accSteer;
  pitchAng = ALPHA * (pitchAng + gPitch * dt) + (1 - ALPHA) * accPitch;
}

float applyDead(float v, float dead) {
  if (fabs(v) < dead) return 0;
  return v > 0 ? v - dead : v + dead;
}

void setup() {
  Serial.begin(115200);
  Wire.begin();

  writeReg(ACC_ADDR, 0x20, 0x57);
  writeReg(ACC_ADDR, 0x23, 0x08);
  writeReg(GYRO_ADDR, 0x20, 0x0F);
  writeReg(GYRO_ADDR, 0x23, 0x00);
  delay(300);

  // Hold neutral for ~1.5 s
  tPrev = micros();
  for (int i = 0; i < 150; i++) {
    unsigned long now = micros();
    readAngles((now - tPrev) / 1e6);
    tPrev = now;
    delay(10);
  }
  steerOff = steerAng;
  pitchOff = pitchAng;
}

void loop() {
  unsigned long now = micros();
  float dt = (now - tPrev) / 1e6;
  tPrev = now;
  readAngles(dt);

  float s = (steerAng - steerOff) * STEER_SIGN;
  float p = (pitchAng - pitchOff) * PITCH_SIGN;

  float steer = applyDead(s, STEER_DEAD) / (STEER_MAX - STEER_DEAD) * 100.0;
  steer = constrain(steer, -100, 100);

  float thr = 0, brk = 0;
  if (p > PITCH_FREE)       thr = (p - PITCH_FREE) / (PITCH_MAX - PITCH_FREE) * 100.0;
  else if (p < -PITCH_FREE) brk = (-p - PITCH_FREE) / (PITCH_MAX - PITCH_FREE) * 100.0;
  thr = constrain(thr, 0, 100);
  brk = constrain(brk, 0, 100);

  sSteer += SMOOTH * (steer - sSteer);
  sThr   += SMOOTH * (thr   - sThr);
  sBrk   += SMOOTH * (brk   - sBrk);

  Serial.print("Steer:");    Serial.print(sSteer);
  Serial.print(",Throttle:"); Serial.print(sThr);
  Serial.print(",Brake:");    Serial.println(sBrk);

  delay(10);
}