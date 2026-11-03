// Yerinde GPS tutarlılık kontrolü: GPS irtifası ve dikey hızı, bağımsız
// barometre (ve IMU) ölçümleriyle karşılaştırılır.
// İlk `calib_samples` örnek, GPS–baro irtifa ofsetini (yer seviyesi farkı)
// öğrenmek için kullanılır; bu sırada karar NORMAL'dir.
#pragma once
#include <stdint.h>

namespace sslink {

struct GpsCheckConfig {
  float alt_diff_m = 8.0f;     // İP1'de kesinleşecek (config.h ile aynı tut)
  float vz_diff_mps = 2.0f;
  uint8_t confirm = 5;         // art arda kaç aykırı örnek -> SUSPECT
  uint16_t calib_samples = 50;
};

enum GpsVerdict : uint8_t { GPS_OK = 0, GPS_SUSPECT = 1 };

class GpsCheck {
 public:
  explicit GpsCheck(const GpsCheckConfig& cfg = GpsCheckConfig()) : cfg_(cfg) {}

  GpsVerdict update(float gps_alt_m, float gps_vz_mps, float baro_alt_m, float baro_vz_mps);
  GpsVerdict verdict() const { return verdict_; }
  float lastAltDiff() const { return last_alt_diff_; }
  float lastVzDiff() const { return last_vz_diff_; }
  bool calibrated() const { return calib_n_ >= cfg_.calib_samples; }

 private:
  GpsCheckConfig cfg_;
  double calib_sum_ = 0;
  uint16_t calib_n_ = 0;
  float offset_ = 0;
  uint8_t bad_run_ = 0, good_run_ = 0;
  GpsVerdict verdict_ = GPS_OK;
  float last_alt_diff_ = 0, last_vz_diff_ = 0;
};

}  // namespace sslink
