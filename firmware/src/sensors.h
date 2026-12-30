#pragma once
#include "protocol.h"
// Gerçek sensörler: MPU6050 (0x68) ve BMP180 (0x77).
bool sensorsBegin();                       // ikisi de yanıt verirse true
bool sensorsPresent(bool& mpu, bool& bmp);
void sensorsRead(sky::SensorFrame& f);     // bloklamaz, ~1 ms
