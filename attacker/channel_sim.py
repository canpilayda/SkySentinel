"""Telsiz kanalı simülatörü: gecikme, rastgele kayıp ve saldırı kancaları.

    köprü (hava) <--UDP--> ChannelSim <--UDP--> yer istasyonu

Her paket, iletilmeden önce etkin saldırının `on_downlink` / `on_uplink`
kancasından geçer. Kanca paket listesi döndürür (boş = düşür, birden çok =
enjeksiyon).
"""
from __future__ import annotations

import heapq
import random
import socket
import time
from dataclasses import dataclass, field

from common import config
from attacker.attacks.base import Attack, NoAttack


@dataclass(order=True)
class _Pending:
    due: float
    dest: tuple = field(compare=False)
    data: bytes = field(compare=False)


@dataclass
class ChannelStats:
    down_in: int = 0
    down_out: int = 0
    up_in: int = 0
    up_out: int = 0
    dropped: int = 0


class ChannelSim:
    def __init__(self, attack: Attack | None = None, delay_ms: float | None = None,
                 loss_rate: float | None = None, seed: int = 0) -> None:
        ch = config.load()["channel"]
        self.ch = ch
        self.delay = (delay_ms if delay_ms is not None else ch["delay_ms"]) / 1000.0
        self.loss = loss_rate if loss_rate is not None else ch["loss_rate"]
        self.rng = random.Random(seed)
        self.attack = attack or NoAttack()
        self.stats = ChannelStats()
        self.air = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.air.bind(("127.0.0.1", ch["air_listen"]))
        self.ground = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.ground.bind(("127.0.0.1", ch["ground_listen"]))
        for s in (self.air, self.ground):
            s.setblocking(False)
        self.queue: list[_Pending] = []

    def _schedule(self, dest: tuple, data: bytes) -> None:
        if self.rng.random() < self.loss:
            self.stats.dropped += 1
            return
        jitter = self.rng.uniform(0, self.delay * 0.2)
        heapq.heappush(self.queue, _Pending(time.time() + self.delay + jitter, dest, data))

    def step(self) -> None:
        to_ground = ("127.0.0.1", self.ch["ground_send"])
        to_air = ("127.0.0.1", self.ch["air_send"])
        try:
            while True:
                pkt, _ = self.air.recvfrom(4096)
                self.stats.down_in += 1
                for p in self.attack.on_downlink(pkt):
                    self._schedule(to_ground, p)
        except BlockingIOError:
            pass
        try:
            while True:
                pkt, _ = self.ground.recvfrom(4096)
                self.stats.up_in += 1
                for p in self.attack.on_uplink(pkt):
                    self._schedule(to_air, p)
        except BlockingIOError:
            pass
        for p in self.attack.inject(time.time()):
            self._schedule(*p)
        now = time.time()
        while self.queue and self.queue[0].due <= now:
            item = heapq.heappop(self.queue)
            sock = self.ground if item.dest == to_ground else self.air
            sock.sendto(item.data, item.dest)
            if item.dest == to_ground:
                self.stats.down_out += 1
            else:
                self.stats.up_out += 1

    def run(self, duration_s: float | None = None) -> ChannelStats:
        t_end = None if duration_s is None else time.time() + duration_s
        while t_end is None or time.time() < t_end:
            self.step()
            time.sleep(0.0005)
        return self.stats


if __name__ == "__main__":
    print("Kanal simülatörü (saldırısız) çalışıyor. Ctrl+C ile çık.")
    try:
        ChannelSim().run()
    except KeyboardInterrupt:
        pass
