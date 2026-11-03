// MAVLink köprü görevi: uçuş kontrolcüsünden gelen MAVLink çerçevelerini toplar,
// GPS tutarlılık kontrolü yapar ve telemetri paketlerine doldurup crypto'ya iletir.
#include "app.h"

static void flush(PlainPkt& pkt) {
  if (pkt.len == 0) return;
  if (xQueueSend(qPlain, &pkt, 0) != pdTRUE) slog("qPlain dolu, telemetri atildi");
  pkt.len = 0;
}

void bridge_task(void*) {
  sslink::MavlinkSplitter splitter;
  sslink::GpsCheckConfig gcfg;
  gcfg.alt_diff_m = GPS_BARO_ALT_DIFF_M;
  gcfg.vz_diff_mps = GPS_BARO_VZ_DIFF_MPS;
  sslink::GpsCheck gps(gcfg);

  PlainPkt pkt{};
  pkt.type = sslink::PT_TELEMETRY;
  uint32_t first_ms = 0;
  RawMsg in;

  for (;;) {
    if (xQueueReceive(qFcRx, &in, pdMS_TO_TICKS(20)) == pdTRUE) {
      for (uint16_t i = 0; i < in.len; ++i) {
        if (!splitter.feed(in.data[i])) continue;

        if (splitter.msgId() == sslink::MAVLINK_MSG_ID_GLOBAL_POSITION_INT) {
          sslink::GlobalPositionInt g;
          sslink::decode_global_position_int(splitter.payload(), splitter.payloadLen(), &g);
          xSemaphoreTake(sensorMutex, portMAX_DELAY);
          SensorState s = gSensor;
          xSemaphoreGive(sensorMutex);
          auto before = gps.verdict();
          auto v = gps.update(g.relative_alt_mm / 1000.0f, -g.vz / 100.0f, s.baro_alt_m,
                              s.baro_vz_mps);
          if (v != before) post_event(v == sslink::GPS_SUSPECT ? EV_GPS_SUSPECT : EV_GPS_OK,
                                      static_cast<int32_t>(gps.lastAltDiff() * 100));
        }

        size_t flen = splitter.frameLen();
        if (pkt.len + flen > TELEMETRY_MAX_PLAIN) flush(pkt);
        if (flen <= TELEMETRY_MAX_PLAIN) {
          if (pkt.len == 0) first_ms = millis();
          memcpy(pkt.data + pkt.len, splitter.frame(), flen);
          pkt.len += flen;
        }
      }
    }
    if (pkt.len && millis() - first_ms >= TELEMETRY_FLUSH_MS) flush(pkt);
  }
}
