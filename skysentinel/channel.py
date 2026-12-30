"""Telsiz kanalı: kayıp ve gecikme. Saldırgan bu yolun ortasında oturur."""


class Channel:
    def __init__(self, rng, loss=0.02, loss_per_km=0.02, delay=(0.02, 0.08)):
        self.rng, self.loss, self.lpk, self.delay = rng, loss, loss_per_km, delay
        self.q = []

    def send(self, t, pkt, dist_m=0.0):
        if self.rng.random() < self.loss + self.lpk * dist_m / 1000:
            return
        self.q.append((t + self.rng.uniform(*self.delay), pkt))

    def receive(self, t):
        out = sorted((x for x in self.q if x[0] <= t), key=lambda x: x[0])
        if out:
            self.q = [x for x in self.q if x[0] > t]
        return [p for _, p in out]
