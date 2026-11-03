# Gereksinim ve Tehdit Modeli Dokümanı (KT1)

> Durum: TASLAK · Hafta 1–2 · İP1

## 1. Sistem tanımı
Drone'un uçuş kontrolcüsü (FC) ile telsizi arasına UART üzerinden takılan ESP32
güvenlik modülü. Simülasyonda FC = ArduPilot SITL, telsiz = Python kanal simülatörü.

## 2. Varlıklar
- Telemetri (konum, irtifa, hız, durum) – gizlilik ve bütünlük
- Komutlar (LOITER, LAND, mod değişimi) – bütünlük ve kimlik doğrulama
- Anahtar (16 B) ve sayaçlar – gizlilik / tekrar etmeme
- GPS verisi – doğruluk (sahteciliğe karşı)

## 3. Tehdit modeli
**Saldırgan yapabilir:** telsizi dinler; paket kaydeder ve tekrar gönderir;
paket değiştirir veya düşürür; kendi paketini üretir; kanalı çöp paketle doldurur;
sahte GPS sinyali yayar (simülasyonda SITL parametreleriyle).

**Saldırgan yapamaz:** modüle veya FC'ye fiziksel erişim; anahtarı bilmek;
uçuş kontrolcüsünün yazılımını değiştirmek.

**Kapsam dışı:** yan kanal saldırıları, tedarik zinciri, yer istasyonu bilgisayarının ele geçirilmesi.

## 4. Saldırı senaryoları
| # | Saldırı | Uygulanış | Beklenen tepki | Hedef |
| --- | --- | --- | --- | --- |
| S1 | Dinleme | Paketleri kaydet | İçerik okunamaz | H2 |
| S2 | Replay | Geçerli komutu tekrar gönder | Sayaç reddeder | H2 |
| S3 | Sahte komut | Rastgele etiket / yanlış anahtar | Etiket reddeder, kilit | H2 |
| S4 | Veri bozma | Bit çevirme | Etiket reddeder | H2 |
| S5a | GPS ani kaydırma | SITL glitch, tek adım | Fizik + ML | H3, H4 |
| S5b | GPS yavaş kaydırma | SITL glitch, zamanla artan | Fizik + ML | H3, H4 |
| S6 | Karıştırma / DoS | Düşürme + doldurma | Kayıp/geçersiz paket istatistiği | H4 |

## 5. Alarm eşikleri (sayısal – gerekçesiyle doldur)
| Eşik | Değer | Gerekçe |
| --- | --- | --- |
| Kötüye kullanım kilidi | 5 sn'de ≥ 10 geçersiz paket → 30 sn kilit | TODO |
| GPS–baro irtifa farkı | > 8 m → ŞÜPHELİ (5 ardışık örnek) | TODO (baro gürültüsü, GPS dikey hatası) |
| GPS–baro dikey hız farkı | > 2 m/s | TODO |
| Paket kaybı | > %30 (5 sn pencere) → karıştırma şüphesi | TODO |
| Ajan tetikleme | ŞÜPHELİ ve üstü | TODO |

## 6. Fonksiyonel gereksinimler
- FG1: Her telemetri paketi şifrelenir ve 128 bit etiket taşır.
- FG2: Etiketi tutmayan veya sayacı eski olan komut FC'ye iletilmez ve günlüğe yazılır.
- FG3: Sayaç yeniden başlatmada geri gitmez (NVS).
- FG4: Modül GPS'i barometre/IMU ile yerinde karşılaştırır.
- FG5: Durum (NORMAL/ŞÜPHELİ/SALDIRI) OLED ve LED'lerde gösterilir.
- FG6: Ajan yalnızca operatör onayıyla komut gönderebilir; disarm yetkisi yoktur.

## 7. Fonksiyonel olmayan gereksinimler
- FOG1: Paket başına şifreleme+doğrulama < 10 ms (H1)
- FOG2: Ek yük 21 B/paket; LoRa yayın süresine etkisi raporlanır
- FOG3: Modül arızasında FC'nin kendi fail-safe'i çalışır (H6)

## 8. Paket formatı ve nonce
Bkz. `02_protokol.md`.

## 9. Patent taraması notu
TODO: Google Patents ve TÜRKPATENT'te "telemetri şifreleme", "GPS spoofing tespiti",
"İHA MAVLink güvenlik" aramaları, bulunan 3–5 kayıt ve farkımız.
