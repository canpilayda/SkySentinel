#include "app.h"
#include <string.h>
namespace sky {

bool FlightSide::onFrame(uint8_t type, const uint8_t* d, size_t n) {
  if (type == FT_SENSOR && n == sizeof(SensorFrame)) {
    SensorFrame f;
    memcpy(&f, d, sizeof f);
    now = f.t_ms;
    flight.step(decodeSensor(f));
    return true;
  }
  if (type == FT_GPS) {
    if (nmea.sentence((const char*)d, n)) flight.gpsUpdate(nmea.fix(), now);
  } else if (type == FT_NEW_FLIGHT) {
    flight.newFlight();
  }
  return false;
}

void FlightSide::event(uint32_t t, uint8_t ev, uint8_t arg, float alt) {
  EventBody e{t, ev, arg, (int32_t)(alt * 100)};
  out_.frame(FT_EVENT, &e, sizeof e);
}

void LinkSide::ev(uint32_t t, uint8_t e, uint8_t arg) {
  EventBody b{t, e, arg, 0};
  out_.frame(FT_EVENT, &b, sizeof b);
}

void LinkSide::onFrame(uint8_t type, const uint8_t* d, size_t n, const Telemetry& snap) {
  if (type == FT_COMMAND) {
    CommandBody c;
    uint32_t t0 = us_();
    CmdResult r = link.open(d, n, snap.t_ms, c);
    uint32_t dt = us_() - t0;
    if (dt > cryptoUs_) cryptoUs_ = dt > 65535 ? 65535 : dt;
    if (r == CR_OK) {
      if (c.cmd == CMD_GPS_EXCLUDE) gpsExcluded_ = true;
      if (c.cmd == CMD_GPS_INCLUDE) gpsExcluded_ = false;
      if (c.cmd == CMD_BEACON_ON) beacon_ = true;
      if (c.cmd == CMD_BEACON_OFF) beacon_ = false;
      if (c.cmd == CMD_SAFE_ON) gpsExcluded_ = true;
      if (c.cmd == CMD_SAFE_OFF) gpsExcluded_ = false;
    }
    // Çöp paket selinde seri hattı günlükle doldurma: yalnızca kabul edilenleri bildir.
    if (r == CR_OK) ev(snap.t_ms, EV_CMD, c.cmd);
  } else if (type == FT_KEY && n == KEY_LEN) {
    // Anahtar yalnızca rampada ve yalnızca kablodan. Telsiz UART'ından gelen FT_KEY main.cpp'de atılır.
    if (snap.phase == PH_PAD) ev(snap.t_ms, EV_KEY_LOADED, link.loadKey(d));
  }
}

void LinkSide::tick(const Telemetry& snap, uint16_t loopMaxUs) {
  link.tick(snap.t_ms);
  const LinkStats& s = link.stats();
  if (s.alarm != alarm_) {
    alarm_ = s.alarm;
    ev(snap.t_ms, EV_LINK_ALARM, alarm_);
  }
  if (snap.t_ms - lastTm_ < cfg_.telemetry_period_ms) return;
  // Saati ızgaraya oturt: 50 Hz örnekleme ile 100 ms periyot kaymasın.
  lastTm_ = snap.t_ms - snap.t_ms % cfg_.telemetry_period_ms;
  Telemetry t = snap;
  if (s.safeMode) t.flags |= FL_SAFE_MODE;
  if (s.alarm) t.flags |= FL_LINK_ALARM;
  if (beacon_) t.flags |= FL_BEACON;
  t.rx_ok = s.ok;
  t.rx_bad = s.bad;
  t.rx_replay = s.replay;
  t.rx_expired = s.expired;
  t.rx_bad_10s = s.bad10s;
  t.last_cmd_ctr = s.lastCtr;
  t.last_cmd_result = s.lastResult;
  t.loop_max_us = loopMaxUs;
  t.crypto_us = cryptoUs_;
  uint8_t pkt[TM_PACKET_LEN];
  uint32_t t0 = us_();
  size_t n = link.seal(t, pkt, sizeof pkt);
  uint32_t dt = us_() - t0;
  cryptoUs_ = dt > 65535 ? 65535 : dt;
  if (n) out_.frame(FT_TELEMETRY, pkt, n);
}
}  // namespace sky
