#pragma once
#include <stdint.h>

#include "counter_reservation.h"

// Anahtar ve sayaçların NVS (Preferences) üzerinde saklanması.
namespace key_store {

// NVS'de anahtar varsa onu, yoksa DEV_KEY'i yükler. NVS'den geldiyse true.
bool load_key(uint8_t key[16]);
// Kablolu yükleme (uçuş öncesi). TODO(İP3): seri hat üzerinden yalnızca
// açılıştan sonraki ilk N saniyede ve fiziksel buton basılıyken kabul et.
bool provision_key(const uint8_t key[16]);

// Yukarı hat replay koruması için son kabul edilen komut sayacı
uint32_t load_uplink_last();
void save_uplink_last(uint32_t v);

// Aşağı hat gönderim sayacı için NVS tabanlı blok rezervasyonu
class NvsCounterStore : public sslink::CounterStore {
 public:
  uint32_t loadLimit() override;
  void saveLimit(uint32_t limit) override;
};

}  // namespace key_store
