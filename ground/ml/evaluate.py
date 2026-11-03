"""Değerlendirme: kesinlik, duyarlılık, F1 (H3) ve tespit gecikmesi (H4).

Ani ve yavaş kaydırma senaryoları AYRI raporlanır.
"""
from __future__ import annotations

import pandas as pd
from sklearn.metrics import f1_score, precision_score, recall_score


def detection_latency_s(df: pd.DataFrame, attack_start_t: float, pred_col: str = "pred") -> float | None:
    """Saldırı başlangıcından sonraki ilk pozitif tahmine kadar geçen süre."""
    hits = df[(df["t"] >= attack_start_t) & (df[pred_col] == 1)]
    return None if hits.empty else float(hits["t"].iloc[0] - attack_start_t)


def report(y_true, y_pred, name: str) -> dict:
    r = {"senaryo": name,
         "precision": precision_score(y_true, y_pred, zero_division=0),
         "recall": recall_score(y_true, y_pred, zero_division=0),
         "f1": f1_score(y_true, y_pred, zero_division=0)}
    print(r)
    return r


if __name__ == "__main__":
    print("TODO(İP5): test uçuşlarını yükle, senaryo bazında report() ve "
          "detection_latency_s() çağır, sonuçları docs/05_test_raporu.md'ye işle.")
