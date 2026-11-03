from __future__ import annotations

import os
import struct

from attacker.attacks.base import Attack
from common.secure_packet import PacketType


class Forge(Attack):
    """Sahte komut: anahtarı bilmeyen saldırgan, yüksek sayaçlı sahte paket üretir.

    mode="random_tag": geçerli görünen başlık + rastgele veri/etiket
    mode="wrong_key":  aynı formatta ama yanlış anahtarla şifrelenmiş paket
    Beklenen: etiket doğrulaması reddeder; tekrar ederse kötüye kullanım kilidi.
    """

    name = "forge"

    def __init__(self, mode: str = "random_tag", interval_s: float = 0.5, **kw) -> None:
        super().__init__(**kw)
        self.mode = mode
        self.interval_s = interval_s
        self._last = 0.0
        self._ctr = 0x7FFF0000  # sayaç kontrolünü geçmek için büyük değer

    def _make(self) -> bytes:
        self._ctr += 1
        if self.mode == "wrong_key":
            from common import config
            from common.secure_packet import Direction, seal
            return seal(os.urandom(16), config.session_id(), Direction.UPLINK,
                        self._ctr, PacketType.COMMAND, os.urandom(33))
        header = struct.pack(">IB", self._ctr, PacketType.COMMAND)
        return header + os.urandom(33) + os.urandom(16)

    def inject(self, now: float):
        from common import config
        if not (self.active() and now - self._last >= self.interval_s):
            return []
        self._last = now
        return [(("127.0.0.1", config.load()["channel"]["air_send"]), self._make())]
