"""Senaryo çalıştırıcı: YAML'daki saldırıyı kanal simülatörüne bağlar.

python -m attacker.run_scenario attacker/scenarios/replay.yaml --repeat 30
"""
from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

import yaml

from attacker.attacks import REGISTRY
from attacker.channel_sim import ChannelSim


def run_once(spec: dict, run_idx: int, out_dir: Path) -> dict:
    seed = spec.get("seed", 0) + run_idx
    attack_cls = REGISTRY[spec["attack"]]
    attack = attack_cls(seed=seed, **spec.get("params", {}))
    sim = ChannelSim(attack=attack, seed=seed, **spec.get("channel", {}))
    try:
        stats = sim.run(duration_s=spec.get("duration_s", 60))
    finally:
        sim.air.close()
        sim.ground.close()
    result = {"scenario": spec["name"], "run": run_idx, "seed": seed,
              "channel": asdict(stats), "events": attack.events}
    (out_dir / f"run_{run_idx:03d}.json").write_text(json.dumps(result, indent=2))
    return result


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("scenario")
    ap.add_argument("--repeat", type=int, default=1)
    a = ap.parse_args()
    spec = yaml.safe_load(Path(a.scenario).read_text())
    if spec["attack"].startswith("gps_spoof"):
        raise SystemExit("GPS senaryoları için: python -m attacker.gps_spoof (SITL üzerinden)")
    out = Path("data/raw") / spec["name"] / time.strftime("%Y%m%d_%H%M%S")
    out.mkdir(parents=True, exist_ok=True)
    for i in range(a.repeat):
        r = run_once(spec, i, out)
        print(f"[{i + 1}/{a.repeat}] {r['channel']}")
    print("Sonuçlar:", out)


if __name__ == "__main__":
    main()
