"""Telsiz üzerindeki güvenli paket (Ascon-AEAD128).

    | sayaç (4B, BE) | tip (1B) | şifreli veri (N B) | etiket (16B) |
      \\_____ ilişkili veri (AD) ___/

Nonce (16B) = oturum değeri (8B) | yön (1B) | 0x000000 | sayaç (4B, BE)

Yön: 0x00 = aşağı hat (drone -> yer), 0x01 = yukarı hat (yer -> drone).
Böylece iki yön aynı sayaç değerini kullansa bile nonce asla tekrar etmez.
Ek yük: 4 + 1 + 16 = 21 bayt/paket (tip baytı dahil).

Firmware karşılığı: firmware/lib/sslink/secure_packet.*
"""
from __future__ import annotations

import struct
from dataclasses import dataclass
from enum import IntEnum

from common.third_party.pyascon import ascon_decrypt, ascon_encrypt

HEADER_LEN = 5
TAG_LEN = 16
OVERHEAD = HEADER_LEN + TAG_LEN


class Direction(IntEnum):
    DOWNLINK = 0x00  # drone -> yer istasyonu (telemetri)
    UPLINK = 0x01    # yer istasyonu -> drone (komut)


class PacketType(IntEnum):
    TELEMETRY = 0x10  # içerik: bir veya daha fazla MAVLink çerçevesi
    ALERT = 0x11      # içerik: modülün yerinde ürettiği alarm
    COMMAND = 0x20    # içerik: MAVLink komutu (COMMAND_LONG vb.)
    HEARTBEAT = 0x30


def make_nonce(session_id: bytes, direction: int, counter: int) -> bytes:
    assert len(session_id) == 8
    return session_id + bytes([direction, 0, 0, 0]) + struct.pack(">I", counter)


def seal(key: bytes, session_id: bytes, direction: int, counter: int,
         ptype: int, plaintext: bytes) -> bytes:
    header = struct.pack(">IB", counter, ptype)
    nonce = make_nonce(session_id, direction, counter)
    return header + ascon_encrypt(key, nonce, header, plaintext, "Ascon-AEAD128")


@dataclass
class OpenedPacket:
    counter: int
    ptype: int
    plaintext: bytes


def open_packet(key: bytes, session_id: bytes, direction: int,
                packet: bytes) -> OpenedPacket | None:
    """Etiket doğrulanırsa paketi döndürür, aksi halde None.

    Replay kontrolü burada YAPILMAZ; bkz. common.replay.ReplayGuard.
    """
    if len(packet) < OVERHEAD:
        return None
    header = packet[:HEADER_LEN]
    counter, ptype = struct.unpack(">IB", header)
    nonce = make_nonce(session_id, direction, counter)
    pt = ascon_decrypt(key, nonce, header, packet[HEADER_LEN:], "Ascon-AEAD128")
    if pt is None:
        return None
    return OpenedPacket(counter, ptype, pt)
