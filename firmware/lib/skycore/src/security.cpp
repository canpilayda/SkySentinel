#include "security.h"
#include <string.h>
extern "C" {
#include "crypto_aead.h"
}
namespace sky {

void aeadEncrypt(const uint8_t key[16], const uint8_t nonce[16], const void* ad, size_t adlen,
                 const void* pt, size_t n, uint8_t* out) {
  unsigned long long clen;
  crypto_aead_encrypt(out, &clen, (const uint8_t*)pt, n, (const uint8_t*)ad, adlen, nullptr, nonce, key);
}

bool aeadDecrypt(const uint8_t key[16], const uint8_t nonce[16], const void* ad, size_t adlen,
                 const uint8_t* ct, size_t n, void* pt) {
  if (n < TAG_LEN) return false;
  unsigned long long mlen;
  return crypto_aead_decrypt((uint8_t*)pt, &mlen, nullptr, ct, n, (const uint8_t*)ad, adlen, nonce, key) == 0;
}

// | "SKY1" | yön | açılış no (2) | sayaç (4) | 0 (5) |
void makeNonce(uint8_t dir, uint16_t epoch, uint32_t counter, uint8_t out[16]) {
  memset(out, 0, 16);
  memcpy(out, "SKY1", 4);
  out[4] = dir;
  out[5] = epoch & 0xFF;
  out[6] = epoch >> 8;
  for (int i = 0; i < 4; i++) out[7 + i] = (counter >> (8 * i)) & 0xFF;
}

// Yön başına ayrı anahtar: ana anahtarla boş mesajın etiketi. "KDF1" öneki paket
// nonce'larıyla ("SKY1") asla çakışmaz.
void deriveKey(const uint8_t master[16], uint8_t dir, uint8_t out[16]) {
  uint8_t nonce[16] = {'K', 'D', 'F', '1', dir};
  aeadEncrypt(master, nonce, "SkySentinel", 11, "", 0, out);
}

void Link::derive() {
  deriveKey(master_, DIR_DOWN, kDown_);
  deriveKey(master_, DIR_UP, kUp_);
}

bool Link::newEpoch() {
  uint16_t e = 0;
  store_.load("epoch", &e, sizeof e);
  if (e == 0xFFFF) return false;  // tükendi: yeni anahtar gerekir
  e++;
  if (!store_.save("epoch", &e, sizeof e)) return false;
  uint16_t check = 0;
  if (!store_.load("epoch", &check, sizeof check) || check != e) return false;
  epoch_ = e;
  txCtr_ = 0;
  return true;
}

void Link::begin() {
  epochOk_ = newEpoch();
  keyed_ = store_.load("key", master_, sizeof master_);
  if (keyed_) derive();
}

bool Link::loadKey(const uint8_t master[16]) {
  if (!store_.save("key", master, 16)) return false;
  memcpy(master_, master, 16);
  derive();
  keyed_ = true;
  rxEpoch_ = 0;
  rxCtr_ = 0;
  // Açılış numarası sıfırlanmaz: aynı anahtar yeniden yüklense bile nonce tekrar etmez.
  epochOk_ = newEpoch();
  return epochOk_;
}

size_t Link::seal(const Telemetry& tm, uint8_t* out, size_t cap) {
  if (!ready() || cap < TM_PACKET_LEN || txCtr_ == 0xFFFFFFFF) return 0;
  SecureHeader h{FT_TELEMETRY, epoch_, ++txCtr_};
  uint8_t nonce[16];
  makeNonce(DIR_DOWN, h.epoch, h.counter, nonce);
  memcpy(out, &h, sizeof h);
  aeadEncrypt(kDown_, nonce, &h, sizeof h, &tm, sizeof tm, out + sizeof h);
  return TM_PACKET_LEN;
}

void Link::tick(uint32_t now_ms) {
  uint32_t sec = now_ms / 1000;
  if (sec != binSec_) {
    uint32_t step = sec > binSec_ ? sec - binSec_ : 10;
    if (step > 10) step = 10;
    for (uint32_t i = 1; i <= step; i++) bins_[(sec - step + i) % 10] = 0;
    binSec_ = sec;
  }
  uint32_t s = 0;
  for (auto b : bins_) s += b;
  st_.bad10s = s > 0xFFFF ? 0xFFFF : s;
  st_.alarm = s >= cfg_.bad_alarm_10s;
  if (cfg_.lockout && st_.alarm && !locked_) {
    locked_ = true;
    lockUntil_ = now_ms + cfg_.lockout_ms;
  }
  if (locked_ && (int32_t)(now_ms - lockUntil_) >= 0) locked_ = false;
}

void Link::noteBad(uint32_t now_ms) {
  tick(now_ms);
  st_.bad++;
  if (bins_[binSec_ % 10] < 0xFFFF) bins_[binSec_ % 10]++;
  tick(now_ms);
}

CmdResult Link::open(const uint8_t* pkt, size_t n, uint32_t now_ms, CommandBody& cmd) {
  tick(now_ms);
  auto done = [&](CmdResult r) { return (CmdResult)(st_.lastResult = r); };
  if (!ready()) return done(CR_NO_KEY);
  if (locked_) return done(CR_LOCKED);
  if (n != CMD_PACKET_LEN || pkt[0] != FT_COMMAND) {
    noteBad(now_ms);
    return done(CR_BAD_FORMAT);
  }
  SecureHeader h;
  memcpy(&h, pkt, sizeof h);
  uint8_t nonce[16];
  makeNonce(DIR_UP, h.epoch, h.counter, nonce);
  CommandBody body;
  if (!aeadDecrypt(kUp_, nonce, &h, sizeof h, pkt + sizeof h, n - sizeof h, &body)) {
    noteBad(now_ms);
    return done(CR_BAD_TAG);
  }
  // Buradan sonrası anahtarı bilen birinden geldi. (açılış, sayaç) kesin artmalı.
  if (h.epoch < rxEpoch_ || (h.epoch == rxEpoch_ && h.counter <= rxCtr_)) {
    st_.replay++;
    return done(CR_REPLAY);
  }
  // Araç yeniden başlarsa RAM'deki sayaç sıfırlanır; eski komutlar açılış numarasından elenir.
  if (body.target_epoch != epoch_) {
    st_.expired++;
    return done(CR_WRONG_BOOT);
  }
  // Geciktirme saldırısına karşı: süresi geçmiş veya fazla uzun ömürlü komut reddedilir.
  int32_t left = (int32_t)(body.expires_ms - now_ms);
  if (left < 0 || left > (int32_t)cfg_.cmd_max_ttl_ms) {
    st_.expired++;
    return done(CR_EXPIRED);
  }
  rxEpoch_ = h.epoch;
  rxCtr_ = h.counter;
  st_.lastCtr = h.counter;
  if (body.cmd < CMD_PING || body.cmd > CMD_BEACON_OFF) return done(CR_UNKNOWN);
  if (st_.safeMode && body.cmd != CMD_PING && body.cmd != CMD_SAFE_OFF) return done(CR_SAFE_BLOCKED);
  if (body.cmd == CMD_SAFE_ON) st_.safeMode = true;
  if (body.cmd == CMD_SAFE_OFF) st_.safeMode = false;
  st_.ok++;
  cmd = body;
  return done(CR_OK);
}
}  // namespace sky
