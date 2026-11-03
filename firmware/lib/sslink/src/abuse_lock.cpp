#include "abuse_lock.h"

namespace sslink {

// millis() taşmasına dayanıklı karşılaştırma
static inline bool before(uint32_t a, uint32_t b) { return static_cast<int32_t>(a - b) < 0; }

AbuseLock::AbuseLock(uint32_t window_ms, uint8_t max_invalid, uint32_t lockout_ms)
    : window_ms_(window_ms),
      lockout_ms_(lockout_ms),
      max_invalid_(max_invalid == 0 ? 1 : (max_invalid > CAPACITY ? CAPACITY : max_invalid)) {}

uint8_t AbuseLock::countInWindow(uint32_t now_ms) const {
  uint8_t n = 0;
  for (uint8_t i = 0; i < size_; ++i) {
    uint32_t t = stamps_[(head_ + CAPACITY - 1 - i) % CAPACITY];
    if (now_ms - t <= window_ms_) ++n;
  }
  return n;
}

bool AbuseLock::onInvalid(uint32_t now_ms) {
  stamps_[head_] = now_ms;
  head_ = (head_ + 1) % CAPACITY;
  if (size_ < CAPACITY) ++size_;
  if (!locked(now_ms) && countInWindow(now_ms) >= max_invalid_) {
    is_locked_ = true;
    lock_until_ = now_ms + lockout_ms_;
    ++lock_count_;
    size_ = 0;  // kilit sonrası pencereyi sıfırla
    return true;
  }
  return false;
}

bool AbuseLock::locked(uint32_t now_ms) const {
  return is_locked_ && before(now_ms, lock_until_);
}

}  // namespace sslink
