from __future__ import annotations

import random
import time


class Attack:
    """Kanal ortasındaki saldırgan için temel sınıf.

    start_s / duration_s: saldırının senaryo başından itibaren etkin olduğu aralık.
    `events` listesi, tespit gecikmesi (H4) için saldırı başlangıç zamanını tutar.
    """

    name = "base"

    def __init__(self, start_s: float = 10.0, duration_s: float = 30.0,
                 seed: int = 0, **params) -> None:
        self.t0 = time.time()
        self.start_s = start_s
        self.duration_s = duration_s
        self.rng = random.Random(seed)
        self.params = params
        self.events: list[tuple[float, str]] = []
        self._announced = False

    def active(self) -> bool:
        t = time.time() - self.t0
        on = self.start_s <= t < self.start_s + self.duration_s
        if on and not self._announced:
            self.events.append((time.time(), f"{self.name}:start"))
            self._announced = True
        return on

    def on_downlink(self, pkt: bytes) -> list[bytes]:
        return [pkt]

    def on_uplink(self, pkt: bytes) -> list[bytes]:
        return [pkt]

    def inject(self, now: float) -> list[tuple[tuple, bytes]]:
        """Kendiliğinden üretilen paketler: [(hedef_adres, veri), ...]."""
        return []


class NoAttack(Attack):
    name = "none"
