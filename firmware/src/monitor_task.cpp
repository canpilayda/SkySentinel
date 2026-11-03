// İzleme görevi: olaylardan NORMAL / ŞÜPHELİ / SALDIRI durumunu üretir;
// OLED, LED ve buzzer'ı sürer, STATUS çerçevesi ve gerekirse ALERT paketi gönderir.
// Görev watchdog'unu besler.
#include <Adafruit_GFX.h>
#include <Adafruit_SSD1306.h>
#include <esp_task_wdt.h>

#include "app.h"

struct StatusReport {  // <BBHHHH: durum, gps, geçersiz, replay, kilit, kabul
  uint8_t state, gps_suspect;
  uint16_t invalid, replay, lockouts, accepted;
} __attribute__((packed));

static const char* STATE_TXT[] = {"NORMAL", "SUPHELI", "SALDIRI"};

static void send_alert(const char* text) {
  PlainPkt a{};
  a.type = sslink::PT_ALERT;
  a.len = strnlen(text, sizeof(a.data));
  memcpy(a.data, text, a.len);
  xQueueSend(qPlain, &a, 0);
}

void monitor_task(void*) {
  esp_task_wdt_add(nullptr);
  pinMode(PIN_LED_NORMAL, OUTPUT);
  pinMode(PIN_LED_SUSPECT, OUTPUT);
  pinMode(PIN_LED_ATTACK, OUTPUT);
  pinMode(PIN_BUZZER, OUTPUT);

  Adafruit_SSD1306 oled(128, 64, &Wire, -1);
  bool oled_ok = oled.begin(SSD1306_SWITCHCAPVCC, OLED_ADDR);
  if (!oled_ok) slog("OLED bulunamadi");

  StatusReport st{};
  bool gps_suspect = false;
  uint32_t last_attack_ms = 0, last_status_ms = 0;
  Event e;

  for (;;) {
    esp_task_wdt_reset();
    while (xQueueReceive(qEvents, &e, pdMS_TO_TICKS(100)) == pdTRUE) {
      switch (e.kind) {
        case EV_INVALID_TAG: ++st.invalid; break;
        case EV_REPLAY: ++st.replay; last_attack_ms = e.t_ms; break;
        case EV_LOCKOUT: ++st.lockouts; last_attack_ms = e.t_ms; send_alert("LOCKOUT"); break;
        case EV_CMD_ACCEPTED: ++st.accepted; break;
        case EV_GPS_SUSPECT: gps_suspect = true; send_alert("GPS_SUSPECT"); break;
        case EV_GPS_OK: gps_suspect = false; break;
      }
    }

    // Durum kuralı (İP1'de gerekçelendir):
    //   SALDIRI: son 10 sn içinde kilit veya replay
    //   ŞÜPHELİ: GPS şüpheli veya geçersiz paket var
    uint32_t now = millis();
    SystemState s = ST_NORMAL;
    if (last_attack_ms && now - last_attack_ms < 10000) s = ST_ATTACK;
    else if (gps_suspect || st.invalid > 0) s = ST_SUSPECT;  // TODO: pencereli say
    gState = s;
    st.state = s;
    st.gps_suspect = gps_suspect;
    // H6: Modül uçuş kontrolcüsünün fail-safe'ine (hover/iniş) hiçbir komut göndermez.
    // GPS şüpheliyken GPS'e dayalı RTL'yi engellemek yer istasyonu/operatör tarafındadır.

    digitalWrite(PIN_LED_NORMAL, s == ST_NORMAL);
    digitalWrite(PIN_LED_SUSPECT, s == ST_SUSPECT);
    digitalWrite(PIN_LED_ATTACK, s == ST_ATTACK);
    if (s == ST_ATTACK) tone(PIN_BUZZER, 2000, 50);

    if (now - last_status_ms >= 1000) {
      last_status_ms = now;
      link_send(sslink::FT_STATUS, reinterpret_cast<uint8_t*>(&st), sizeof(st));
      if (oled_ok) {
        oled.clearDisplay();
        oled.setTextColor(SSD1306_WHITE);
        oled.setTextSize(2);
        oled.setCursor(0, 0);
        oled.println(STATE_TXT[s]);
        oled.setTextSize(1);
        oled.printf("GPS: %s\n", gps_suspect ? "SUPHELI" : "OK");
        oled.printf("Gecersiz: %u\n", st.invalid);
        oled.printf("Replay: %u  Kilit: %u\n", st.replay, st.lockouts);
        oled.printf("Komut: %u\n", st.accepted);
        oled.display();
      }
    }
  }
}
