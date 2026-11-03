from __future__ import annotations

from attacker.attacks.base import Attack


class Tamper(Attack):
    """Veri bozma: aşağı/yukarı hattaki paketlerde rastgele bit çevirir.

    target="downlink" | "uplink" | "both", rate: etkilenen paket oranı
    Beklenen: etiket doğrulaması başarısız, paket atılır.
    """

    name = "tamper"

    def __init__(self, target: str = "both", rate: float = 0.5, **kw) -> None:
        super().__init__(**kw)
        self.target = target
        self.rate = rate

    def _flip(self, pkt: bytes) -> bytes:
        b = bytearray(pkt)
        i = self.rng.randrange(len(b))
        b[i] ^= 1 << self.rng.randrange(8)
        return bytes(b)

    def on_downlink(self, pkt: bytes) -> list[bytes]:
        if self.target in ("downlink", "both") and self.active() and self.rng.random() < self.rate:
            return [self._flip(pkt)]
        return [pkt]

    def on_uplink(self, pkt: bytes) -> list[bytes]:
        if self.target in ("uplink", "both") and self.active() and self.rng.random() < self.rate:
            return [self._flip(pkt)]
        return [pkt]
