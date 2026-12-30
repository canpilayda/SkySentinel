#include "sensors.h"
#include <Arduino.h>
#include <Wire.h>

static constexpr uint8_t MPU = 0x68, BMP = 0x77;
static int16_t AC1, AC2, AC3, B1_, B2_, MB, MC, MD;
static uint16_t AC4, AC5, AC6;
static int32_t B5 = 0;
static uint32_t pressPa = 0;
static int16_t tempCc = 0;
static int bmpStep = 0;
static bool bmpBusyTemp = false;

static bool ping(uint8_t a) {
  Wire.beginTransmission(a);
  return Wire.endTransmission() == 0;
}
static void wr(uint8_t a, uint8_t r, uint8_t v) {
  Wire.beginTransmission(a);
  Wire.write(r);
  Wire.write(v);
  Wire.endTransmission();
}
static bool rd(uint8_t a, uint8_t r, uint8_t* b, uint8_t n) {
  Wire.beginTransmission(a);
  Wire.write(r);
  if (Wire.endTransmission(false)) return false;
  if (Wire.requestFrom(a, n) != n) return false;
  for (int i = 0; i < n; i++) b[i] = Wire.read();
  return true;
}
static int16_t be(const uint8_t* p) { return (int16_t)(p[0] << 8 | p[1]); }

bool sensorsPresent(bool& mpu, bool& bmp) {
  mpu = ping(MPU);
  bmp = ping(BMP);
  return mpu && bmp;
}

bool sensorsBegin() {
  bool m, b;
  sensorsPresent(m, b);
  if (m) {
    wr(MPU, 0x6B, 0x01);  // uyandır, jiroskop saati
    wr(MPU, 0x1A, 0x03);  // 44 Hz alçak geçiren
    wr(MPU, 0x1B, 0x10);  // ±1000 °/s
    wr(MPU, 0x1C, 0x18);  // ±16 g
  }
  uint8_t c[22];
  b = b && rd(BMP, 0xAA, c, 22);
  if (b) {
    AC1 = be(c); AC2 = be(c + 2); AC3 = be(c + 4);
    AC4 = be(c + 6); AC5 = be(c + 8); AC6 = be(c + 10);
    B1_ = be(c + 12); B2_ = be(c + 14); MB = be(c + 16); MC = be(c + 18); MD = be(c + 20);
    wr(BMP, 0xF4, 0x2E);
    bmpBusyTemp = true;
  }
  return m && b;
}

// BMP180 veri sayfasındaki hesap, OSS = 1 (7,5 ms). Her çağrıda biten ölçümü okur, yenisini başlatır.
static void bmpPoll() {
  uint8_t d[3];
  if (bmpBusyTemp) {
    if (!rd(BMP, 0xF6, d, 2)) return;
    int32_t ut = d[0] << 8 | d[1];
    int32_t x1 = (ut - (int32_t)AC6) * (int32_t)AC5 >> 15;
    int32_t den = x1 + MD;
    if (!den) return;
    int32_t x2 = ((int32_t)MC << 11) / den;
    B5 = x1 + x2;
    tempCc = ((B5 + 8) >> 4) * 10;
    bmpBusyTemp = false;
  } else {
    if (!rd(BMP, 0xF6, d, 3)) return;
    int32_t up = ((int32_t)d[0] << 16 | d[1] << 8 | d[2]) >> 7;
    int32_t b6 = B5 - 4000;
    int32_t x1 = (B2_ * (b6 * b6 >> 12)) >> 11;
    int32_t x2 = AC2 * b6 >> 11;
    int32_t b3 = ((((int32_t)AC1 * 4 + x1 + x2) << 1) + 2) / 4;
    x1 = AC3 * b6 >> 13;
    x2 = (B1_ * (b6 * b6 >> 12)) >> 16;
    int32_t x3 = (x1 + x2 + 2) >> 2;
    uint32_t b4 = AC4 * (uint32_t)(x3 + 32768) >> 15;
    uint32_t b7 = ((uint32_t)up - b3) * (50000 >> 1);
    if (!b4) return;
    int32_t p = b7 < 0x80000000 ? (b7 * 2) / b4 : (b7 / b4) * 2;
    x1 = (p >> 8) * (p >> 8);
    x1 = (x1 * 3038) >> 16;
    x2 = (-7357 * p) >> 16;
    pressPa = p + ((x1 + x2 + 3791) >> 4);
  }
  if (++bmpStep % 50 == 0) {  // sıcaklık saniyede bir yeter
    wr(BMP, 0xF4, 0x2E);
    bmpBusyTemp = true;
  } else {
    wr(BMP, 0xF4, 0x74);
  }
}

void sensorsRead(sky::SensorFrame& f) {
  uint8_t d[14];
  f.t_ms = millis();
  if (rd(MPU, 0x3B, d, 14)) {
    for (int i = 0; i < 3; i++) {
      f.acc[i] = be(d + 2 * i);
      f.gyro[i] = be(d + 8 + 2 * i);
    }
  }  // okuma başarısızsa eski değer kalır; uçuş kodu donmuş değeri arıza sayar
  bmpPoll();
  f.press_pa = pressPa;
  f.temp_cc = tempCc;
}
