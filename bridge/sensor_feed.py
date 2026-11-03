"""SITL uçuş verisinden ESP32'nin 'bağımsız' sensörlerine besleme üretir.

Wokwi'deki MPU6050/BMP180 değerleri elle ayarlandığı için modülün bağımsız
sensörleri, aynı uçuştan türetilen değerlerle SENSOR_FEED çerçevesiyle beslenir.
Firmware, besleme geldiğinde Wokwi sensörleri yerine bu değerleri kullanır.

SENSOR_FEED veri düzeni (little-endian, 32 bayt):
    uint32 t_ms | float32 baro_alt_m | float32 pressure_pa |
    float32 ax | float32 ay | float32 az (m/s^2) | float32 vz_baro (m/s) | float32 temp_c
"""
from __future__ import annotations

import random
import struct

SENSOR_FEED_FMT = "<Ifffffff"
P0 = 101325.0


def alt_to_pressure(alt_m: float) -> float:
    """Uluslararası standart atmosfer (barometrik formül)."""
    return P0 * (1.0 - 2.25577e-5 * alt_m) ** 5.25588


def build_feed(t_ms: int, alt_m: float, ax: float, ay: float, az: float,
               vz: float, temp_c: float = 24.0, noise: bool = True) -> bytes:
    if noise:  # gerçekçi sensör gürültüsü (İP1'de değerleri gerekçelendir)
        alt_m += random.gauss(0, 0.3)
        ax, ay, az = (v + random.gauss(0, 0.05) for v in (ax, ay, az))
    return struct.pack(SENSOR_FEED_FMT, t_ms, alt_m, alt_to_pressure(alt_m),
                       ax, ay, az, vz, temp_c)
