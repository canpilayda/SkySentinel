"""Ascon-AEAD128 (NIST SP 800-232), saf Python.

Anlaşılır olsun diye yazıldı; yavaş ama roket telemetrisine yeter (paket başına ~0,3 ms).
Doğruluğu NIST biçimindeki resmî test vektörleriyle sınanır: tests/test_crypto.py
"""
import hmac

M = 0xFFFFFFFFFFFFFFFF
IV = 0x00001000808C0001
RC = (0xF0, 0xE1, 0xD2, 0xC3, 0xB4, 0xA5, 0x96, 0x87, 0x78, 0x69, 0x5A, 0x4B)


def _perm(s, rounds):
    x0, x1, x2, x3, x4 = s
    for c in RC[12 - rounds:]:
        x2 ^= c                                   # tur sabiti
        x0 ^= x4; x4 ^= x3; x2 ^= x1              # doğrusal olmayan katman (5 bitlik S-box)
        t0 = x0 ^ (~x1 & x2); t1 = x1 ^ (~x2 & x3); t2 = x2 ^ (~x3 & x4)
        t3 = x3 ^ (~x4 & x0); t4 = x4 ^ (~x0 & x1)
        t1 ^= t0; t0 ^= t4; t3 ^= t2; t2 = ~t2
        t0 &= M; t1 &= M; t2 &= M; t3 &= M; t4 &= M
        x0 = t0 ^ (t0 >> 19 | t0 << 45) ^ (t0 >> 28 | t0 << 36)   # bitleri yayma katmanı
        x1 = t1 ^ (t1 >> 61 | t1 << 3) ^ (t1 >> 39 | t1 << 25)
        x2 = t2 ^ (t2 >> 1 | t2 << 63) ^ (t2 >> 6 | t2 << 58)
        x3 = t3 ^ (t3 >> 10 | t3 << 54) ^ (t3 >> 17 | t3 << 47)
        x4 = t4 ^ (t4 >> 7 | t4 << 57) ^ (t4 >> 41 | t4 << 23)
        x0 &= M; x1 &= M; x2 &= M; x3 &= M; x4 &= M
    return [x0, x1, x2, x3, x4]


def _le(b):
    return int.from_bytes(b, "little")


def _init(key, nonce, ad):
    if len(key) != 16 or len(nonce) != 16:
        raise ValueError("anahtar ve nonce 16 bayt olmalı")
    k0, k1 = _le(key[:8]), _le(key[8:])
    s = _perm([IV, k0, k1, _le(nonce[:8]), _le(nonce[8:])], 12)
    s[3] ^= k0; s[4] ^= k1
    if ad:
        p = ad + b"\x01" + bytes(15 - len(ad) % 16)
        for i in range(0, len(p), 16):
            s[0] ^= _le(p[i:i + 8]); s[1] ^= _le(p[i + 8:i + 16])
            s = _perm(s, 8)
    s[4] ^= 1 << 63
    return s, k0, k1


def _final(s, k0, k1):
    s[2] ^= k0; s[3] ^= k1
    s = _perm(s, 12)
    return ((s[3] ^ k0).to_bytes(8, "little") + (s[4] ^ k1).to_bytes(8, "little"))


def encrypt(key, nonce, ad, pt):
    """Şifreli veri + 16 baytlık etiket döndürür."""
    s, k0, k1 = _init(key, nonce, ad)
    out = b""
    full = len(pt) - len(pt) % 16
    for i in range(0, full, 16):
        s[0] ^= _le(pt[i:i + 8]); s[1] ^= _le(pt[i + 8:i + 16])
        out += s[0].to_bytes(8, "little") + s[1].to_bytes(8, "little")
        s = _perm(s, 8)
    last = pt[full:]
    p = last + b"\x01" + bytes(15 - len(last))
    s[0] ^= _le(p[:8]); s[1] ^= _le(p[8:])
    out += (s[0].to_bytes(8, "little") + s[1].to_bytes(8, "little"))[:len(last)]
    return out + _final(s, k0, k1)


def decrypt(key, nonce, ad, ct):
    """Etiket tutmazsa None döndürür."""
    if len(ct) < 16:
        return None
    ct, tag = ct[:-16], ct[-16:]
    s, k0, k1 = _init(key, nonce, ad)
    out = b""
    full = len(ct) - len(ct) % 16
    for i in range(0, full, 16):
        c0, c1 = _le(ct[i:i + 8]), _le(ct[i + 8:i + 16])
        out += (s[0] ^ c0).to_bytes(8, "little") + (s[1] ^ c1).to_bytes(8, "little")
        s[0], s[1] = c0, c1
        s = _perm(s, 8)
    last = ct[full:]
    ks = s[0].to_bytes(8, "little") + s[1].to_bytes(8, "little")
    pl = bytes(a ^ b for a, b in zip(last, ks))
    out += pl
    p = pl + b"\x01" + bytes(15 - len(last))
    s[0] ^= _le(p[:8]); s[1] ^= _le(p[8:])
    return out if hmac.compare_digest(tag, _final(s, k0, k1)) else None
