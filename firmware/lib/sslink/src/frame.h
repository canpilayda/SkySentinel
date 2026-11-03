// Seri hat çerçevesi (ESP32 <-> Python). Ayrıntı: docs/02_protokol.md
//   | 0xA5 0x5A | tip | uzunluk (LE16) | veri | CRC16-CCITT (LE16) |
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace sslink {

constexpr uint8_t FRAME_SOF1 = 0xA5;
constexpr uint8_t FRAME_SOF2 = 0x5A;
constexpr uint16_t FRAME_MAX_PAYLOAD = 512;
constexpr size_t FRAME_OVERHEAD = 7;  // SOF(2) + tip(1) + uzunluk(2) + CRC(2)

enum FrameType : uint8_t {
  FT_SENSOR_FEED = 0x01,  // PC -> ESP32
  FT_FC_MAVLINK = 0x02,   // PC -> ESP32 (uçuş kontrolcüsü UART'ı)
  FT_RADIO_TX = 0x03,     // ESP32 -> PC (telsize)
  FT_RADIO_RX = 0x04,     // PC -> ESP32 (telsizden)
  FT_FC_CMD = 0x05,       // ESP32 -> PC (doğrulanmış komut, SITL'e)
  FT_STATUS = 0x06,       // ESP32 -> PC
  FT_LOG = 0x07,          // ESP32 -> PC
  FT_TIMING = 0x08,       // ESP32 -> PC (H1 ölçümleri)
  FT_PING = 0x7E,         // yankı
};

uint16_t crc16_ccitt(const uint8_t* data, size_t len, uint16_t crc = 0xFFFF);

// Çerçeveyi `out`a yazar; yazılan bayt sayısını, sığmazsa 0 döndürür.
size_t frame_encode(uint8_t type, const uint8_t* payload, uint16_t len,
                    uint8_t* out, size_t out_cap);

// Bayt bayt beslenen ayrıştırıcı. feed() true döndürdüğünde type()/payload()
// geçerli bir çerçeveyi gösterir (bir sonraki feed()'e kadar).
class FrameParser {
 public:
  bool feed(uint8_t b);
  uint8_t type() const { return type_; }
  const uint8_t* payload() const { return buf_; }
  uint16_t length() const { return len_; }
  uint32_t crcErrors() const { return crc_errors_; }
  void reset() { state_ = S_SOF1; }

 private:
  enum State { S_SOF1, S_SOF2, S_TYPE, S_LEN_L, S_LEN_H, S_PAYLOAD, S_CRC_L, S_CRC_H };
  State state_ = S_SOF1;
  uint8_t type_ = 0;
  uint16_t len_ = 0, idx_ = 0, crc_rx_ = 0;
  uint32_t crc_errors_ = 0;
  uint8_t buf_[FRAME_MAX_PAYLOAD];
};

}  // namespace sslink
