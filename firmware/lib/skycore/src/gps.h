#pragma once
#include <stdint.h>
namespace sky {
struct GpsFix {
  bool valid = false;
  int32_t lat_e7 = 0, lon_e7 = 0;
  float alt_m = 0, speed_mps = 0, course_deg = 0;
  uint8_t sats = 0;
};
// Tek bir NMEA cümlesini işler ($..GGA ve $..RMC). Sağlama toplamı yanlışsa yok sayar.
class NmeaParser {
 public:
  // GGA işlendiyse true (yeni konum+irtifa hazır).
  bool sentence(const char* s, uint32_t n);
  const GpsFix& fix() const { return fix_; }
  uint32_t errors() const { return errors_; }
 private:
  GpsFix fix_;
  uint32_t errors_ = 0;
};
}  // namespace sky
