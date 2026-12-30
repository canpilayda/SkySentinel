"""Saldırgan modülü. Tehdit modeli: telsizi dinleyip değiştirebilir ve sahte GPS yayabilir; ANAHTARI BİLMEZ.

Her saldırı üç kancayı kullanır:
  on_downlink(t, pkt) -> [pkt...]   roket -> yer
  on_uplink(t, pkt)   -> [pkt...]   yer -> roket
  on_gps(t, fix)      -> fix        roketin GPS alıcısına giden sinyal (telsiz kanalı DEĞİL)
ve inject(t) ile kendiliğinden yukarı yönde paket gönderir.
"""
import os
import math
import random

from . import protocol as P


class Attack:
    label = "normal"      # ML ve ajan testindeki gerçek etiket

    def __init__(self, rng, start=3.0, duration=1e9, **kw):
        self.rng, self.start, self.end, self.kw = rng, start, start + duration, kw
        self.sent = 0           # üretilen saldırı paketi sayısı
        self._n, self._last = 0, -1e9
        self.t0 = None          # kalkış anı; süreler kalkışa göre

    def visible(self, t):
        """Son 2 saniyede gerçekten bir şey yaptı mı? (seyrek saldırılarda pencere etiketi için)"""
        if self.sent != self._n:
            self._n, self._last = self.sent, t
        return self.active(t) and t - self._last <= 2.0

    def active(self, t):
        return self.t0 is not None and self.start <= t - self.t0 < self.end

    def rel(self, t):
        return t - self.t0 - self.start

    def on_downlink(self, t, pkt):
        return [pkt]

    def on_uplink(self, t, pkt):
        return [pkt]

    def on_gps(self, t, fix):
        return fix

    def inject(self, t):
        return []


class Eavesdrop(Attack):
    """Dinleme: kaydeder, hiçbir şeyi değiştirmez. Karşı taraftan görülemez."""
    label = "normal"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.log = []

    def on_downlink(self, t, pkt):
        self.log.append(pkt)
        return [pkt]


class Replay(Attack):
    """Yakalanan geçerli komutları yeniden gönderir."""
    label = "replay"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.saved, self.next = [], None

    def on_uplink(self, t, pkt):
        self.saved.append(pkt)
        return [pkt]

    def inject(self, t):
        if not self.active(t) or not self.saved or (self.next and t < self.next):
            return []
        self.next = t + self.rng.uniform(0.3, 1.5)
        self.sent += 1
        return [self.rng.choice(self.saved)]


class Delay(Attack):
    """Geciktirme: komutu yutar, daha sonra İLK KEZ gönderir. Sayaç hâlâ geçerlidir, süre sınırı yakalar."""
    label = "replay"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.held = []

    def on_uplink(self, t, pkt):
        if not self.active(t):
            return [pkt]
        self.held.append((t + self.kw.get("hold", 4.0), pkt))
        return []

    def inject(self, t):
        out = [p for x, p in self.held if x <= t]
        self.held = [(x, p) for x, p in self.held if x > t]
        self.sent += len(out)
        return out


class Forge(Attack):
    """Sahte komut: rastgele çöp, yanlış anahtarla üretilmiş paket ve başlığı değiştirilmiş gerçek paket."""
    label = "forged"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.key, self.next, self.seen = self.rng.randbytes(16), None, None

    def on_uplink(self, t, pkt):
        self.seen = pkt
        return [pkt]

    def inject(self, t):
        if not self.active(t) or (self.next and t < self.next):
            return []
        self.next = t + self.rng.uniform(0.5, 1.5)    # yavaş: sel değil
        self.sent += 1
        kind = self.rng.randrange(3)
        if kind == 0 or (kind == 2 and not self.seen):
            return [self.rng.randbytes(self.rng.choice((P.CMD_LEN, 20, 60)))]
        if kind == 1:
            body = P.COMMAND.pack(self.rng.randint(1, 7), self.rng.randint(1, 3), int(t * 1000) + 1000, 0)
            return [P.seal(self.key, P.UP, P.FT_COMMAND, 1, self.rng.randint(1, 9999), body)]
        b = bytearray(self.seen)
        b[3] = (b[3] + 1 + self.rng.randrange(50)) & 0xFF       # sayacı büyüt: tekrar kontrolünü aşmayı dener
        return [bytes(b)]


class Tamper(Attack):
    """Veri bozma: paketlerin bir kısmında rastgele tek bit çevirir (başlık, veri ya da etiket)."""
    label = "tamper"

    def _flip(self, t, pkt):
        if self.active(t) and self.rng.random() < self.kw.get("rate", 0.3):
            b = bytearray(pkt)
            b[self.rng.randrange(len(b))] ^= 1 << self.rng.randrange(8)
            self.sent += 1
            return [bytes(b)]
        return [pkt]

    on_downlink = _flip
    on_uplink = _flip


class Jam(Attack):
    """Karıştırma: paketlerin çoğunu düşürür."""
    label = "dos"

    def on_downlink(self, t, pkt):
        if self.active(t) and self.rng.random() < self.kw.get("drop", 0.7):
            self.sent += 1
            return []
        return [pkt]

    on_uplink = on_downlink


class Flood(Attack):
    """Kanalı geçersiz paketle doldurma (roketin alıcısına)."""
    label = "dos"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.acc = 0.0

    def inject(self, t):
        if not self.active(t):
            return []
        self.acc += self.kw.get("pps", 60) * 0.02
        n, self.acc = int(self.acc), self.acc % 1
        self.sent += n
        return [self.rng.randbytes(self.rng.choice((32, 40))) for _ in range(n)]


class GpsSpoof(Attack):
    """GPS sahteciliği. mode:
      jump_alt  irtifa bir anda `size` m kayar        slow_alt  irtifa `rate` m/s hızla kayar
      jump_h    konum yatayda bir anda kayar          slow_h    konum yavaşça kayar, bildirilen hız da uyumlu
      freeze    alıcıya hep aynı konum verilir (eğitimde KULLANILMAZ: hiç görülmemiş saldırı testi)
      meacon    eski gerçek sinyal gecikmeli verilir  (eğitimde KULLANILMAZ)
    """
    label = "gps"

    def __init__(self, *a, **k):
        super().__init__(*a, **k)
        self.mode = self.kw.get("mode", "jump_alt")
        self.dir = self.rng.uniform(0, 2 * math.pi)
        self.sign = self.kw.get("sign", self.rng.choice((-1, 1)))
        self.hist, self.froze = [], None

    def on_gps(self, t, fix):
        self.hist.append((t, fix))
        if not self.active(t):
            return fix
        self.sent += 1
        if self.mode == "meacon":
            d = t - self.kw.get("delay", 4.0)
            old = [f for x, f in self.hist if x <= d and f["valid"]]
            return dict(old[-1]) if old else fix
        if self.mode == "freeze":
            if self.froze is None and fix["valid"]:
                self.froze = dict(fix)
            return dict(self.froze) if self.froze else fix
        if not fix["valid"]:        # sahte vericinin sinyali güçlüdür ama gerçek konumu bilmesi gerekir
            return fix
        f, x = dict(fix), self.rel(t)
        size, rate = self.kw.get("size", 150.0), self.kw.get("rate", 3.0)
        if self.mode == "jump_alt":
            f["alt"] += self.sign * size
        elif self.mode == "slow_alt":
            f["alt"] += self.sign * rate * x
        elif self.mode == "jump_h":
            f["e"] += size * math.cos(self.dir)
            f["n"] += size * math.sin(self.dir)
        elif self.mode == "slow_h":
            f["e"] += rate * x * math.cos(self.dir)
            f["n"] += rate * x * math.sin(self.dir)
            f["ve"] += rate * math.cos(self.dir)
            f["vn"] += rate * math.sin(self.dir)
        else:
            raise ValueError(self.mode)
        return f

    def offset(self, t):
        """Verilen anda enjekte edilen hata (m); rapor için."""
        if not self.active(t):
            return 0.0
        return self.kw.get("size", 150.0) if self.mode.startswith("jump") else self.kw.get("rate", 3.0) * self.rel(t)


KINDS = {"eavesdrop": Eavesdrop, "replay": Replay, "delay": Delay, "forge": Forge, "tamper": Tamper, "jam": Jam,
         "flood": Flood, "gps_spoof": GpsSpoof}


def make(spec, rng):
    s = dict(spec)
    kind = s.pop("type")
    return KINDS[kind](rng, s.pop("start_s", 3.0), s.pop("duration_s", 1e9), **s)
