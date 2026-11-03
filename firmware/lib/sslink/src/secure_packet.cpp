#include "secure_packet.h"

#include <string.h>

extern "C" {
#include "crypto_aead.h"
}

namespace sslink {

static void put_be32(uint8_t* p, uint32_t v) {
  p[0] = static_cast<uint8_t>(v >> 24);
  p[1] = static_cast<uint8_t>(v >> 16);
  p[2] = static_cast<uint8_t>(v >> 8);
  p[3] = static_cast<uint8_t>(v);
}

static uint32_t get_be32(const uint8_t* p) {
  return (static_cast<uint32_t>(p[0]) << 24) | (static_cast<uint32_t>(p[1]) << 16) |
         (static_cast<uint32_t>(p[2]) << 8) | p[3];
}

void sp_make_nonce(const uint8_t session[SP_SESSION_LEN], uint8_t dir,
                   uint32_t counter, uint8_t nonce[16]) {
  memcpy(nonce, session, SP_SESSION_LEN);
  nonce[8] = dir;
  nonce[9] = nonce[10] = nonce[11] = 0;
  put_be32(nonce + 12, counter);
}

size_t sp_seal(const uint8_t key[SP_KEY_LEN], const uint8_t session[SP_SESSION_LEN],
               uint8_t dir, uint32_t counter, uint8_t ptype,
               const uint8_t* pt, size_t pt_len, uint8_t* out, size_t out_cap) {
  if (out_cap < pt_len + SP_OVERHEAD) return 0;
  put_be32(out, counter);
  out[4] = ptype;
  uint8_t nonce[16];
  sp_make_nonce(session, dir, counter, nonce);
  unsigned long long clen = 0;
  if (crypto_aead_encrypt(out + SP_HEADER_LEN, &clen, pt, pt_len, out, SP_HEADER_LEN,
                          nullptr, nonce, key) != 0)
    return 0;
  return SP_HEADER_LEN + static_cast<size_t>(clen);
}

bool sp_open(const uint8_t key[SP_KEY_LEN], const uint8_t session[SP_SESSION_LEN],
             uint8_t dir, const uint8_t* pkt, size_t pkt_len,
             uint32_t* counter, uint8_t* ptype, uint8_t* pt_out, size_t pt_cap,
             size_t* pt_len) {
  if (pkt_len < SP_OVERHEAD || pt_cap < pkt_len - SP_OVERHEAD) return false;
  uint32_t ctr = get_be32(pkt);
  uint8_t nonce[16];
  sp_make_nonce(session, dir, ctr, nonce);
  unsigned long long mlen = 0;
  if (crypto_aead_decrypt(pt_out, &mlen, nullptr, pkt + SP_HEADER_LEN,
                          pkt_len - SP_HEADER_LEN, pkt, SP_HEADER_LEN, nonce, key) != 0)
    return false;
  *counter = ctr;
  *ptype = pkt[4];
  *pt_len = static_cast<size_t>(mlen);
  return true;
}

}  // namespace sslink
