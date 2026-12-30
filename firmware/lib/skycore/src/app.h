// Uçuş ve bağlantı katmanlarını birleştirir. ESP32'de iki yarısı AYRI çekirdeklerde çalışır:
//   flight*  -> 1. çekirdek (sensör + paraşüt)     link* -> 0. çekirdek (şifreleme + telsiz)
// Aradaki tek bağ: uçuştan bağlantıya telemetri kopyası, bağlantıdan uçuşa GPS_EXCLUDE bayrağı.
#pragma once
#include "flight.h"
#include "framing.h"
#include "security.h"
namespace sky {

struct FrameOut {
  virtual ~FrameOut() {}
  virtual void frame(uint8_t type, const void* data, size_t n) = 0;
};

class FlightSide : public EventSink {
 public:
  FlightSide(const Config& c, Store& s, FrameOut& out) : flight(c, s, *this), out_(out) {}
  // Sensör çerçevesi işlendiyse true (telemetri kopyası yenilenmeli).
  bool onFrame(uint8_t type, const uint8_t* d, size_t n);
  void event(uint32_t t, uint8_t ev, uint8_t arg, float alt) override;
  Flight flight;
  NmeaParser nmea;
  uint32_t now = 0;
 private:
  FrameOut& out_;
};

class LinkSide {
 public:
  LinkSide(const Config& c, Store& s, FrameOut& out, uint32_t (*micros)()) : link(c, s), cfg_(c), out_(out), us_(micros) {}
  void onFrame(uint8_t type, const uint8_t* d, size_t n, const Telemetry& snap);
  // Zamanı geldiyse telemetriyi şifreleyip gönderir.
  void tick(const Telemetry& snap, uint16_t loopMaxUs);
  bool gpsExcluded() const { return gpsExcluded_; }
  bool beacon() const { return beacon_; }
  Link link;
 private:
  void ev(uint32_t t, uint8_t e, uint8_t arg);
  const Config& cfg_;
  FrameOut& out_;
  uint32_t (*us_)();
  uint32_t lastTm_ = 0;
  uint16_t cryptoUs_ = 0;
  bool gpsExcluded_ = false, beacon_ = false, alarm_ = false;
};
}  // namespace sky
