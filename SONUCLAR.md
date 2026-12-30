# Ölçüm sonuçları

29 Aralık 2026. Hepsi **simülasyondur**; gerçek kart ve uçuş yoktur. Ham veriler `sonuclar/` klasöründe.
Uçuşlar rastgele roket, rüzgâr ve sensör hatalarıyla üretildi (tepe 115–1000 m). Test uçuşları eğitimde kullanılmadı.

| Hedef | Sonuç | Durum |
|---|---|---|
| H1 şifreleme <10 ms | Emülatörde Ascon 0,05–0,07 ms | Gerçek kartta ölçülmedi |
| H2 replay, sahte komut, bozma %100 engellensin | 100.000 bozuk pakette 0 kabul | Sağlandı |
| H3 GPS sahteciliği F1 ≥0,90 | 0,904 (kural + ML birlikte) | Sınırda; saldırı karışımına bağlı |
| H4 tespit <5 s | Ani saldırılarda medyan 1 s | Yavaş saldırılarda sağlanmadı |
| H5 ajan ≥%90 | Ölçülmedi | Betik hazır, Claude kullanım limiti gerektirir |
| H6 paraşüt | 9 saldırısız/saldırı durumunda 900/900, tepeden en geç 0,10 s sonra | Sağlandı |

## Ne üzerinde çalıştırıldı

- **PC:** ESP32'deki uçuş kodunun aynısı, binlerce uçuş ve 23 otomatik test.
- **QEMU ESP32 emülatörü:** Derlenmiş gerçek firmware, 6 uçuş: saldırısız, sahte GPS, çöp paket seli, sahte komut + replay, uçuşta güç
  kesintisi, sonsuz döngüye giren şifreleme görevi. Altısında da paraşüt tepeden en çok 0,10 s sonra ateşlendi.
- **Denenmeyenler:** Wokwi'nin kendisi, PlatformIO derlemesi (aynı kod Arduino-ESP32 2.0.17 ile elle derlendi), gerçek kart, gerçek
  sensörler, LoRa, gerçek OpenRocket dosyası, gerçek Claude oturumu, Windows.
- **Açık sorun:** Yazılımla yeniden başlatma (`ESP.restart`) emülatörde açılıyor ama ardından veri almıyor. Güç kesintisi testi sorunsuz.
  Nedenin emülatör mü firmware mi olduğu belirlenmedi; Wokwi'de `yeniden_baslama` senaryosuyla bak.

## H1

Emülatör işlemci hızını taklit etmez, bu yüzden 0,05–0,07 ms kanıt değildir. Kart `FT_BENCH` çerçevesiyle Ascon ve AES-128-GCM'i yan
yana ölçer. Asıl maliyet telsiz süresidir: 83 baytlık paket 2,4 kbps hava hızında 277 ms, 62,5 kbps'de 10,6 ms sürer (yalnızca veri bitleri).
Saniyede 10 paket için yüksek hız gerekir. Güvenliğin payı paket başına 23 bayttır.

## H2

Yedi tür kurcalama denendi: tek bit, çok bayt, rastgele, kısaltılmış, yanlış anahtar, başlık değişikliği, replay. Ayrıca 400 uçuşta replay,
geciktirme, sahte komut ve veri bozma saldırılarından kabul edilen paket çıkmadı. Ascon, resmî 1.089 test vektörünün tümünü geçti (C ve Python).

## H3 ve H4

Test: 797 GPS saldırılı, 300 saldırısız ve 300 başka saldırılı uçuş. Bir uçuşta doğrulanmış GPS alarmı çıkarsa "bulundu" sayılır.

| Yöntem | Kesinlik | Duyarlılık | F1 | 300 temiz uçuşta (4,9 saat) yanlış alarm |
|---|---|---|---|---|
| Kurallı eşik | 1,000 | 0,793 | 0,885 | 0 |
| Isolation Forest | 0,978 | 0,444 | 0,611 | 8 |
| Random Forest | 0,995 | 0,704 | 0,824 | 3 |
| **Kural + Random Forest** | 0,995 | 0,828 | **0,904** | 3 |

Birleşik yöntemin saldırı türüne göre başarısı:

| Saldırı | Bulunan | Medyan süre | İlk 5 s'de |
|---|---|---|---|
| Ani irtifa (30–300 m) | 99/99 | 1,0 s | %100 |
| Ani yatay (30–300 m) | 95/99 | 1,0 s | %96 |
| Yavaş irtifa, 3–12 m/s | 98/100 | 3,0 s | %75 |
| Yavaş irtifa, 1–3 m/s | 97/100 | 11,5 s | %7 |
| Yavaş yatay, 6–20 m/s | 67/100 | 0,9 s | %65 |
| **Yavaş yatay, 2–6 m/s** | **3/99** | – | %2 |
| Donmuş konum (eğitimde yoktu) | 100/100 | 1,9 s | %88 |
| Gecikmeli gerçek sinyal (eğitimde yoktu) | 100/100 | 1,0 s | %100 |

- **Yavaş yatay kaydırma bulunamıyor.** Barometre yatayı ölçmez, ucuz IMU'nun yatay hızı da kısa sürede sapar. Bu bir ayar sorunu değil,
  sensör sınırıdır. Raporda açık sınır olarak yazılmalı.
- **F1 karışıma bağlıdır.** Eğitimde görülen türlerin duyarlılığıyla F1 0,868'dir. Hedefin aşılması, kolay yakalanan iki yeni türden geliyor.
- **ML'nin katkısı** en çok yavaş saldırılarda: 3–12 m/s kaydırmada ilk 5 saniyede yakalama %11'den %75'e çıkıyor.
- **Döngüsellik:** Saldırıyı da dedektörü de aynı proje üretiyor. Açık veri setleriyle (UAV Attack Dataset) sınama yapılmadı.

Karıştırma, çöp sel, replay, geciktirme, sahte komut ve veri bozma: 300/300 bulundu. Geciktirmede medyan 6 s'nin 4 saniyesi
saldırganın komutu bekletme süresidir. Pasif dinleme hiçbir yöntemle görülemez; ona karşı koruma şifrelemedir.

## H5

Referans: aynı 120 olayda anlık kural %67, anlık ML %68, geçmişi hatırlayan yer istasyonu %83 doğru. Ajan ancak bunları geçerse teşhise katkı veriyor demektir.

## H6

Ölçüt: ateşleme gerçek tepe noktasının ±1 saniyesinde. Durum başına 100 uçuş.

| Durum | Sınır içinde | En geç |
|---|---|---|
| Saldırısız, 7 saldırı türü ve hepsi birden | 900/900 | 0,10 s |
| Şifreleme/telsiz çöktü | 100/100 | 0,10 s |
| Uçuşta yeniden başlama | 100/100 | 0,10 s |
| IMU dondu | 100/100 | 0,08 s |
| **Barometre öldü** | **39/100** | 7,72 s |
| **IMU ve barometre öldü** | **17/100** | 8,38 s |

Son iki durumda paraşüt her uçuşta açıldı ama geç kalabildi, çünkü geriye IMU tahmini ve 20 saniyelik yedek zamanlayıcı kalıyor.
Güvenlik saldırıları bu duruma yol açamaz; bu bir donanım arızası riskidir. Çözüm ikinci bir barometredir.

## Kilit deneyi

Saniyede 20 çöp paketlik saldırıda operatörün 1.716 komutundan önerideki kilitli tasarımda 122'si (%7), kilitsiz tasarımda 1.682'si (%98) ulaştı.
