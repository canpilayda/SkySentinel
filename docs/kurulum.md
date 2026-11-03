# Geliştirme Ortamı Kurulumu

1. **VS Code** + eklentiler: PlatformIO IDE, Wokwi Simulator (ücretsiz lisans anahtarı ister).
2. **Python 3.11+**: `python -m venv .venv`, `pip install -r requirements.txt`, `pip install -e .`
3. **ArduPilot SITL** (Linux veya Windows'ta WSL2 Ubuntu):
   ```bash
   git clone --recurse-submodules https://github.com/ArduPilot/ardupilot.git
   cd ardupilot && Tools/environment_install/install-prereqs-ubuntu.sh -y
   . ~/.profile
   cd ArduCopter && sim_vehicle.py -w --console --map --out=udp:<Windows_IP>:14550
   ```
   WSL'de çalışıyorsan `--out` adresini Windows tarafının IP'si yap.
4. MAVProxy'de test: `mode guided`, `arm throttle`, `takeoff 10` → drone 10 m'de asılı kalmalı.
5. **Claude Code**: depo kökünde `claude`; `.mcp.json` SkySentinel araçlarını yükler.

## Sık sorunlar
- Wokwi "firmware not found": önce `pio run`.
- RFC2217 bağlanmıyor: `wokwi.toml` içinde `rfc2217ServerPort = 4000` ve simülasyon çalışıyor olmalı.
- Python'da `ascon` paketi kurulu ise kaldır (`pip uninstall ascon`): eski sürümdür,
  projede SP 800-232 uyumlu `common/third_party/pyascon` kullanılır.
