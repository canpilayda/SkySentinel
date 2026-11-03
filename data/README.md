# data/

| Klasör | İçerik |
| --- | --- |
| `raw/` | `ground.receiver` telemetri CSV'leri, senaryo çıktıları, GPS sahtecilik etiketleri (`gps_spoof_labels.jsonl`) |
| `processed/` | `features.csv` (pencere özellikleri + `label` + `flight_id`) |
| `external/` | Açık veri setleri: IEEE DataPort UAV Attack [3], HITL UAV DoS & GPS Spoofing [4], ALFA [5] |

Bu klasörün içeriği depoya eklenmez (`.gitignore`). Raporda kullanılan her veri
dosyasının kaynağı ve tarihi burada listelenmeli.
