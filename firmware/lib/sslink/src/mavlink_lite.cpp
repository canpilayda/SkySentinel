#include "mavlink_lite.h"

#include <string.h>

namespace sslink {

bool MavlinkSplitter::feed(uint8_t b) {
  if (idx_ == 0) {
    if (b != 0xFD && b != 0xFE) return false;
    buf_[idx_++] = b;
    return false;
  }
  buf_[idx_++] = b;
  if (idx_ == 2) {  // uzunluk baytı geldi
    expected_ = (buf_[0] == 0xFD) ? (10 + b + 2) : (6 + b + 2);
  }
  if (buf_[0] == 0xFD && idx_ == 3 && (b & 0x01)) expected_ += 13;  // imzalı
  if (idx_ >= 3 && idx_ == expected_) {
    len_ = idx_;
    idx_ = 0;
    return true;
  }
  if (idx_ >= MAV_MAX_FRAME) idx_ = 0;
  return false;
}

uint32_t MavlinkSplitter::msgId() const {
  if (buf_[0] == 0xFD)
    return buf_[7] | (static_cast<uint32_t>(buf_[8]) << 8) | (static_cast<uint32_t>(buf_[9]) << 16);
  return buf_[5];
}

const uint8_t* MavlinkSplitter::payload() const { return buf_ + (buf_[0] == 0xFD ? 10 : 6); }

template <typename T>
static T rd(const uint8_t* p) {
  T v;
  memcpy(&v, p, sizeof(T));  // MAVLink little-endian; ESP32 ve x86 de LE
  return v;
}

bool decode_global_position_int(const uint8_t* payload, uint8_t len, GlobalPositionInt* out) {
  uint8_t p[28] = {0};
  if (len > sizeof(p)) len = sizeof(p);
  memcpy(p, payload, len);
  out->time_boot_ms = rd<uint32_t>(p + 0);
  out->lat = rd<int32_t>(p + 4);
  out->lon = rd<int32_t>(p + 8);
  out->alt_mm = rd<int32_t>(p + 12);
  out->relative_alt_mm = rd<int32_t>(p + 16);
  out->vx = rd<int16_t>(p + 20);
  out->vy = rd<int16_t>(p + 22);
  out->vz = rd<int16_t>(p + 24);
  out->hdg = rd<uint16_t>(p + 26);
  return true;
}

}  // namespace sslink
