# SkySentinel

**Drone telemetrisi için ESP32 tabanlı güvenlik modülü** · Gömülü Sistemler dersi
bitirme projesi · İlayda Canpolat · 2026–2027 Güz (14 hafta)

Drone'un uçuş kontrolcüsü ile telsizi arasına takılan ESP32 modülü, telemetriyi
ve komutları **Ascon-AEAD128** (NIST SP 800-232) ile şifreleyip doğrular. Yer
istasyonu GPS sahteciliğini ve karıştırmayı sensör karşılaştırması ve makine
öğrenmesiyle yakalar. Tek bir Claude ajanı alarmı operatöre açıklar ve operatör
onayıyla müdahale önerir. Her şey simülasyondadır: Wokwi (ESP32) + ArduPilot
SITL (drone) + Python (kanal, saldırgan, yer istasyonu).

```
ArduPilot SITL ─MAVLink─► bridge/ ─UART(RFC2217)─► ESP32 güvenlik modülü (Wokwi)
                                                        │ Ascon-AEAD128 + sayaç
                                                        ▼
                     yer istasyonu ◄── kanal sim. + saldırgan (attacker/)
                     (ground/)  ──► Claude ajanı (agent/, MCP) ──► operatör onayı
```

## Klasör yapısı

| Klasör | İçerik | İş paketi |
| --- | --- | --- |
| `firmware/` | ESP32 firmware (PlatformIO + Arduino), `diagram.json`, `wokwi.toml`, birim testleri | İP2, İP3 |
| `firmware/lib/sslink/` | Taşınabilir güvenlik çekirdeği: çerçeve, güvenli paket, replay, kilit, GPS kontrolü | İP3 |
| `firmware/lib/ascon/` | Resmi ascon-c `asconaead128/ref` (CC0) | İP3 |
| `common/` | Python ortak kodu: çerçeve, güvenli paket, ayarlar, pyascon | İP2, İP3 |
| `bridge/` | SITL ↔ Wokwi ↔ kanal köprüsü, RFC2217 testi | İP2 |
| `attacker/` | Kanal simülatörü, 6 saldırı, senaryo kütüphanesi | İP4 |
| `ground/` | Alıcı, komut gönderici, özellikler, fizik kontrolü, ML, Streamlit | İP3, İP5 |
| `agent/` | Claude ajanı için MCP sunucusu (7 araç), istemler, H5 senaryoları | İP6 |
| `config/` | Ortak ayarlar (`skysentinel.toml`) – firmware karşılığı `firmware/include/config.h` | – |
| `data/` | Ham kayıtlar, işlenmiş özellikler, dış veri setleri (depoya girmez) | İP5 |
| `docs/` | Gereksinim/tehdit modeli, protokol, mimari, ölçüm planı, raporlar, şablonlar | İP1, İP7 |
| `tests/` | Python birim testleri (`pytest`) | – |

## Hızlı başlangıç

```bash
# 1) Python ortamı
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -r requirements.txt && pip install -e .
python -m common.keygen > keys/dev_key.hex
pytest                                               # Python testleri

# 2) Firmware (VS Code + PlatformIO + Wokwi eklentisi)
cd firmware
pio test -e native      # bilgisayarda birim testleri (Ascon KAT dahil)
pio run                 # ESP32 derlemesi
# VS Code: "Wokwi: Start Simulator"

# 3) İlk iş – en riskli adım: Wokwi <-> Python bağlantısı
python -m bridge.rfc2217_smoke_test
```

> Geliştirme anahtarı: Wokwi'de ilk denemelerde firmware `DEV_KEY`
> (`firmware/include/config.h`) kullanır. Python tarafında aynı anahtarı
> kullanmak için `keys/dev_key.hex` içine `000102030405060708090A0B0C0D0E0F`
> yaz. Ayrıntı: `keys/README.md`.

## Uçtan uca çalıştırma (İP2 sonrası)

| Terminal | Komut |
| --- | --- |
| 1 | `sim_vehicle.py -v ArduCopter --console --map --out=udp:127.0.0.1:14550` |
| 2 | VS Code'da Wokwi simülasyonu |
| 3 | `python -m attacker.channel_sim` (veya `python -m attacker.run_scenario attacker/scenarios/replay.yaml`) |
| 4 | `python -m bridge.sitl_bridge` |
| 5 | `python -m ground.receiver` |
| 6 | `streamlit run ground/app.py` |
| 7 | `claude` (depo kökünde; `.mcp.json` ajan araçlarını yükler) |

## Hedefler

| No | Hedef | Ölçüt |
| --- | --- | --- |
| H1 | Şifreleme performansı | Paket başına şifreleme + doğrulama < 10 ms (µs olarak raporla) |
| H2 | Kriptografik koruma | Replay, sahte komut, veri bozma %100 engellenir |
| H3 | GPS sahteciliği tespiti | F1 ≥ 0,90 (ani ve yavaş kaydırma ayrı) |
| H4 | Tespit gecikmesi | < 5 sn |
| H5 | Ajan teşhis doğruluğu | 20 senaryoda ≥ %90 |
| H6 | Fail-safe | Drone'un güvenli davranışı hiçbir senaryoda engellenmez |

Ölçüm yöntemi: `docs/04_olcum_plani.md` · Protokol: `docs/02_protokol.md`

## Durum

- [x] Depo iskeleti, protokol çekirdeği (C++ ve Python, aynı test vektörüyle doğrulandı)
- [ ] KT1 Gereksinim ve tehdit modeli · [ ] KT2 SITL→modül→yer akışı · [ ] KT3 vize demosu
- [ ] KT4 Saldırgan · [ ] KT5 ML (F1 ≥ 0,90) · [ ] KT6 Ajan · [ ] KT7 Final

## Lisanslar
Proje kodu: ders projesi. `firmware/lib/ascon` ve `common/third_party/pyascon`: CC0 1.0.
