#include "framing.h"
#include <string.h>
namespace sky {
uint16_t crc16(const uint8_t* p, size_t n, uint16_t crc) {
  while (n--) {
    crc ^= (uint16_t)(*p++) << 8;
    for (int i = 0; i < 8; i++) crc = (crc & 0x8000) ? (crc << 1) ^ 0x1021 : crc << 1;
  }
  return crc;
}

size_t frameEncode(uint8_t type, const void* data, size_t n, uint8_t* out, size_t cap) {
  if (n > FRAME_MAX || cap < n + 5) return 0;
  out[0] = FRAME_SYNC;
  out[1] = type;
  out[2] = (uint8_t)n;
  memcpy(out + 3, data, n);
  uint16_t c = crc16(out + 1, n + 2);
  out[n + 3] = c & 0xFF;
  out[n + 4] = c >> 8;
  return n + 5;
}

bool FrameParser::push(uint8_t b) {
  if (done_) {  // önceki çerçeveyi şimdi at
    memmove(buf_, buf_ + done_, have_ - done_);
    have_ -= done_;
    done_ = 0;
  }
  buf_[have_++] = b;
  return tryParse();
}

bool FrameParser::tryParse() {
  for (;;) {
    size_t s = 0;
    while (s < have_ && (buf_[s] != FRAME_SYNC || (s + 2 < have_ && buf_[s + 2] > FRAME_MAX))) s++;
    if (s) {
      memmove(buf_, buf_ + s, have_ - s);
      have_ -= s;
    }
    if (have_ < 3 || have_ < (size_t)buf_[2] + 5) return false;
    size_t n = buf_[2];
    uint16_t c = buf_[n + 3] | (uint16_t)buf_[n + 4] << 8;
    if (crc16(buf_ + 1, n + 2) == c) {
      size_ = n;
      done_ = n + 5;
      return true;
    }
    // CRC hatası: yalnızca bu senkron baytını at, içeride gizli gerçek çerçeve olabilir.
    crcErrors_++;
    memmove(buf_, buf_ + 1, --have_);
  }
}
}  // namespace sky
