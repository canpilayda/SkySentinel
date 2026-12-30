# SkySentinel

Şifreli roket telemetrisi, saldırı simülatörü, yer istasyonu ve Claude güvenlik ajanı. Kapsam şimdilik yalnızca roket.
Ölçüm sonuçları ve sınırlar: [SONUCLAR.md](SONUCLAR.md)

## 1. Kurulum (bir kez)

Python 3.12+ gerekir (makine öğrenmesi modeli için scikit-learn 1.10.0 kurulur). Bu klasörde bir terminal aç:

```
python -m venv .venv
.venv\Scripts\activate            (Mac/Linux: source .venv/bin/activate)
pip install -r requirements.txt
python -m pytest -q
```

Son satırda `23 passed` görmelisin. Windows'ta C++ derleyicisi ayrıca gerekmez, `ziglang` paketi yeter.

## 2. İlk uçuş (Wokwi gerekmez)

```
python -m skysentinel.station --senaryo gps_ani
```

Tarayıcıda http://127.0.0.1:8765 adresini aç. Roket 8. saniyede kalkar, kalkıştan 12 saniye sonra sahte GPS başlar ve alarm çıkar.
Terminal ayrıca **operatör PIN'ini** yazar. Diğer senaryolar: `temiz`, `gps_yavas`, `gps_yatay`, `dinleme`, `replay`, `geciktirme`,
`sahte_komut`, `veri_bozma`, `karistirma`, `cop_sel`, `yeniden_baslama`.

Burada çalışan uçuş kodu, ESP32'ye yüklenen kodun aynısıdır (`firmware/lib/skycore`), PC için derlenir.

## 3. Wokwi'deki ESP32 ile

1. VS Code'a **PlatformIO IDE** ve **Wokwi Simulator** eklentilerini kur, Wokwi lisansını etkinleştir (F1 → *Wokwi: Request a New License*).
2. VS Code'da `firmware` klasörünü aç. PlatformIO ile derle (✓ düğmesi ya da `pio run`).
3. `diagram.json` dosyasını aç, simülasyonu başlat. OLED'de "Veri bekleniyor" yazar. Simülatör sekmesi **görünür kalmalı**, yoksa durur.
4. Ana klasördeki terminalde: `python -m skysentinel.station --senaryo gps_ani --arac wokwi`

Wokwi yavaş çalışırsa (simülatörde %100'ün altı) veri birikir; başka programları kapat. `yeniden_baslama` senaryosunda karta yeniden başlatma komutu gider.

## 4. Claude ajanı

Yer istasyonu çalışırken **bu klasörde** `claude` aç. `.mcp.json` araçları kendisi tanıtır; ilk açılışta izin ver, sonra `/olay` yaz.
Sanal ortam etkin olmalı (`python` komutu oradan gelir). Ajan bir eylem önerir, sen ekranda PIN'le onaylarsın, komut ancak o zaman gider.

Ajanın doğruluğunu ölçmek (H5) kullanım limitinden yer: `python -m skysentinel.agent_eval --n 1` ile başla.

## 5. Yapı

| Yer | İçerik |
|---|---|
| `firmware/lib/skycore/src/flight.cpp` | Uçuş evreleri, paraşüt kararı, GPS denetimi |
| `firmware/lib/skycore/src/security.cpp` | Ascon, nonce ve sayaç, komut denetimi |
| `firmware/lib/skycore/src/config.h` | Bütün eşikler |
| `firmware/src/main.cpp` | ESP32 görevleri: 1. çekirdek uçuş, 0. çekirdek şifreleme ve telsiz |
| `skysentinel/flightsim.py` | Roket fiziği, gürültülü sensörler, OpenRocket CSV oynatıcı |
| `skysentinel/attacks.py`, `channel.py` | Saldırgan ve telsiz kanalı |
| `skysentinel/ground.py`, `ml.py` | Yer istasyonu, kurallar, modeller |
| `skysentinel/station.py`, `ekran.html` | Canlı sunucu ve ekran |
| `skysentinel/mcp_server.py` | Ajanın yedi aracı |
| `skysentinel/experiments.py` | H2, H3, H4, H6 deneyleri: `python -m skysentinel.experiments` |

Kendi OpenRocket uçuşun için simülasyonu SI birimleriyle CSV'ye aktar ve senaryo dosyasına `"flight": "profiles/ucus.csv"` ekle.

## 6. Paket biçimi

`| tür 1 | açılış no 2 | sayaç 4 | şifreli veri | etiket 16 |`: telemetri 83 bayt, komut 32 bayt. İlk 7 bayt açık gider ama doğrulanır.
Nonce = `"SKY1" + yön + açılış no + sayaç`. Açılış numarası her güç verilişinde artar ve şifrelemeden **önce** kalıcı belleğe yazılır.
Yazılamazsa telemetri hiç gönderilmez, çünkü nonce tekrarı gizliliği bozar. Yukarı ve aşağı yönün anahtarları ayrıdır.

Komut ayrıca hedef açılış numarasını ve 1,5 saniyelik son kullanma anını taşır. Böylece yakalanıp bekletilen komut da reddedilir.

## 7. Öneriden bilerek ayrılan yerler

| Öneri | Burada | Neden |
|---|---|---|
| Çöp paket gelince komut kabulü kilitlenir | Yalnızca alarm verilir | Kilidi saldırgan kullanabiliyor: ölçümde operatör komutlarının yalnızca %7'si ulaştı |
| GPS saldırısı telsiz kanalında | GPS alıcısının girişinde | Kanaldaki paket şifreli, içindeki GPS değiştirilemez |
| Yalnızca sayaç | Sayaç + açılış no + son kullanma anı | Sayaç, geciktirilen komutu yakalamaz |
| Streamlit arayüzü | Tek HTML sayfası | Ek paket istemez, onay düğmesi aynı yerde |
| RF ya da XGBoost | Random Forest | İkisinden biri isteniyordu |
| "İmzalı" komut | Doğrulama etiketli komut | Ascon simetriktir, dijital imza değildir |

## 8. Gerçek rokette kullanmadan önce

Bu yazılım gerçek bir uçuşta **denenmedi**. `config.h` içindeki `backup_timer_s` (20 s) kendi roketinin tepe süresine göre ayarlanmalı.
Ateşleme hattına fiziksel emniyet anahtarı konmalı. IMU'nun Z ekseni burna, X ekseni doğuya bakmalı. Sürücü BMP180 içindir;
BMP280 için ayrı sürücü yazılması gerekir. Önce ateşleme çıkışına LED bağlayıp yer testi yap.

## Lisans ve kaynak

`firmware/lib/ascon` ve test vektörleri: [ascon/ascon-c](https://github.com/ascon/ascon-c), CC0.
