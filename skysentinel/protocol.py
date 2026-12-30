"""Paket biçimleri. C++ karşılığı: firmware/lib/skycore/src/protocol.h (ikisi birlikte değişir)."""
import struct
from collections import namedtuple

from . import ascon

FT_SENSOR, FT_GPS, FT_TELEMETRY, FT_COMMAND = 0x01, 0x02, 0x10, 0x20
FT_LOG, FT_EVENT, FT_KEY, FT_BENCH, FT_RESTART, FT_NEW_FLIGHT = 0x30, 0x31, 0x40, 0x41, 0x42, 0x43
FRAME_MAX = 200

PHASES = ["RAMPADA", "MOTORLU", "SÜZÜLME", "İNİŞ", "YERDE"]
PAD, BOOST, COAST, DESCENT, LANDED = range(5)

FLAGS = ["GPS_FIX", "GPS_SUSPECT", "SUS_ALT", "SUS_VZ", "SUS_HVEL", "SAFE_MODE", "GPS_EXCLUDED", "NAV_GPS",
         "LINK_ALARM", "IMU_FAIL", "BARO_FAIL", "PYRO_FIRED", "PYRO_ACTIVE", "BACKUP_TIMER", "RESUMED", "BEACON"]
FL = {n: 1 << i for i, n in enumerate(FLAGS)}

COMMANDS = {"PING": 1, "SAFE_ON": 2, "SAFE_OFF": 3, "GPS_EXCLUDE": 4, "GPS_INCLUDE": 5, "BEACON_ON": 6, "BEACON_OFF": 7}
RESULTS = ["YOK", "KABUL", "BIÇIM HATASI", "ETIKET HATASI", "TEKRAR", "SÜRESI GEÇMIŞ", "BAŞKA AÇILIŞ",
           "BILINMEYEN", "GÜVENLI MOD", "KILITLI", "ANAHTAR YOK"]
EVENTS = {1: "BOOT", 2: "PHASE", 3: "PYRO_ON", 4: "PYRO_OFF", 5: "GPS_SUSPECT", 6: "GPS_OK", 7: "KEY_LOADED",
          8: "CMD", 9: "LINK_ALARM", 10: "RESUMED", 11: "BENCH"}

SENSOR = struct.Struct("<I6hIh")
TELEMETRY = struct.Struct("<IBHiihHhhiiiHHBBHHHHHIBHH")
Telemetry = namedtuple("Telemetry", "t_ms phase flags baro_alt_cm kf_alt_cm kf_vz_cms acc_norm_cms2 ins_ve_cms "
                       "ins_vn_cms gps_lat_e7 gps_lon_e7 gps_alt_cm gps_speed_cms gps_course_cdeg gps_sats gps_age_ds "
                       "rx_ok rx_bad rx_replay rx_expired rx_bad_10s last_cmd_ctr last_cmd_result loop_max_us crypto_us")
COMMAND = struct.Struct("<BHIH")
EVENT = struct.Struct("<IBBi")
HEADER = struct.Struct("<BHI")
TAG = 16
TM_LEN = HEADER.size + TELEMETRY.size + TAG
CMD_LEN = HEADER.size + COMMAND.size + TAG
DOWN, UP = 1, 2


def crc16(data, crc=0xFFFF):
    for b in data:
        crc ^= b << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021 if crc & 0x8000 else crc << 1) & 0xFFFF
    return crc


try:  # binascii.crc_hqx aynı polinomu C'de hesaplar
    from binascii import crc_hqx

    def crc16(data, crc=0xFFFF):  # noqa: F811
        return crc_hqx(data, crc)
except ImportError:
    pass


def frame(ftype, data=b""):
    if len(data) > FRAME_MAX:
        raise ValueError("çerçeve çok uzun")
    body = bytes([ftype, len(data)]) + data
    return b"\xAA" + body + struct.pack("<H", crc16(body))


class FrameParser:
    """Bayt akışından çerçeveleri ayıklar; bozuk veriden sonra kendini yeniden eşitler."""

    def __init__(self):
        self.buf = bytearray()
        self.crc_errors = 0

    def feed(self, data):
        self.buf += data
        out = []
        b = self.buf
        while True:
            i = b.find(0xAA)
            if i < 0:
                b.clear()
                return out
            if i:
                del b[:i]
            if len(b) < 3:
                return out
            n = b[2]
            if n > FRAME_MAX:
                del b[:1]
                continue
            if len(b) < n + 5:
                return out
            if crc16(bytes(b[1:n + 3])) == b[n + 3] | b[n + 4] << 8:
                out.append((b[1], bytes(b[3:n + 3])))
                del b[:n + 5]
            else:
                self.crc_errors += 1
                del b[:1]


class Crypto:
    """Şifreleme arka ucu. Varsayılan saf Python; vehicle.HostVehicle C sürümünü takar (daha hızlı)."""
    encrypt = staticmethod(ascon.encrypt)
    decrypt = staticmethod(ascon.decrypt)


def nonce(direction, epoch, counter):
    return b"SKY1" + struct.pack("<BHI", direction, epoch, counter) + bytes(5)


def derive_key(master, direction):
    return Crypto.encrypt(master, b"KDF1" + bytes([direction]) + bytes(11), b"SkySentinel", b"")


def seal(key, direction, ftype, epoch, counter, plaintext):
    h = HEADER.pack(ftype, epoch, counter)
    return h + Crypto.encrypt(key, nonce(direction, epoch, counter), h, plaintext)


def open_packet(key, direction, ftype, size, pkt):
    """(açılış_no, sayaç, düz metin) ya da biçim/etiket hatasında None."""
    if len(pkt) != size or pkt[0] != ftype:
        return None
    h = pkt[:HEADER.size]
    _, epoch, counter = HEADER.unpack(h)
    pt = Crypto.decrypt(key, nonce(direction, epoch, counter), h, pkt[HEADER.size:])
    return None if pt is None else (epoch, counter, pt)
