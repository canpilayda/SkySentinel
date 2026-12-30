import pathlib, re, random
import pytest
from skysentinel import ascon, vehicle

KAT = pathlib.Path(__file__).parent / "vectors/LWC_AEAD_KAT_128_128.txt"
VECS = [{k: bytes.fromhex(v) for k, v in re.findall(r"(Key|Nonce|PT|AD|CT) = ?([0-9A-F]*)", b)}
        for b in KAT.read_text().split("\n\n") if "Key" in b]


def test_vector_count():
    assert len(VECS) == 1089


@pytest.mark.parametrize("impl", ["python", "c"])
def test_official_vectors(impl):
    enc, dec = (ascon.encrypt, ascon.decrypt) if impl == "python" else (vehicle.c_encrypt, vehicle.c_decrypt)
    for v in VECS:
        assert enc(v["Key"], v["Nonce"], v["AD"], v["PT"]) == v["CT"]
        assert dec(v["Key"], v["Nonce"], v["AD"], v["CT"]) == v["PT"]


def test_every_single_bit_flip_rejected():
    r = random.Random(1)
    k, n, ad, pt = r.randbytes(16), r.randbytes(16), r.randbytes(7), r.randbytes(60)
    ct = vehicle.c_encrypt(k, n, ad, pt)
    whole = ad + ct
    for bit in range(len(whole) * 8):
        b = bytearray(whole)
        b[bit // 8] ^= 1 << bit % 8
        assert vehicle.c_decrypt(k, n, bytes(b[:7]), bytes(b[7:])) is None
