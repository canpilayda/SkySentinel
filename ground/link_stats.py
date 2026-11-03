"""Bağlantı istatistikleri (karıştırma/DoS tespiti için)."""
from __future__ import annotations

import time
from collections import deque


class LinkStats:
    def __init__(self, window_s: float = 5.0) -> None:
        self.window_s = window_s
        self.valid: deque[float] = deque()
        self.invalid: deque[float] = deque()
        self.replayed: deque[float] = deque()
        self.last_counter: int | None = None
        self.gaps = 0  # sayaç atlamalarından çıkarılan kayıp paket sayısı (toplam)
        self._gap_events: deque[tuple[float, int]] = deque()

    def _trim(self, now: float) -> None:
        for dq in (self.valid, self.invalid, self.replayed):
            while dq and now - dq[0] > self.window_s:
                dq.popleft()
        while self._gap_events and now - self._gap_events[0][0] > self.window_s:
            self._gap_events.popleft()

    def on_valid(self, counter: int, now: float | None = None) -> None:
        now = now or time.time()
        if self.last_counter is not None and counter > self.last_counter + 1:
            lost = counter - self.last_counter - 1
            self.gaps += lost
            self._gap_events.append((now, lost))
        self.last_counter = counter
        self.valid.append(now)

    def on_invalid(self, now: float | None = None) -> None:
        self.invalid.append(now or time.time())

    def on_replay(self, now: float | None = None) -> None:
        self.replayed.append(now or time.time())

    def snapshot(self, now: float | None = None) -> dict:
        now = now or time.time()
        self._trim(now)
        lost = sum(n for _, n in self._gap_events)
        ok = len(self.valid)
        return {
            "window_s": self.window_s,
            "valid": ok,
            "invalid": len(self.invalid),
            "replayed": len(self.replayed),
            "lost": lost,
            "loss_rate": lost / (lost + ok) if (lost + ok) else 0.0,
        }
