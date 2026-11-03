# attacker/ – Kanal simülatörü ve saldırgan (İP4)

Gerçek telsiz yayını yapılmaz (GPS sahteciliği ve karıştırma gerçek ortamda
yasal değildir). Telsiz hattı `channel_sim.py` ile modellenir ve saldırgan
bu kanalın **ortasına** yerleşir: hem telemetriyi (aşağı hat) hem komutları
(yukarı hat) görebilir, düşürebilir, değiştirebilir, tekrar gönderebilir.

## Tehdit modeli (özet)
- **Yapabilir:** telsizi dinler, paket kaydeder/tekrar gönderir, paket değiştirir,
  kendi paketini üretir, kanalı doldurur, GPS'e sahte sinyal yayar.
- **Yapamaz:** modüle fiziksel erişim, anahtarı bilmek.

## Senaryo çalıştırma
```bash
python -m attacker.run_scenario attacker/scenarios/replay.yaml --repeat 30
```
Her senaryo tekrarlanabilir olmalı (sabit `seed`). Sonuçlar `data/raw/<senaryo>/`
altına yazılır (H2: her senaryo ≥30 kez).

| Senaryo | Dosya | Beklenen tepki |
| --- | --- | --- |
| Dinleme | `eavesdrop.yaml` | İçerik okunamaz |
| Replay | `replay.yaml` | Sayaç kontrolü reddeder |
| Sahte komut | `forge.yaml` | Etiket reddeder |
| Veri bozma | `tamper.yaml` | Etiket reddeder |
| Karıştırma/DoS | `jamming.yaml` | Kayıp + geçersiz paket istatistiği |
| GPS ani kaydırma | `gps_spoof_step.yaml` | Fizik kontrolü + ML |
| GPS yavaş kaydırma | `gps_spoof_drift.yaml` | Fizik kontrolü + ML |
