# firmware/ – ESP32 güvenlik modülü (İP2, İP3)

PlatformIO + Arduino-ESP32 + FreeRTOS. Wokwi'de çalışır.

```
firmware/
├── platformio.ini        # esp32dev, esp32dev_nosec (H1 karşılaştırma), native (birim test)
├── wokwi.toml            # rfc2217ServerPort = 4000
├── diagram.json          # ESP32 + MPU6050 + BMP180 + SSD1306 + 3 LED + buzzer
├── include/config.h      # pinler, eşikler, görev öncelikleri, DEV_KEY
├── src/
│   ├── main.cpp          # kuyruklar, görevler, watchdog
│   ├── app.h             # paylaşılan tipler ve kuyruklar
│   ├── link_task.cpp     # UART0 çerçeve RX/TX
│   ├── sensor_task.cpp   # MPU6050 / BMP180 / Python beslemesi
│   ├── bridge_task.cpp   # MAVLink köprü + yerinde GPS kontrolü
│   ├── crypto_task.cpp   # Ascon ile mühürleme + H1 süre ölçümü
│   ├── command_task.cpp  # komut doğrulama, replay, kötüye kullanım kilidi
│   ├── monitor_task.cpp  # durum makinesi, OLED, LED, buzzer, watchdog
│   └── key_store.*       # NVS: anahtar, sayaç rezervasyonu, son kabul edilen komut
├── lib/
│   ├── ascon/            # resmi asconaead128/ref (CC0) + NIST KAT dosyası
│   └── sslink/           # Arduino'dan bağımsız güvenlik çekirdeği (birim test edilir)
└── test/test_native/     # pio test -e native
```

## Komutlar
```bash
pio test -e native         # 9 birim testi (Ascon KAT, Python ile ortak vektör, replay, kilit, ...)
pio run                    # ESP32 derlemesi -> Wokwi
pio run -e esp32dev_nosec  # güvenlik kapalı derleme (Flash/RAM farkı için)
```

## Önemli notlar
- UART0 çerçeveli hat olduğu için `Serial.print` kullanma; `slog("...")` kullan
  (LOG çerçevesi olarak gider, köprü ekrana basar).
- `config.h` ile `config/skysentinel.toml` aynı tutulmalı (oturum değeri, eşikler).
- İlk hedef (en riskli adım): `PING` yankısı → `python -m bridge.rfc2217_smoke_test`.
