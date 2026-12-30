#pragma once
#include "protocol.h"
namespace sky {
uint16_t crc16(const uint8_t* p, size_t n, uint16_t crc = 0xFFFF);  // CCITT-FALSE
// out en az n+5 bayt olmalı; yazılan uzunluğu döndürür, veri sığmazsa 0.
size_t frameEncode(uint8_t type, const void* data, size_t n, uint8_t* out, size_t cap);

class FrameParser {
 public:
  // Tam ve CRC'si doğru bir çerçeve bitince true döner.
  bool push(uint8_t b);
  uint8_t type() const { return buf_[1]; }
  const uint8_t* data() const { return buf_ + 3; }
  size_t size() const { return size_; }
  uint32_t crcErrors() const { return crcErrors_; }

 private:
  bool tryParse();
  uint8_t buf_[FRAME_MAX + 5];
  size_t have_ = 0, size_ = 0, done_ = 0;
  uint32_t crcErrors_ = 0;
};
}  // namespace sky
