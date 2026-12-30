// Gömülü güvenlik katmanı: Ascon-AEAD128, sayaç/nonce yönetimi, komut denetimi.
#pragma once
#include "config.h"
#include "protocol.h"
namespace sky {

// Kalıcı bellek arayüzü (ESP32'de NVS, testte RAM).
struct Store {
  virtual ~Store() {}
  virtual bool save(const char* key, const void* data, size_t n) = 0;
  virtual bool load(const char* key, void* data, size_t n) = 0;
};

enum Direction : uint8_t { DIR_DOWN = 1, DIR_UP = 2 };

void aeadEncrypt(const uint8_t key[16], const uint8_t nonce[16], const void* ad, size_t adlen,
                 const void* pt, size_t n, uint8_t* out /* n+16 */);
bool aeadDecrypt(const uint8_t key[16], const uint8_t nonce[16], const void* ad, size_t adlen,
                 const uint8_t* ct, size_t n /* etiket dahil */, void* pt);
void makeNonce(uint8_t dir, uint16_t epoch, uint32_t counter, uint8_t out[16]);
void deriveKey(const uint8_t master[16], uint8_t dir, uint8_t out[16]);

struct LinkStats {
  uint16_t ok = 0, bad = 0, replay = 0, expired = 0, bad10s = 0;
  uint32_t lastCtr = 0;
  uint8_t lastResult = CR_NONE;
  bool alarm = false, safeMode = false;
};

class Link {
 public:
  Link(const Config& cfg, Store& store) : cfg_(cfg), store_(store) {}
  // Açılış sayacını artırıp kaydeder. Kaydedemezse şifreleme kapalı kalır (nonce tekrarı olmasın).
  void begin();
  bool loadKey(const uint8_t master[16]);  // anahtarı kaydeder ve yeni açılış numarası alır
  bool ready() const { return keyed_ && epochOk_; }
  uint16_t epoch() const { return epoch_; }

  // Dönüş: paket uzunluğu, gönderilemiyorsa 0.
  size_t seal(const Telemetry& tm, uint8_t* out, size_t cap);
  CmdResult open(const uint8_t* pkt, size_t n, uint32_t now_ms, CommandBody& cmd);
  void tick(uint32_t now_ms);
  const LinkStats& stats() const { return st_; }

 private:
  void noteBad(uint32_t now_ms);
  bool newEpoch();
  void derive();
  const Config& cfg_;
  Store& store_;
  uint8_t kDown_[16], kUp_[16], master_[16];
  bool keyed_ = false, epochOk_ = false;
  uint16_t epoch_ = 0;
  uint32_t txCtr_ = 0;
  uint16_t rxEpoch_ = 0;
  uint32_t rxCtr_ = 0;
  uint16_t bins_[10] = {0};  // son 10 saniye, saniye başına geçersiz paket
  uint32_t binSec_ = 0;
  bool locked_ = false;
  uint32_t lockUntil_ = 0;
  LinkStats st_;
};
}  // namespace sky
