"""Sayaç tabanlı replay koruması.

Kural: son kabul edilenden KÜÇÜK VEYA EŞİT sayaçlı paket reddedilir.
(Kayan pencere KULLANILMIYOR; sıra dışı gelen eski paket de reddedilir.
Telemetri için kabul edilebilir bir kayıp; raporda bu tutarlı yazılmalı.)
"""
from __future__ import annotations


class ReplayGuard:
    def __init__(self, last_accepted: int = -1) -> None:
        self.last_accepted = last_accepted
        self.rejected = 0

    def check_and_update(self, counter: int) -> bool:
        if counter <= self.last_accepted:
            self.rejected += 1
            return False
        self.last_accepted = counter
        return True


class TxCounter:
    """Gönderen taraf sayacı. 32 bit taşarsa oturum yenilenmeli."""

    def __init__(self, start: int = 0) -> None:
        self.value = start

    def next(self) -> int:
        if self.value >= 0xFFFFFFFF:
            raise OverflowError("Sayaç taştı: yeni oturum değeri/anahtar gerekli")
        self.value += 1
        return self.value
