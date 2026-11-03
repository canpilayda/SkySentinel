// Şifreleme görevi: telemetriyi Ascon-AEAD128 ile mühürleyip telsize (RADIO_TX) gönderir.
// H1: her paket için şifreleme süresi µs olarak ölçülür, TIMING çerçevesiyle raporlanır.
#include <esp_timer.h>

#include "app.h"
#include "key_store.h"

struct TimingReport {  // ground tarafı: <IIIIH (bkz. docs/04_olcum_plani.md)
  uint32_t n, avg_us, min_us, max_us;
  uint16_t last_len;
} __attribute__((packed));

void crypto_task(void*) {
  key_store::NvsCounterStore store;
  sslink::ReservedCounter counter(store);
  counter.begin();
  slog("TX sayaci %lu'dan basliyor", static_cast<unsigned long>(counter.value()));

  static uint8_t out[TELEMETRY_MAX_PLAIN + sslink::SP_OVERHEAD];
  PlainPkt pkt;
  uint64_t sum = 0;
  uint32_t n = 0, mn = UINT32_MAX, mx = 0;

  for (;;) {
    if (xQueueReceive(qPlain, &pkt, portMAX_DELAY) != pdTRUE) continue;
    uint32_t ctr = counter.next();
    if (ctr == 0) {
      slog("Sayac tasti: oturum yenilenmeli, gonderim durdu");
      continue;
    }
#if SS_SECURITY_ENABLED
    int64_t t0 = esp_timer_get_time();
    size_t len = sslink::sp_seal(gKey, SESSION_ID, sslink::DIR_DOWNLINK, ctr, pkt.type,
                                 pkt.data, pkt.len, out, sizeof(out));
    uint32_t dt = static_cast<uint32_t>(esp_timer_get_time() - t0);
#else
    // Karşılaştırma derlemesi: şifresiz, yalnızca başlık (sayaç + tip)
    out[0] = ctr >> 24; out[1] = ctr >> 16; out[2] = ctr >> 8; out[3] = ctr;
    out[4] = pkt.type;
    memcpy(out + 5, pkt.data, pkt.len);
    size_t len = pkt.len + 5;
    uint32_t dt = 0;
#endif
    if (!len) continue;
    link_send(sslink::FT_RADIO_TX, out, static_cast<uint16_t>(len));

    sum += dt; ++n;
    if (dt < mn) mn = dt;
    if (dt > mx) mx = dt;
    if (n == 50) {
      TimingReport r{n, static_cast<uint32_t>(sum / n), mn, mx, static_cast<uint16_t>(len)};
      link_send(sslink::FT_TIMING, reinterpret_cast<uint8_t*>(&r), sizeof(r));
      sum = 0; n = 0; mn = UINT32_MAX; mx = 0;
    }
  }
}
