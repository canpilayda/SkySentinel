// Gönderim sayacının yeniden başlatmada geri gitmemesi (nonce tekrarı olmaması).
//
// Her pakette flash'a yazmak flash ömrünü bitirir. Bunun yerine sayaç
// BLOCK büyüklüğünde bloklar halinde "rezerve" edilir:
//   - Açılışta: başlangıç = kayıtlı_sınır; yeni sınır = başlangıç + BLOCK yazılır.
//   - Sayaç sınıra ulaşınca: sınır += BLOCK yazılır.
// Beklenmedik reset olursa en fazla BLOCK kadar sayaç değeri boşa gider,
// ama aynı sayaç (dolayısıyla aynı nonce) asla iki kez kullanılmaz.
#pragma once
#include <stdint.h>

namespace sslink {

class CounterStore {
 public:
  virtual ~CounterStore() = default;
  virtual uint32_t loadLimit() = 0;          // yoksa 0
  virtual void saveLimit(uint32_t limit) = 0;
};

class ReservedCounter {
 public:
  static constexpr uint32_t BLOCK = 1024;

  explicit ReservedCounter(CounterStore& store) : store_(store) {}

  void begin() {
    value_ = store_.loadLimit();
    limit_ = value_ + BLOCK;
    store_.saveLimit(limit_);
  }

  // Bir sonraki sayaç değerini döndürür; 32 bit taşmada 0 (=oturum yenilenmeli).
  uint32_t next() {
    if (value_ == 0xFFFFFFFFu) return 0;
    ++value_;
    if (value_ >= limit_) {
      limit_ = (limit_ > 0xFFFFFFFFu - BLOCK) ? 0xFFFFFFFFu : limit_ + BLOCK;
      store_.saveLimit(limit_);
    }
    return value_;
  }

  uint32_t value() const { return value_; }

 private:
  CounterStore& store_;
  uint32_t value_ = 0;
  uint32_t limit_ = 0;
};

}  // namespace sslink
