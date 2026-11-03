# ground/ – Yer istasyonu (İP3 çözme, İP5 tespit)

| Dosya | Görev |
| --- | --- |
| `receiver.py` | Kanal simülatöründen paketleri alır, Ascon ile çözer, replay kontrolü, günlük (CSV) |
| `command_sender.py` | Operatör/ajan onaylı komutu şifreler, yukarı hatta gönderir |
| `link_stats.py` | Paket kaybı, geçersiz paket, gecikme istatistikleri (kayan pencere) |
| `features.py` | Kayan pencere özellikleri (GPS–baro irtifa farkı, hız farkı, ...) |
| `physics_check.py` | Kural tabanlı fizik kontrolü (referans yöntem) |
| `detector.py` | Kurallar + ML'i birleştirip NORMAL/SUSPECT/ATTACK durumu üretir |
| `app.py` | Streamlit canlı arayüz + operatör onay ekranı |
| `ml/train.py`, `ml/evaluate.py` | Model eğitimi ve değerlendirme (uçuş bazında ayrım) |

Çalıştırma:
```bash
python -m ground.receiver          # terminal 1
streamlit run ground/app.py        # terminal 2
```
