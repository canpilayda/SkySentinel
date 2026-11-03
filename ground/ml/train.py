"""GPS sahteciliği tespit modeli eğitimi (İP5).

Girdi: data/processed/features.csv  (ground.features.window_features çıktısı,
       'label' (0/1) ve 'flight_id' sütunlarıyla)
Çıktı: models/rf_gps_spoof.joblib

Veri UÇUŞ BAZINDA ayrılır (GroupShuffleSplit): aynı uçuşun pencereleri hem
eğitimde hem testte olmamalı, yoksa F1 yapay olarak yüksek çıkar.

python -m ground.ml.train
"""
from __future__ import annotations

from pathlib import Path

import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import classification_report
from sklearn.model_selection import GroupShuffleSplit

from ground.features import FEATURES


def main(path: str = "data/processed/features.csv",
         out: str = "models/rf_gps_spoof.joblib") -> None:
    df = pd.read_csv(path)
    gss = GroupShuffleSplit(n_splits=1, test_size=0.3, random_state=42)
    tr, te = next(gss.split(df, groups=df["flight_id"]))
    model = RandomForestClassifier(n_estimators=200, class_weight="balanced",
                                   random_state=42)
    model.fit(df.iloc[tr][FEATURES], df.iloc[tr]["label"])
    print(classification_report(df.iloc[te]["label"], model.predict(df.iloc[te][FEATURES]),
                                digits=3))
    Path(out).parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(model, out)
    print("Kaydedildi:", out)
    # TODO: Isolation Forest / XGBoost karşılaştırması (zaman kalırsa)


if __name__ == "__main__":
    main()
