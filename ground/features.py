"""Kayan pencere özellik çıkarımı (İP5).

Özellikler (proje önerisi ile aynı):
  - alt_diff_m      : GPS irtifası – barometrik irtifa
  - vz_diff_mps     : GPS dikey hızı – baro/IMU'dan türetilen dikey hız
  - speed_diff_mps  : GPS yatay hızı – IMU'dan türetilen hız (TODO)
  - pos_rate_mps    : konum değişim hızı (ani sıçrama göstergesi)
  - loss_rate       : paket kaybı oranı
  - invalid_count   : geçersiz paket sayısı
"""
from __future__ import annotations

import numpy as np
import pandas as pd

FEATURES = ["alt_diff_m", "vz_diff_mps", "speed_diff_mps", "pos_rate_mps",
            "loss_rate", "invalid_count"]

EARTH_R = 6_371_000.0


def haversine_m(lat1, lon1, lat2, lon2):
    p1, p2 = np.radians(lat1), np.radians(lat2)
    dphi, dl = p2 - p1, np.radians(lon2 - lon1)
    a = np.sin(dphi / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin(dl / 2) ** 2
    return 2 * EARTH_R * np.arcsin(np.sqrt(a))


def window_features(df: pd.DataFrame, window_s: float = 2.0) -> pd.DataFrame:
    """Birleştirilmiş zaman serisinden (t, lat, lon, gps_alt_m, gps_vz_mps,
    baro_alt_m, baro_vz_mps, loss_rate, invalid_count, [label]) pencere özellikleri üretir.
    """
    df = df.sort_values("t").copy()
    df["alt_diff_m"] = df["gps_alt_m"] - df["baro_alt_m"]
    df["vz_diff_mps"] = df["gps_vz_mps"] - df["baro_vz_mps"]
    dt = df["t"].diff().replace(0, np.nan)
    dist = haversine_m(df["lat"].shift(), df["lon"].shift(), df["lat"], df["lon"])
    df["pos_rate_mps"] = (dist / dt).fillna(0.0)
    df["speed_diff_mps"] = 0.0  # TODO(İP5): IMU entegrasyonundan hız tahmini
    df["win"] = (df["t"] // window_s).astype(int)
    agg = {f: "mean" for f in FEATURES}
    agg["pos_rate_mps"] = "max"
    agg["invalid_count"] = "sum"
    if "label" in df:
        agg["label"] = "max"
    if "flight_id" in df:
        agg["flight_id"] = "first"
    return df.groupby("win").agg(agg).reset_index()
