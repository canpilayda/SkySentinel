"""ESP32 <-> Python seri hat çerçevesi (Wokwi RFC2217 üzerinden).

Tüm trafik (sensör beslemesi, uçuş kontrolcüsü MAVLink'i, telsiz paketleri,
durum, günlük) TEK seri hattan geçtiği için her şey çerçevelenir.

    | 0xA5 0x5A | tip (1B) | uzunluk (2B, LE) | veri (0..MAX_PAYLOAD) | CRC16 (2B, LE) |

CRC16-CCITT (poly 0x1021, başlangıç 0xFFFF), tip+uzunluk+veri üzerinden.
Ayrıntı: docs/02_protokol.md · Firmware karşılığı: firmware/lib/sslink/frame.*
"""
from __future__ import annotations

import struct
from enum import IntEnum

SOF = b"\xA5\x5A"
MAX_PAYLOAD = 512


class FrameType(IntEnum):
    SENSOR_FEED = 0x01  # PC -> ESP32: SITL'den türetilmiş IMU/baro değerleri
    FC_MAVLINK = 0x02   # PC -> ESP32: uçuş kontrolcüsünden gelen ham MAVLink baytları
    RADIO_TX = 0x03     # ESP32 -> PC: telsize gidecek güvenli paket
    RADIO_RX = 0x04     # PC -> ESP32: telsizden gelen güvenli paket (komut)
    FC_CMD = 0x05       # ESP32 -> PC: doğrulanmış MAVLink komutu (SITL'e iletilecek)
    STATUS = 0x06       # ESP32 -> PC: NORMAL/SUSPECT/ATTACK + sayaçlar
    LOG = 0x07          # ESP32 -> PC: metin günlük / güvenlik günlüğü
    TIMING = 0x08       # ESP32 -> PC: şifreleme/doğrulama süresi ölçümleri (µs)
    PING = 0x7E         # iki yönlü: bağlantı testi (yankı)


def crc16_ccitt(data: bytes, crc: int = 0xFFFF) -> int:
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) if crc & 0x8000 else (crc << 1)
            crc &= 0xFFFF
    return crc


def encode(ftype: int, payload: bytes) -> bytes:
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("veri çok uzun")
    body = struct.pack("<BH", ftype, len(payload)) + payload
    return SOF + body + struct.pack("<H", crc16_ccitt(body))


class FrameParser:
    """Bayt akışından çerçeveleri ayıklayan durum makinesi.

    Bozuk CRC'li çerçeveler atılır ve `crc_errors` sayacı artar.
    """

    def __init__(self) -> None:
        self.buf = bytearray()
        self.crc_errors = 0

    def feed(self, data: bytes) -> list[tuple[int, bytes]]:
        self.buf += data
        out: list[tuple[int, bytes]] = []
        while True:
            i = self.buf.find(SOF)
            if i < 0:
                # SOF'un ilk baytı sonda kalmış olabilir
                del self.buf[: max(0, len(self.buf) - 1)]
                return out
            del self.buf[:i]
            if len(self.buf) < 5:
                return out
            ftype, length = struct.unpack_from("<BH", self.buf, 2)
            if length > MAX_PAYLOAD:
                del self.buf[:2]
                continue
            total = 2 + 3 + length + 2
            if len(self.buf) < total:
                return out
            body = bytes(self.buf[2 : 5 + length])
            (crc,) = struct.unpack_from("<H", self.buf, 5 + length)
            if crc == crc16_ccitt(body):
                out.append((ftype, body[3:]))
                del self.buf[:total]
            else:
                self.crc_errors += 1
                del self.buf[:2]
