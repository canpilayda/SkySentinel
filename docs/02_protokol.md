# Protokol Belirtimi

Kod karşılıkları: `firmware/lib/sslink/` (C++) ve `common/` (Python). İki taraf
aynı test vektörünü üretir (`tests/test_secure_packet.py`,
`firmware/test/test_native/test_main.cpp`).

## 1. Seri hat çerçevesi (ESP32 ↔ Python, Wokwi RFC2217)

Wokwi'de tek bir UART (UART0) dışarıya açık olduğu için sensör beslemesi, FC
MAVLink'i, telsiz paketleri ve günlükler aynı hattan **çerçevelenerek** geçer.

```
| A5 5A | tip (1) | uzunluk (2, LE) | veri (0..512) | CRC16 (2, LE) |
```
CRC-16/CCITT-FALSE (poly 0x1021, ilk değer 0xFFFF), tip+uzunluk+veri üzerinden.
ESP-IDF açılış mesajları gibi çerçeve dışı baytlar ayrıştırıcı tarafından atlanır.

| Tip | Ad | Yön | Veri |
| --- | --- | --- | --- |
| 0x01 | SENSOR_FEED | PC→ESP | `<I f f f f f f f`: t_ms, baro_alt_m, basınç_pa, ax, ay, az, vz_mps, sıcaklık |
| 0x02 | FC_MAVLINK | PC→ESP | ham MAVLink v2 çerçevesi (SITL'den) |
| 0x03 | RADIO_TX | ESP→PC | güvenli paket (aşağı hat) |
| 0x04 | RADIO_RX | PC→ESP | güvenli paket (yukarı hat) |
| 0x05 | FC_CMD | ESP→PC | doğrulanmış MAVLink komutu (SITL'e) |
| 0x06 | STATUS | ESP→PC | `<BBHHHH`: durum, gps_şüpheli, geçersiz, replay, kilit, kabul |
| 0x07 | LOG | ESP→PC | ASCII metin (güvenlik günlüğü) |
| 0x08 | TIMING | ESP→PC | `<IIIIH`: n, ort_µs, min_µs, maks_µs, son_paket_boyu |
| 0x7E | PING | iki yön | yankı |

## 2. Güvenli paket (telsiz)

```
| sayaç (4, BE) | tip (1) | şifreli veri (N) | etiket (16) |
 \______ AD ______/
```
- Algoritma: Ascon-AEAD128 (NIST SP 800-232), 128 bit anahtar, 128 bit etiket
- Ek yük: 21 bayt/paket (4 sayaç + 1 tip + 16 etiket)
- Paket tipleri: 0x10 TELEMETRY, 0x11 ALERT, 0x20 COMMAND, 0x30 HEARTBEAT
- Komutlar **kimlik doğrulamalı (etiketli)** komuttur; dijital imza değildir.

### Nonce (16 bayt)
```
| oturum değeri (8) | yön (1) | 00 00 00 | sayaç (4, BE) |
```
- Yön: 0x00 aşağı hat (drone→yer), 0x01 yukarı hat (yer→drone). İki yön aynı
  sayacı kullansa da nonce çakışmaz; ayrıca bir yöndeki paketin diğer yöne
  yansıtılması reddedilir.
- Oturum değeri anahtarla birlikte yüklenir; anahtar değişince yenilenir.

## 3. Sayaç ve replay koruması
- Gönderen her pakette sayacı 1 artırır (1'den başlar, 0 geçersiz).
- Alıcı: **sayaç ≤ son kabul edilen → reddet.** Kayan pencere kullanılmaz;
  sırası bozulan eski telemetri paketi de atılır (kabul edilen kayıp).
- 32 bit taşmada gönderim durur; yeni anahtar/oturum gerekir.

### Yeniden başlatmada nonce tekrarı olmaması
- Aşağı hat sayacı NVS'de 1024'lük **bloklar halinde rezerve edilir**
  (`counter_reservation.h`): açılışta sayaç kayıtlı sınırdan başlar, yeni sınır
  yazılır. Beklenmedik resette en fazla 1024 değer boşa gider, tekrar olmaz.
- Yukarı hat "son kabul edilen sayaç" her kabul edilen komutta NVS'ye yazılır
  (komutlar seyrek). Böylece reset sonrası eski komutlar tekrar kabul edilmez.
- Yer istasyonu gönderim sayacı `data/uplink_counter.json` dosyasında tutulur.

## 4. Kötüye kullanım kilidi
5 sn'lik kayan pencerede ≥ 10 geçersiz (etiket hatası veya replay) paket →
30 sn boyunca **komut kabulü** durur ve ALERT gönderilir. Telemetri akışı ve
FC'nin kendi fail-safe davranışı etkilenmez (H6). Not: kilit saldırganın komutları
geçici olarak engellemesine (DoS) izin verir; bu bilinçli bir ödünleşimdir ve
raporda tartışılmalıdır.

## 5. Yerinde GPS kontrolü
GPS göreli irtifası ve dikey hızı, barometrik irtifa ve dikey hızla karşılaştırılır.
İlk 50 örnek sabit ofseti öğrenir. 5 ardışık aykırı örnek → GPS ŞÜPHELİ; 20 ardışık
temiz örnek → GPS OK (histerezis).

## 6. Anahtar yönetimi
- Anahtar uçuş öncesi kablolu yüklenir, NVS'de saklanır; telsizden gönderilmez.
- Gerçek kartta NVS + flash şifrelemesi (Flash Encryption) önerilir (raporda an).
- Geliştirmede `DEV_KEY` kullanılırsa modül açılışta uyarı loglar.

## 7. Watchdog ve reset davranışı
- Görev watchdog'u 5 sn; izleme görevi besler. Takılma → reset.
- Reset sonrası: sayaçlar NVS'den devam eder, durum NORMAL'den başlar, kilit sıfırlanır.
- Modül çalışmasa bile FC telsiz kaybı fail-safe'iyle (hover/iniş) güvenli kalır.
