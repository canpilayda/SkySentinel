// Seri hat görevi: UART0'dan gelen çerçeveleri ayrıştırıp ilgili kuyruğa dağıtır.
#include <stdarg.h>

#include "app.h"

static SemaphoreHandle_t txMutex = nullptr;

void link_send(uint8_t type, const uint8_t* data, uint16_t len) {
  static uint8_t buf[sslink::FRAME_MAX_PAYLOAD + sslink::FRAME_OVERHEAD];
  if (!txMutex) return;
  xSemaphoreTake(txMutex, portMAX_DELAY);
  size_t n = sslink::frame_encode(type, data, len, buf, sizeof(buf));
  if (n) Serial.write(buf, n);
  xSemaphoreGive(txMutex);
}

void slog(const char* fmt, ...) {
  char msg[160];
  va_list ap;
  va_start(ap, fmt);
  int n = vsnprintf(msg, sizeof(msg), fmt, ap);
  va_end(ap);
  if (n < 0) return;
  link_send(sslink::FT_LOG, reinterpret_cast<uint8_t*>(msg),
            static_cast<uint16_t>(n < (int)sizeof(msg) ? n : sizeof(msg) - 1));
}

void post_event(EventKind kind, int32_t value) {
  Event e{kind, value, millis()};
  xQueueSend(qEvents, &e, 0);
}

static void push_raw(QueueHandle_t q, const uint8_t* data, uint16_t len) {
  RawMsg m;
  if (len > sizeof(m.data)) return;
  m.len = len;
  memcpy(m.data, data, len);
  if (xQueueSend(q, &m, 0) != pdTRUE) slog("kuyruk dolu, paket atildi");
}

void link_task(void*) {
  txMutex = xSemaphoreCreateMutex();
  sslink::FrameParser parser;
  for (;;) {
    while (Serial.available()) {
      if (!parser.feed(static_cast<uint8_t>(Serial.read()))) continue;
      const uint8_t* p = parser.payload();
      uint16_t len = parser.length();
      switch (parser.type()) {
        case sslink::FT_PING:
          link_send(sslink::FT_PING, p, len);  // yankı (bridge/rfc2217_smoke_test.py)
          break;
        case sslink::FT_FC_MAVLINK:
          push_raw(qFcRx, p, len);
          break;
        case sslink::FT_RADIO_RX:
          push_raw(qRadioRx, p, len);
          break;
        case sslink::FT_SENSOR_FEED:
          if (len >= 32 && xSemaphoreTake(sensorMutex, pdMS_TO_TICKS(5))) {
            // bridge/sensor_feed.py: <I f f f f f f f
            float v[7];
            memcpy(v, p + 4, sizeof(v));
            gSensor.baro_alt_m = v[0];
            gSensor.ax = v[2];
            gSensor.ay = v[3];
            gSensor.az = v[4];
            gSensor.baro_vz_mps = v[5];
            gSensor.from_feed = true;
            gSensor.t_ms = millis();
            xSemaphoreGive(sensorMutex);
          }
          break;
        default:
          break;
      }
    }
    vTaskDelay(pdMS_TO_TICKS(1));
  }
}
