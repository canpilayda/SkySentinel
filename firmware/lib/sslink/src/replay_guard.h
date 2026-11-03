// Sayaç tabanlı replay koruması: son kabul edilenden küçük veya eşit sayaç reddedilir.
// NOT: Yukarı hat için last_accepted NVS'de saklanmalı; yoksa modül yeniden
// başladığında eski komutlar tekrar kabul edilir! (bkz. src/key_store.cpp)
#pragma once
#include <stdint.h>

namespace sslink {

class ReplayGuard {
 public:
  explicit ReplayGuard(uint32_t last_accepted = 0) : last_(last_accepted) {}
  // Sayaç 1'den başlar; 0 hiçbir zaman geçerli değildir.
  bool checkAndUpdate(uint32_t counter) {
    if (counter <= last_) {
      ++rejected_;
      return false;
    }
    last_ = counter;
    return true;
  }
  uint32_t last() const { return last_; }
  uint32_t rejected() const { return rejected_; }

 private:
  uint32_t last_;
  uint32_t rejected_ = 0;
};

}  // namespace sslink
