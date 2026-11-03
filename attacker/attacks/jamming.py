from __future__ import annotations

import os

from attacker.attacks.base import Attack


class Jamming(Attack):
    """Karıştırma / DoS.

    drop_rate: düşürülen paket oranı (seçici/tam karıştırma)
    flood_hz:  saniyede üretilen çöp paket sayısı (kanalı doldurma)
    Beklenen: paket kaybı ve geçersiz paket istatistiğiyle tespit.
    """

    name = "jamming"

    def __init__(self, drop_rate: float = 0.6, flood_hz: float = 50.0, **kw) -> None:
        super().__init__(**kw)
        self.drop_rate = drop_rate
        self.flood_hz = flood_hz
        self._last = 0.0

    def _drop(self, pkt: bytes) -> list[bytes]:
        if self.active() and self.rng.random() < self.drop_rate:
            return []
        return [pkt]

    on_downlink = _drop
    on_uplink = _drop

    def inject(self, now: float):
        from common import config
        if not self.active() or self.flood_hz <= 0 or now - self._last < 1.0 / self.flood_hz:
            return []
        self._last = now
        ch = config.load()["channel"]
        junk = os.urandom(self.rng.randint(21, 80))
        return [(("127.0.0.1", ch["air_send"]), junk), (("127.0.0.1", ch["ground_send"]), junk)]
