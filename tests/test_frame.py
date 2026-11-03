from common.frame import FrameParser, FrameType, crc16_ccitt, encode


def test_crc_known_value():
    assert crc16_ccitt(b"123456789") == 0x29B1  # CRC-16/CCITT-FALSE


def test_roundtrip_with_garbage_and_split():
    data = b"\x00\xA5" + encode(FrameType.RADIO_TX, b"\xA5\x5A\x00\xFF") + encode(FrameType.LOG, b"hi")
    p = FrameParser()
    out = []
    for i in range(len(data)):  # bayt bayt besle
        out += p.feed(data[i:i + 1])
    assert out == [(FrameType.RADIO_TX, b"\xA5\x5A\x00\xFF"), (FrameType.LOG, b"hi")]


def test_bad_crc_dropped():
    fr = bytearray(encode(FrameType.PING, b"abc"))
    fr[6] ^= 0xFF
    p = FrameParser()
    assert p.feed(bytes(fr)) == []
    assert p.crc_errors == 1
