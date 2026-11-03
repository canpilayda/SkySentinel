from __future__ import annotations

from attacker.attacks.base import Attack


class Eavesdrop(Attack):
    """Paketleri kaydeder; şifreli içerikten bilgi çıkarmaya çalışır.

    Beklenen: yalnızca sayaç ve tip (açık başlık) görülebilir, içerik okunamaz.
    TODO(İP4): kayıtları data/raw/eavesdrop/ altına yaz; şifresiz modda
    (güvenlik katmanı kapalı derleme) aynı deneyi tekrarlayıp farkı göster.
    """

    name = "eavesdrop"

    def __init__(self, **kw) -> None:
        super().__init__(**kw)
        self.captured: list[bytes] = []

    def on_downlink(self, pkt: bytes) -> list[bytes]:
        if self.active():
            self.captured.append(pkt)
        return [pkt]

    def on_uplink(self, pkt: bytes) -> list[bytes]:
        if self.active():
            self.captured.append(pkt)
        return [pkt]
