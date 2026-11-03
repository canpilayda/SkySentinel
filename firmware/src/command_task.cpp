// Komut doğrulama görevi: yukarı hattan gelen paketi doğrular; yalnızca geçerli,
// yeni sayaçlı ve kilit yokken gelen komutu uçuş kontrolcüsüne (FC_CMD) iletir.
// Doğrulanamayan her şey güvenlik günlüğüne (LOG) yazılır.
#include <esp_timer.h>

#include "app.h"
#include "key_store.h"

void command_task(void*) {
  sslink::ReplayGuard guard(key_store::load_uplink_last());
  sslink::AbuseLock lock(INVALID_WINDOW_MS, INVALID_MAX_IN_WINDOW, LOCKOUT_MS);
  RawMsg in;
  static uint8_t pt[sizeof(in.data)];

  for (;;) {
    if (xQueueReceive(qRadioRx, &in, portMAX_DELAY) != pdTRUE) continue;
    uint32_t now = millis();

    if (lock.locked(now)) {
      slog("GUVENLIK: kilit aktif, paket yok sayildi");
      continue;
    }

    uint32_t ctr = 0;
    uint8_t ptype = 0;
    size_t pt_len = 0;
    int64_t t0 = esp_timer_get_time();
    bool ok = sslink::sp_open(gKey, SESSION_ID, sslink::DIR_UPLINK, in.data, in.len, &ctr,
                              &ptype, pt, sizeof(pt), &pt_len);
    uint32_t dt = static_cast<uint32_t>(esp_timer_get_time() - t0);  // H1: doğrulama süresi

    if (!ok) {
      slog("GUVENLIK: gecersiz etiket (len=%u, %lu us)", in.len, (unsigned long)dt);
      post_event(EV_INVALID_TAG);
      if (lock.onInvalid(now)) {
        slog("GUVENLIK: kotuye kullanim kilidi %lu ms", (unsigned long)LOCKOUT_MS);
        post_event(EV_LOCKOUT);
      }
      continue;
    }
    if (!guard.checkAndUpdate(ctr)) {
      slog("GUVENLIK: replay reddedildi (sayac=%lu, son=%lu)", (unsigned long)ctr,
           (unsigned long)guard.last());
      post_event(EV_REPLAY, static_cast<int32_t>(ctr));
      if (lock.onInvalid(now)) post_event(EV_LOCKOUT);
      continue;
    }
    key_store::save_uplink_last(ctr);  // komutlar seyrek: her kabulde yazmak uygun

    if (ptype == sslink::PT_COMMAND) {
      // TODO(İP3): MAVLink msgid kontrolü (yalnızca COMMAND_LONG / SET_MODE vb.)
      link_send(sslink::FT_FC_CMD, pt, static_cast<uint16_t>(pt_len));
      post_event(EV_CMD_ACCEPTED, static_cast<int32_t>(ctr));
      slog("Komut kabul edildi (sayac=%lu, %lu us)", (unsigned long)ctr, (unsigned long)dt);
    }
  }
}
