// Sensör görevi (50 Hz): Python beslemesi yoksa Wokwi'deki MPU6050 ve BMP180'i okur.
#include <Adafruit_BMP085.h>
#include <Adafruit_MPU6050.h>

#include "app.h"

void sensor_task(void*) {
  Adafruit_MPU6050 mpu;
  Adafruit_BMP085 bmp;  // BMP180 ile uyumlu
  bool mpu_ok = mpu.begin();
  bool bmp_ok = bmp.begin();
  if (!mpu_ok) slog("MPU6050 bulunamadi");
  if (!bmp_ok) slog("BMP180 bulunamadi");

  float prev_alt = NAN;
  uint32_t prev_t = millis();
  TickType_t last = xTaskGetTickCount();
  for (;;) {
    vTaskDelayUntil(&last, pdMS_TO_TICKS(20));
    uint32_t now = millis();

    xSemaphoreTake(sensorMutex, portMAX_DELAY);
    bool feed_fresh = gSensor.from_feed && (now - gSensor.t_ms) < SENSOR_FEED_TIMEOUT_MS;
    xSemaphoreGive(sensorMutex);
    if (feed_fresh) continue;  // değerleri link_task (SENSOR_FEED) güncelliyor

    SensorState s;
    if (mpu_ok) {
      sensors_event_t a, g, t;
      mpu.getEvent(&a, &g, &t);
      s.ax = a.acceleration.x;
      s.ay = a.acceleration.y;
      s.az = a.acceleration.z;
    }
    if (bmp_ok) {
      s.baro_alt_m = bmp.readAltitude();  // TODO: yer seviyesi basıncıyla kalibre et
      float dt = (now - prev_t) / 1000.0f;
      if (!isnan(prev_alt) && dt > 0) {
        float vz = (s.baro_alt_m - prev_alt) / dt;
        s.baro_vz_mps = 0.8f * gSensor.baro_vz_mps + 0.2f * vz;  // basit alçak geçiren
      }
      prev_alt = s.baro_alt_m;
      prev_t = now;
    }
    s.from_feed = false;
    s.t_ms = now;
    xSemaphoreTake(sensorMutex, portMAX_DELAY);
    gSensor = s;
    xSemaphoreGive(sensorMutex);
  }
}
