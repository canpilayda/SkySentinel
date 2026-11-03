"""Güvenli paket testleri. Aynı vektör firmware/test/test_native içinde de var:
iki taraf da aynı baytları üretmeli (diller arası uyum)."""
from common.secure_packet import Direction, PacketType, open_packet, seal
from common.third_party.pyascon import ascon_encrypt

KEY = bytes(range(16))
SID = b"SSENT1NL"
CROSS_VECTOR = bytes.fromhex(
    "00000001109CB8BFD5A23E1A80FFEF8AC3613F41949F1561B95E10029590DE08")


def test_nist_kat_count1():
    # firmware/lib/ascon/LWC_AEAD_KAT_128_128.txt, Count = 1
    assert ascon_encrypt(KEY, bytes(range(16, 32)), b"", b"").hex().upper() == \
        "4F9C278211BEC9316BF68F46EE8B2EC6"


def test_cross_language_vector():
    assert seal(KEY, SID, Direction.DOWNLINK, 1, PacketType.TELEMETRY, b"SkySentinel") == CROSS_VECTOR


def test_roundtrip_and_tamper():
    pkt = seal(KEY, SID, Direction.UPLINK, 42, PacketType.COMMAND, b"\x01\x02\x03")
    op = open_packet(KEY, SID, Direction.UPLINK, pkt)
    assert op and op.counter == 42 and op.plaintext == b"\x01\x02\x03"
    assert open_packet(KEY, SID, Direction.DOWNLINK, pkt) is None  # yanlış yön
    for i in range(len(pkt)):
        bad = bytearray(pkt)
        bad[i] ^= 1
        assert open_packet(KEY, SID, Direction.UPLINK, bytes(bad)) is None


def test_wrong_key_rejected():
    pkt = seal(bytes(16), SID, Direction.UPLINK, 7, PacketType.COMMAND, b"x")
    assert open_packet(KEY, SID, Direction.UPLINK, pkt) is None
