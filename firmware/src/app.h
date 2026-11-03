// Görevler arası paylaşılan tipler, kuyruklar ve yardımcılar.
#pragma once
#include <Arduino.h>
#include <freertos/FreeRTOS.h>
#include <freertos/queue.h>
#include <freertos/semphr.h>

#include "config.h"
#include "sslink.h"

// ---- Kuyruk elemanları ----
struct RawMsg {          // seri hattan gelen ham veri (MAVLink veya telsiz paketi)
  uint16_t len;
  uint8_t data[300];
};

struct PlainPkt {        // şifrelenmeyi bekleyen telemetri / alarm
  uint8_t type;          // sslink::PacketType
  uint16_t len;
  uint8_t data[TELEMETRY_MAX_PLAIN];
};

enum EventKind : uint8_t {
  EV_INVALID_TAG,        // etiket doğrulanamadı
  EV_REPLAY,             // sayaç reddi
  EV_LOCKOUT,            // kötüye kullanım kilidi devreye girdi
  EV_CMD_ACCEPTED,
  EV_GPS_SUSPECT,
  EV_GPS_OK,
};

struct Event {
  EventKind kind;
  int32_t value;
  uint32_t t_ms;
};

// ---- Paylaşılan sensör durumu (sensor_task yazar, bridge_task okur) ----
struct SensorState {
  float baro_alt_m = 0;
  float baro_vz_mps = 0;
  float ax = 0, ay = 0, az = 0;
  bool from_feed = false;   // değerler Python beslemesinden mi geldi
  uint32_t t_ms = 0;
};

enum SystemState : uint8_t { ST_NORMAL = 0, ST_SUSPECT = 1, ST_ATTACK = 2 };

extern QueueHandle_t qFcRx;      // link -> bridge  (RawMsg)
extern QueueHandle_t qRadioRx;   // link -> command (RawMsg)
extern QueueHandle_t qPlain;     // bridge/monitor -> crypto (PlainPkt)
extern QueueHandle_t qEvents;    // tümü -> monitor (Event)
extern SemaphoreHandle_t sensorMutex;
extern SensorState gSensor;
extern volatile SystemState gState;
extern uint8_t gKey[16];

// ---- Seri hat (UART0) yardımcıları – link_task.cpp ----
// UART0 çerçeveli hat olduğu için Serial.print KULLANMA; slog() kullan.
void link_send(uint8_t type, const uint8_t* data, uint16_t len);
void slog(const char* fmt, ...);
void post_event(EventKind kind, int32_t value = 0);

// ---- Görev giriş noktaları ----
void link_task(void*);
void sensor_task(void*);
void bridge_task(void*);
void crypto_task(void*);
void command_task(void*);
void monitor_task(void*);
