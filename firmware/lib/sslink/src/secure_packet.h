// Telsiz üzerindeki güvenli paket (Ascon-AEAD128, NIST SP 800-232).
//   | sayaç (BE32) | tip (1B) | şifreli veri | etiket (16B) |
//   AD = ilk 5 bayt (sayaç + tip)
//   Nonce = oturum (8B) | yön (1B) | 00 00 00 | sayaç (BE32)
#pragma once
#include <stddef.h>
#include <stdint.h>

namespace sslink {

constexpr size_t SP_KEY_LEN = 16;
constexpr size_t SP_SESSION_LEN = 8;
constexpr size_t SP_HEADER_LEN = 5;
constexpr size_t SP_TAG_LEN = 16;
constexpr size_t SP_OVERHEAD = SP_HEADER_LEN + SP_TAG_LEN;

enum Direction : uint8_t { DIR_DOWNLINK = 0x00, DIR_UPLINK = 0x01 };

enum PacketType : uint8_t {
  PT_TELEMETRY = 0x10,
  PT_ALERT = 0x11,
  PT_COMMAND = 0x20,
  PT_HEARTBEAT = 0x30,
};

void sp_make_nonce(const uint8_t session[SP_SESSION_LEN], uint8_t dir,
                   uint32_t counter, uint8_t nonce[16]);

// Paketi mühürler. Dönüş: paket uzunluğu (pt_len + 21) veya hata/yer yoksa 0.
size_t sp_seal(const uint8_t key[SP_KEY_LEN], const uint8_t session[SP_SESSION_LEN],
               uint8_t dir, uint32_t counter, uint8_t ptype,
               const uint8_t* pt, size_t pt_len, uint8_t* out, size_t out_cap);

// Etiketi doğrular ve çözer. Replay kontrolü YAPMAZ (bkz. ReplayGuard).
// Başarılıysa true; counter/ptype/pt_out/pt_len doldurulur.
bool sp_open(const uint8_t key[SP_KEY_LEN], const uint8_t session[SP_SESSION_LEN],
             uint8_t dir, const uint8_t* pkt, size_t pkt_len,
             uint32_t* counter, uint8_t* ptype, uint8_t* pt_out, size_t pt_cap,
             size_t* pt_len);

}  // namespace sslink
