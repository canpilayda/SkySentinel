// Minimal MAVLink v1/v2 çerçeve ayırıcı. Tam MAVLink kütüphanesi yerine
// yalnızca çerçeve sınırlarını ve ihtiyaç duyulan mesajları çözer.
// TODO(İP3): CRC_EXTRA tablosuyla MAVLink CRC kontrolü ekle.
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace sslink {

constexpr size_t MAV_MAX_FRAME = 280;  // v2: 10 + 255 + 2 + 13
constexpr uint32_t MAVLINK_MSG_ID_GLOBAL_POSITION_INT = 33;
constexpr uint32_t MAVLINK_MSG_ID_COMMAND_LONG = 76;

class MavlinkSplitter {
 public:
  // Bir bayt besle; tam bir çerçeve tamamlanınca true döner.
  bool feed(uint8_t b);
  const uint8_t* frame() const { return buf_; }
  size_t frameLen() const { return len_; }
  uint32_t msgId() const;
  const uint8_t* payload() const;
  uint8_t payloadLen() const { return buf_[1]; }

 private:
  uint8_t buf_[MAV_MAX_FRAME];
  size_t idx_ = 0, len_ = 0, expected_ = 0;
};

struct GlobalPositionInt {
  uint32_t time_boot_ms;
  int32_t lat, lon;        // derece * 1e7
  int32_t alt_mm;          // MSL
  int32_t relative_alt_mm; // kalkış noktasına göre
  int16_t vx, vy, vz;      // cm/s (NED; vz aşağı pozitif)
  uint16_t hdg;
};

// MAVLink2 sondaki sıfırları kırptığı için kısa payload sıfırla doldurulur.
bool decode_global_position_int(const uint8_t* payload, uint8_t len, GlobalPositionInt* out);

}  // namespace sslink
