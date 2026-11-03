from __future__ import annotations

from attacker.attacks.base import Attack


class Replay(Attack):
    """Kaydedilmiş geçerli bir komutu (yukarı hat) tekrar gönderir.

    Beklenen: modül sayaç <= son kabul edilen olduğu için reddeder.
    """

    name = "replay"

    def __init__(self, interval_s: float = 1.0, **kw) -> None:
        super().__init__(**kw)
        self.interval_s = interval_s
        self.recorded: list[bytes] = []
        self._last = 0.0

    def on_uplink(self, pkt: bytes) -> list[bytes]:
        self.recorded.append(pkt)  # saldırı öncesinde de kaydet
        return [pkt]

    def inject(self, now: float):
        from common import config
        if not (self.active() and self.recorded and now - self._last >= self.interval_s):
            return []
        self._last = now
        to_air = ("127.0.0.1", config.load()["channel"]["air_send"])
        return [(to_air, self.rng.choice(self.recorded))]
