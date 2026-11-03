# Ölçüm Planı ve Sonuçlar (H1–H6)

## H1 – Şifreleme performansı
- Yöntem: `esp_timer_get_time()` ile `sp_seal` / `sp_open` süresi (µs). Firmware her
  50 pakette TIMING çerçevesi gönderir (ortalama, min, maks).
- Paket boyları: 32, 64, 128, 200 B düz metin. En az 1000 paket.
- Bellek: `pio run -e esp32dev` ve `pio run -e esp32dev_nosec` çıktısındaki Flash/RAM farkı.
- Bant genişliği: +21 B/paketin LoRa yayın süresine etkisi (SF7/125 kHz ve SF9 için hesap).
- NOT: Wokwi zamanlaması gerçek kartla aynı değildir; "zaman kalırsa" gerçek ESP32 ile doğrula.

| Paket (B) | Ort. µs | Maks µs | Doğrulama ort. µs | Ölçüm ortamı |
| --- | --- | --- | --- | --- |
| 32 | | | | Wokwi |
| 200 | | | | Wokwi |

| Derleme | Flash (B) | RAM (B) |
| --- | --- | --- |
| güvenlik açık | | |
| güvenlik kapalı | | |

## H2 – Kriptografik koruma
Her senaryo (replay, forge, tamper) ≥ 30 kez; engellenen / toplam.

| Senaryo | Deneme | Saldırı paketi | Engellenen | Oran |
| --- | --- | --- | --- | --- |
| Replay | 30 | | | |
| Sahte komut | 30 | | | |
| Veri bozma | 30 | | | |

## H3 – GPS sahteciliği tespiti
Uçuş bazında ayrılmış test seti; ani ve yavaş kaydırma ayrı.

| Yöntem | Senaryo | Kesinlik | Duyarlılık | F1 |
| --- | --- | --- | --- | --- |
| Kural (fizik) | ani | | | |
| Kural (fizik) | yavaş | | | |
| Random Forest | ani | | | |
| Random Forest | yavaş | | | |

## H4 – Tespit gecikmesi
Saldırı başlangıcı (`data/raw/gps_spoof_labels.jsonl`, saldırgan olay zamanı) ile
ilk alarm arasındaki süre. Ortalama, medyan, maks.

## H5 – Ajan teşhis doğruluğu
20 etiketli senaryo (`agent/scenarios/`). Doğru saldırı türü / 20. Çelişkili
senaryolar ayrıca raporlanır.

## H6 – Fail-safe
| Durum | Beklenen | Sonuç |
| --- | --- | --- |
| Modül kapalı | FC telsiz kaybı fail-safe'i (hover/iniş) çalışır | |
| Şifreleme hatası | Komut iletilmez; FC kendi davranışını sürdürür | |
| Telsiz kaybı | FC fail-safe | |
| GPS şüpheli | GPS'e dayalı RTL tetiklenmez | |
| Ajan kapalı | Kural/ML alarmları çalışır | |
