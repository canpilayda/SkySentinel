"""Saldırı tespit modelleri: kurallı eşik (referans), Isolation Forest, Random Forest ve ikisinin birleşimi.

Eğitim, doğrulama ve test UÇUŞ bazında ayrıdır (farklı tohum aralıkları); aynı uçuşun pencereleri
iki kümeye birden düşmez.   Eğitim: python -m skysentinel.ml
"""
import argparse
import os
import pathlib
import random
from concurrent.futures import ProcessPoolExecutor

import joblib
import numpy as np

from .ground import FEATURES, LABELS
from .sim import Simulation

MODEL = pathlib.Path(__file__).resolve().parents[1] / "models" / "detector.joblib"
TRAIN, VAL = (100_000, 900), (200_000, 200)     # (ilk tohum, uçuş sayısı)


def random_attack(r, kind=None):
    """Rastgele parametreli bir saldırı. freeze ve meacon burada YOK: onlar görülmemiş saldırı testidir."""
    k = kind or r.choice(["none", "gps", "gps", "gps", "jam", "flood", "replay", "delay", "forge", "tamper"])
    if k == "none":
        return []
    a = {"start_s": round(r.uniform(1, 25), 1)}
    if k == "gps":
        m = r.choice(["jump_alt", "slow_alt", "jump_h", "slow_h"])
        a.update(type="gps_spoof", mode=m, size=round(r.uniform(30, 300)),
                 rate=round(r.uniform(1, 12) if m == "slow_alt" else r.uniform(2, 20), 1))
    else:
        a.update(type=k, duration_s=round(r.uniform(8, 30), 1))
        if k == "jam":
            a["drop"] = round(r.uniform(0.5, 1.0), 2)
        if k == "flood":
            a["pps"] = round(r.uniform(15, 150))
        if k == "tamper":
            a["rate"] = round(r.uniform(0.1, 0.8), 2)
    return [a]


def fly(sc):
    """Bir uçuşu çalıştırır; (senaryo, satırlar) döndürür. Satır: (t, tf, etiket, özellikler, kural etiketi)."""
    s = Simulation(sc).run()
    rows, end = [], 0.0
    for r in s.rows:
        if r["tf"] < 0 or r["f"] is None or (s.rocket.land_t and r["t"] > s.rocket.land_t):
            continue
        rows.append((r["t"], r["tf"], r["label"], [float(r["f"][k]) for k in FEATURES], r["rule"][0]))
    s.v.close()
    return sc, rows


def flights(scs, workers=None):
    with ProcessPoolExecutor(workers or os.cpu_count()) as ex:
        return list(ex.map(fly, scs, chunksize=8))


def dataset(first, n):
    return flights([{"seed": first + i, "attacks": random_attack(random.Random(first + i))} for i in range(n)])


def to_xy(fl):
    X, y = [], []
    for sc, rows in fl:
        a = sc["attacks"][0] if sc["attacks"] else None
        for t, tf, lab, f, _ in rows:
            if a:
                # saldırı başındaki ve sonundaki pencereler iki durumu birden içerir: etiketleri belirsiz
                e = a["start_s"] + a.get("duration_s", 1e9)
                lead = 0.3 if a.get("mode") in ("jump_h", "slow_h") else 1.0   # yatay sıçramanın izi ~1 s sürer
                if a["start_s"] <= tf < a["start_s"] + lead or e <= tf < e + 2.5:
                    continue
                # Yatay saldırının izi başlangıçta (sıçrama) ya da IMU yatay hızı geçerliyken görülür.
                # Sonraki pencereler sensörlerden AYIRT EDİLEMEZ; onları "gps" diye öğretmek modeli bozar.
                if a.get("mode") in ("jump_h", "slow_h") and tf > a["start_s"] + 3 and (a["mode"] == "jump_h" or tf > 20):
                    continue
            X.append(f)
            y.append(LABELS.index(lab))
    return np.array(X, np.float32), np.array(y)


class Detector:
    """Pencere pencere karar verir. RF olasılığı eşiği geçen sınıf iki ardışık pencerede görülürse alarm."""

    def __init__(self, bundle=None):
        self.b = bundle or joblib.load(MODEL)
        self.b["rf"].n_jobs = 1

    def proba(self, X):
        return self.b["rf"].predict_proba(np.atleast_2d(np.asarray(X, np.float32)))

    def rf_labels(self, X):
        # Her sınıfın kendi eşiği var; eşiğe oranı en yüksek olan sınıf seçilir.
        q = self.proba(X)[:, 1:] / self.b["thr"]
        k = q.argmax(1)
        return [LABELS[c + 1] if q[i, c] >= 1 else "normal" for i, c in enumerate(k)]

    def iso_flags(self, X):
        return self.b["iso"].score_samples(np.atleast_2d(np.asarray(X, np.float32))) < self.b["iso_thr"]

    def explain(self, f):
        """Tek pencere için ajanın kullandığı çıktı."""
        p = self.proba([[f[k] for k in FEATURES]])[0]
        x = [[f[k] for k in FEATURES]]
        return {"olasiliklar": {LABELS[i]: round(float(v), 3) for i, v in enumerate(p)},
                "etiket": self.rf_labels(x)[0], "anomali": bool(self.iso_flags(x)[0])}


def debounce(labels, n=2):
    """n ardışık aynı alarm görülünce doğrulanmış alarm."""
    out, run, prev = [], 0, "normal"
    for l in labels:
        run = run + 1 if l == prev and l != "normal" else 1
        prev = l
        out.append(l if l != "normal" and run >= n else "normal")
    return out


def latch(labels):
    """GPS alarmı kilitli kalır: sıçramadan sonra sahte konum kendi içinde tutarlı görünür, ama hâlâ sahtedir.
    Bir kez doğrulanınca uçuş boyunca ya da operatör kaldırana kadar sürer."""
    on, out = False, []
    for l in labels:
        on = on or l == "gps"
        out.append(l if l != "normal" or not on else "gps")
    return out


def hybrid(rule, rf):
    """Birleşik karar: kural bir şey diyorsa o (açıklanabilir), demiyorsa ML."""
    return [a if a != "normal" else b for a, b in zip(rule, rf)]


def train():
    from sklearn.ensemble import IsolationForest, RandomForestClassifier
    from sklearn.metrics import classification_report
    tr, va = dataset(*TRAIN), dataset(*VAL)
    X, y = to_xy(tr)
    Xv, yv = to_xy(va)
    rf = RandomForestClassifier(n_estimators=150, min_samples_leaf=4, max_depth=16, class_weight="balanced_subsample",
                                n_jobs=-1, random_state=0).fit(X, y)
    iso = IsolationForest(n_estimators=200, random_state=0, n_jobs=-1).fit(X[y == 0])
    n = Xv[yv == 0]
    # Eşikler yalnızca doğrulama uçuşlarından: saldırısız pencerelerin %99,9'u alarm vermesin
    thr = np.maximum(0.35, np.quantile(rf.predict_proba(n)[:, 1:], 0.999, axis=0) + 0.02)
    iso_thr = float(np.quantile(iso.score_samples(n), 0.002))
    b = dict(rf=rf, iso=iso, thr=thr, iso_thr=iso_thr, features=FEATURES, labels=LABELS)
    MODEL.parent.mkdir(exist_ok=True)
    joblib.dump(b, MODEL, compress=3)
    d = Detector(b)
    pred = [LABELS.index(l) for l in d.rf_labels(Xv)]
    print(f"eğitim {len(tr)} uçuş / {len(y)} pencere, doğrulama {len(va)} uçuş; RF eşikleri {dict(zip(LABELS[1:], thr.round(2)))}")
    print(classification_report(yv, pred, labels=range(len(LABELS)), target_names=LABELS, zero_division=0))
    for i in np.argsort(-rf.feature_importances_)[:8]:
        print(f"  {FEATURES[i]:18s} {rf.feature_importances_[i]:.3f}")


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    train()
