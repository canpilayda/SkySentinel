"""GPS sahteciliği – ArduPilot SITL'in GPS arıza (glitch) parametreleriyle.

GPS gerçek ortamda kandırılamayacağı için (yasal değil) sahtecilik SITL'in
simülasyon parametreleriyle yapılır:

- ani kaydırma (step): ofset tek seferde uygulanır
- yavaş kaydırma (drift): ofset zamanla doğrusal artar (ör. 0.5 m/s)

ÖNEMLİ: Parametre adları ArduPilot sürümüne göre değişir
(eski: SIM_GPS_GLITCH_X/Y/Z, yeni: SIM_GPS1_GLTCH_X/Y/Z). Önce MAVProxy'de
`param show SIM_GPS*` ile kendi sürümündeki adları kontrol et ve aşağıdaki
PARAM_* sabitlerini güncelle. X/Y birimi derece (enlem/boylam), Z metre.

Kullanım:
  python -m attacker.gps_spoof --mode step --north-m 50
  python -m attacker.gps_spoof --mode drift --rate-mps 0.5 --duration 60
"""
from __future__ import annotations

import argparse
import json
import time

from pymavlink import mavutil

from common import config

PARAM_X = "SIM_GPS1_GLTCH_X"  # TODO(İP4): sürümüne göre doğrula
PARAM_Y = "SIM_GPS1_GLTCH_Y"
PARAM_Z = "SIM_GPS1_GLTCH_Z"
M_PER_DEG_LAT = 111_320.0


def set_param(mav, name: str, value: float) -> None:
    mav.mav.param_set_send(mav.target_system, mav.target_component, name.encode(),
                           float(value), mavutil.mavlink.MAV_PARAM_TYPE_REAL32)


def apply_offset(mav, north_m: float, up_m: float = 0.0) -> None:
    set_param(mav, PARAM_X, north_m / M_PER_DEG_LAT)
    set_param(mav, PARAM_Z, up_m)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["step", "drift", "clear"], required=True)
    ap.add_argument("--north-m", type=float, default=50.0)
    ap.add_argument("--up-m", type=float, default=0.0)
    ap.add_argument("--rate-mps", type=float, default=0.5)
    ap.add_argument("--duration", type=float, default=60.0)
    ap.add_argument("--label-file", default="data/raw/gps_spoof_labels.jsonl")
    a = ap.parse_args()

    mav = mavutil.mavlink_connection(config.load()["sitl"]["mavlink_url"])
    mav.wait_heartbeat()

    def label(event: str, **kw) -> None:  # etiket: tespit gecikmesi (H4) için
        with open(a.label_file, "a") as f:
            f.write(json.dumps({"t": time.time(), "event": event, **kw}) + "\n")

    if a.mode == "clear":
        apply_offset(mav, 0.0, 0.0)
        label("spoof_end")
    elif a.mode == "step":
        label("spoof_start", kind="step", north_m=a.north_m, up_m=a.up_m)
        apply_offset(mav, a.north_m, a.up_m)
    else:
        label("spoof_start", kind="drift", rate_mps=a.rate_mps)
        t0 = time.time()
        while (t := time.time() - t0) < a.duration:
            apply_offset(mav, a.rate_mps * t, 0.0)
            time.sleep(0.5)
        label("spoof_drift_peak", north_m=a.rate_mps * a.duration)


if __name__ == "__main__":
    main()
