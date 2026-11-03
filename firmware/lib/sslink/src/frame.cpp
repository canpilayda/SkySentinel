#include "frame.h"

namespace sslink {

uint16_t crc16_ccitt(const uint8_t* data, size_t len, uint16_t crc) {
  for (size_t i = 0; i < len; ++i) {
    crc ^= static_cast<uint16_t>(data[i]) << 8;
    for (int b = 0; b < 8; ++b)
      crc = (crc & 0x8000) ? static_cast<uint16_t>((crc << 1) ^ 0x1021)
                           : static_cast<uint16_t>(crc << 1);
  }
  return crc;
}

size_t frame_encode(uint8_t type, const uint8_t* payload, uint16_t len,
                    uint8_t* out, size_t out_cap) {
  if (len > FRAME_MAX_PAYLOAD || out_cap < len + FRAME_OVERHEAD) return 0;
  out[0] = FRAME_SOF1;
  out[1] = FRAME_SOF2;
  out[2] = type;
  out[3] = static_cast<uint8_t>(len & 0xFF);
  out[4] = static_cast<uint8_t>(len >> 8);
  for (uint16_t i = 0; i < len; ++i) out[5 + i] = payload[i];
  uint16_t crc = crc16_ccitt(out + 2, 3 + len);
  out[5 + len] = static_cast<uint8_t>(crc & 0xFF);
  out[6 + len] = static_cast<uint8_t>(crc >> 8);
  return len + FRAME_OVERHEAD;
}

bool FrameParser::feed(uint8_t b) {
  switch (state_) {
    case S_SOF1:
      if (b == FRAME_SOF1) state_ = S_SOF2;
      return false;
    case S_SOF2:
      state_ = (b == FRAME_SOF2) ? S_TYPE : (b == FRAME_SOF1 ? S_SOF2 : S_SOF1);
      return false;
    case S_TYPE:
      type_ = b;
      state_ = S_LEN_L;
      return false;
    case S_LEN_L:
      len_ = b;
      state_ = S_LEN_H;
      return false;
    case S_LEN_H:
      len_ |= static_cast<uint16_t>(b) << 8;
      idx_ = 0;
      if (len_ > FRAME_MAX_PAYLOAD) {
        state_ = S_SOF1;
        return false;
      }
      state_ = len_ ? S_PAYLOAD : S_CRC_L;
      return false;
    case S_PAYLOAD:
      buf_[idx_++] = b;
      if (idx_ == len_) state_ = S_CRC_L;
      return false;
    case S_CRC_L:
      crc_rx_ = b;
      state_ = S_CRC_H;
      return false;
    case S_CRC_H: {
      crc_rx_ |= static_cast<uint16_t>(b) << 8;
      state_ = S_SOF1;
      uint8_t hdr[3] = {type_, static_cast<uint8_t>(len_ & 0xFF), static_cast<uint8_t>(len_ >> 8)};
      uint16_t crc = crc16_ccitt(hdr, 3);
      crc = crc16_ccitt(buf_, len_, crc);
      if (crc == crc_rx_) return true;
      ++crc_errors_;
      return false;
    }
  }
  return false;
}

}  // namespace sslink
