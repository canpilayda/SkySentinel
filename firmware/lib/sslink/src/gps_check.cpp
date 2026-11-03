#include "gps_check.h"

#include <math.h>

namespace sslink {

GpsVerdict GpsCheck::update(float gps_alt_m, float gps_vz_mps, float baro_alt_m,
                            float baro_vz_mps) {
  float raw_diff = gps_alt_m - baro_alt_m;
  if (calib_n_ < cfg_.calib_samples) {
    calib_sum_ += raw_diff;
    ++calib_n_;
    offset_ = static_cast<float>(calib_sum_ / calib_n_);
    return verdict_;
  }
  last_alt_diff_ = raw_diff - offset_;
  last_vz_diff_ = gps_vz_mps - baro_vz_mps;
  bool bad = fabsf(last_alt_diff_) > cfg_.alt_diff_m || fabsf(last_vz_diff_) > cfg_.vz_diff_mps;
  if (bad) {
    good_run_ = 0;
    if (bad_run_ < 255) ++bad_run_;
    if (bad_run_ >= cfg_.confirm) verdict_ = GPS_SUSPECT;
  } else {
    bad_run_ = 0;
    if (good_run_ < 255) ++good_run_;
    // Histerezis: şüpheden çıkmak için daha uzun temiz süre gerekir
    if (good_run_ >= cfg_.confirm * 4) verdict_ = GPS_OK;
  }
  return verdict_;
}

}  // namespace sslink
