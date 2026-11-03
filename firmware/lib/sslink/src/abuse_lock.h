// Kötüye kullanım kilidi: kayan pencerede (window_ms) max_invalid kadar geçersiz
// paket gelirse komut kabulü lockout_ms boyunca durdurulur.
// Not: Kilit SADECE komut kabulünü durdurur; telemetri ve uçuş kontrolcüsünün
// kendi fail-safe davranışları etkilenmez (H6).
#pragma once
#include <stdint.h>

namespace sslink {

class AbuseLock {
 public:
  static constexpr uint8_t CAPACITY = 32;

  AbuseLock(uint32_t window_ms, uint8_t max_invalid, uint32_t lockout_ms);

  // Geçersiz paket bildir. Bu çağrıyla kilit devreye girdiyse true döner.
  bool onInvalid(uint32_t now_ms);
  bool locked(uint32_t now_ms) const;
  uint8_t countInWindow(uint32_t now_ms) const;
  uint32_t lockCount() const { return lock_count_; }

 private:
  uint32_t window_ms_, lockout_ms_;
  uint8_t max_invalid_;
  uint32_t stamps_[CAPACITY] = {0};
  uint8_t head_ = 0, size_ = 0;
  bool is_locked_ = false;
  uint32_t lock_until_ = 0;
  uint32_t lock_count_ = 0;
};

}  // namespace sslink
