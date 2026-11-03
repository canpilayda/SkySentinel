"""Kural tabanlı fizik kontrolü – referans yöntem ve ajan çevrimdışıyken yedek."""
from __future__ import annotations

from dataclasses import dataclass, field

from common import config


@dataclass
class PhysicsResult:
    state: str                      # "NORMAL" | "SUSPECT" | "ATTACK"
    reasons: list[str] = field(default_factory=list)


def check(feat: dict, thr: dict | None = None) -> PhysicsResult:
    thr = thr or config.load()["thresholds"]
    reasons = []
    if abs(feat.get("alt_diff_m", 0.0)) > thr["gps_baro_alt_diff_m"]:
        reasons.append(f"GPS–baro irtifa farkı {feat['alt_diff_m']:.1f} m")
    if abs(feat.get("vz_diff_mps", 0.0)) > thr["gps_baro_vz_diff_mps"]:
        reasons.append(f"GPS–baro dikey hız farkı {feat['vz_diff_mps']:.1f} m/s")
    if feat.get("pos_rate_mps", 0.0) > 25.0:  # TODO(İP1): çok rotorlu azami hız
        reasons.append(f"konum sıçraması {feat['pos_rate_mps']:.0f} m/s")
    if feat.get("loss_rate", 0.0) > thr["packet_loss_jamming"]:
        reasons.append(f"paket kaybı %{100 * feat['loss_rate']:.0f}")
    if feat.get("invalid_count", 0) >= thr["invalid_max_in_window"]:
        reasons.append(f"{feat['invalid_count']} geçersiz paket")
    if not reasons:
        return PhysicsResult("NORMAL")
    return PhysicsResult("ATTACK" if len(reasons) >= 2 else "SUSPECT", reasons)
