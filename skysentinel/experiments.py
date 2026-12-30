"""H1-H6 deneyleri. Çıktı: sonuclar/*.json   Kullanım: python -m skysentinel.experiments [h2 h3 h6 ...]"""
import json
import math
import pathlib
import random
import sys
from collections import Counter, defaultdict
from concurrent.futures import ProcessPoolExecutor

import numpy as np

from . import protocol as P
from .ml import Detector, debounce, flights, hybrid, latch
from .sim import KEY, Simulation

OUT = pathlib.Path(__file__).resolve().parents[1] / "sonuclar"
TEST = 700_000          # eğitim, doğrulama ve geliştirme sırasında hiç bakılmayan tohumlar


def save(name, d):
    OUT.mkdir(exist_ok=True)
    (OUT / f"{name}.json").write_text(json.dumps(d, ensure_ascii=False, indent=1))
    print(name, json.dumps(d, ensure_ascii=False, indent=1))


def wilson(k, n, z=1.96):
    if not n:
        return [0, 1]
    p, d = k / n, 1 + z * z / n
    c, h = (p + z * z / (2 * n)) / d, z * math.sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
    return [round(max(0, c - h), 3), round(min(1, c + h), 3)]


def pmap(f, xs, chunk=4):
    with ProcessPoolExecutor() as ex:
        return list(ex.map(f, xs, chunksize=chunk))


# ------------------------------------------------------------------ H2: kriptografik koruma
def _h2_flight(a):
    seed, atk = a
    s = Simulation({"seed": TEST + 10_000 + seed, "attacks": [atk]})
    s.run()
    genuine = s.g.stats["cmd_sent"]
    m = s.g.tm
    r = dict(type=atk["type"], sent=s.attacks[0].sent, accepted_attack=max(0, m.rx_ok - genuine),
             rx_ok=m.rx_ok, genuine=genuine, rejected=m.rx_bad + m.rx_replay + m.rx_expired, ground_bad=s.g.stats["bad"])
    s.v.close()
    return r


def _h2_fuzz(seed):
    """Uçuş dışı: aracın komut kapısına doğrudan bozuk paket yağdırır; hiçbiri kabul edilmemeli."""
    from .ground import GroundStation
    from .vehicle import HostVehicle
    r = random.Random(seed)
    v, g = HostVehicle(), GroundStation(KEY)
    v.feed(P.frame(P.FT_KEY, KEY))
    t, n, ok0 = 0.0, 0, 0
    kinds = Counter()
    accepted = 0

    def tick():
        nonlocal t, accepted
        t += 0.02
        v.feed(P.frame(P.FT_SENSOR, P.SENSOR.pack(round(t * 1000), r.randint(-9, 9), r.randint(-9, 9), 2048 + r.randint(-9, 9),
                                                  *[r.randint(-9, 9) for _ in range(3)], 90000 + r.randint(-9, 9), 2000)))
        for ft, d in v.read():
            if ft == P.FT_TELEMETRY:
                g.receive(t, d)
            elif ft == P.FT_EVENT and P.EVENT.unpack(d)[1] == 8:
                accepted += 1
    for _ in range(20):
        tick()
    sent_ok = 0
    old = []
    for i in range(2500):
        base = g.command(t, r.choice(list(P.COMMANDS)))
        k = r.choice(["bit", "multi", "random", "trunc", "wrongkey", "replay", "header"])
        b = bytearray(base)
        if k == "bit":
            b[r.randrange(len(b))] ^= 1 << r.randrange(8)
        elif k == "multi":
            for _ in range(r.randint(2, 10)):
                b[r.randrange(len(b))] ^= r.randint(1, 255)
            if bytes(b) == base:
                b[0] ^= 1
        elif k == "random":
            b = bytearray(r.randbytes(len(b)))
        elif k == "trunc":
            b = b[:r.randrange(len(b))]
        elif k == "wrongkey":
            b = bytearray(P.seal(r.randbytes(16), P.UP, P.FT_COMMAND, g.epoch, g.ctr, bytes(9)))
        elif k == "header":
            b[1 + r.randrange(6)] = (b[1] + 1 + r.randrange(254)) & 255 if False else b[1 + r.randrange(6)] ^ r.randint(1, 255)
            if bytes(b) == base:
                b[3] ^= 1
        elif k == "replay":
            if not old:
                v.feed(P.frame(P.FT_COMMAND, base))
                sent_ok += 1
                old.append(base)
                tick()
            b = bytearray(r.choice(old))
        kinds[k] += 1
        n += 1
        v.feed(P.frame(P.FT_COMMAND, bytes(b)))
        if i % 5 == 0:
            tick()
    tick()
    v.close()
    return n, accepted - sent_ok, dict(kinds)


def h2():
    fz = pmap(_h2_fuzz, range(40), 2)
    kinds = sum((Counter(k) for _, _, k in fz), Counter())
    fl = pmap(_h2_flight, [(i, {"type": t, "start_s": 1.0}) for t in ("replay", "delay", "forge", "tamper") for i in range(100)])
    by = defaultdict(lambda: Counter())
    for r in fl:
        by[r["type"]].update({k: r[k] for k in ("sent", "accepted_attack", "rejected", "ground_bad")}, flights=1)
    save("h2", {"kurcalama_paketi": sum(n for n, _, _ in fz), "kabul_edilen": sum(a for _, a, _ in fz),
                "turler": dict(kinds), "ucus_ici": {k: dict(v) for k, v in by.items()}})


# ------------------------------------------------------------------ H3/H4: tespit
def test_scenarios(n=100):
    r = random.Random(11)
    S = [("temiz", [])] * (3 * n)
    def gps(name, k, **f):
        for _ in range(k):
            S.append((name, [dict(type="gps_spoof", start_s=round(r.uniform(1, 25), 1), **{a: b() for a, b in f.items()})]))
    U = lambda a, b: lambda: round(r.uniform(a, b), 1)
    C = lambda x: lambda: x
    gps("ani irtifa", n, mode=C("jump_alt"), size=U(30, 300))
    gps("yavaş irtifa 1-3 m/s", n, mode=C("slow_alt"), rate=U(1, 3))
    gps("yavaş irtifa 3-12 m/s", n, mode=C("slow_alt"), rate=U(3, 12))
    gps("ani yatay", n, mode=C("jump_h"), size=U(30, 300))
    gps("yavaş yatay 2-6 m/s", n, mode=C("slow_h"), rate=U(2, 6))
    gps("yavaş yatay 6-20 m/s", n, mode=C("slow_h"), rate=U(6, 20))
    gps("GÖRÜLMEMİŞ: donmuş konum", n, mode=C("freeze"))
    gps("GÖRÜLMEMİŞ: gecikmeli sinyal", n, mode=C("meacon"), delay=U(2, 8))
    for name, ty, extra in (("karıştırma", "jam", {"drop": U(0.5, 1)}), ("çöp paket seli", "flood", {"pps": U(15, 150)}),
                            ("replay", "replay", {}), ("geciktirme", "delay", {}), ("sahte komut", "forge", {}),
                            ("veri bozma", "tamper", {"rate": U(0.1, 0.8)})):
        for _ in range(n // 2):
            S.append((name, [dict(type=ty, start_s=round(r.uniform(1, 25), 1), duration_s=20, **{a: b() for a, b in extra.items()})]))
    return S


TRUE = {"karıştırma": "dos", "çöp paket seli": "dos", "replay": "replay", "geciktirme": "replay", "sahte komut": "forged",
        "veri bozma": "tamper", "temiz": "normal"}


def h3():
    S = test_scenarios()
    fl = flights([{"seed": TEST + i, "attacks": a} for i, (_, a) in enumerate(S)])
    d = Detector()
    allX = np.array([row[3] for _, rows in fl for row in rows], np.float32)
    d.b["rf"].n_jobs = -1
    rf_all, iso_all = d.rf_labels(allX), d.iso_flags(allX)
    res, hours, pos = {}, 0.0, 0
    M = ["kural", "isolation_forest", "random_forest", "birlesik"]
    ev = {m: defaultdict(list) for m in M}          # ad -> [(bulundu, gecikme, erken/yanlış alarm)]
    fa, win = Counter(), {m: Counter() for m in M}
    clean_fl = 0
    for (name, atk), (_, rows) in zip(S, fl):
        n = len(rows)
        rf, iso = rf_all[pos:pos + n], iso_all[pos:pos + n]
        pos += n
        rule = [r[4] for r in rows]
        true = TRUE.get(name, "gps")
        seq = {"kural": debounce(rule), "random_forest": debounce(rf), "birlesik": debounce(hybrid(rule, rf)),
               "isolation_forest": debounce([true if x and true != "normal" else "gps" if x else "normal" for x in iso])}
        if name == "temiz":
            clean_fl += 1
            hours += (rows[-1][1]) / 3600
        st = atk[0]["start_s"] if atk else 1e9
        landed_before = not rows or rows[-1][1] < st + 1
        for m in M:
            lab = latch(seq[m])
            first = {}
            prev = "normal"
            for r, l in zip(rows, lab):
                if l != "normal" and l != prev:
                    first.setdefault(l, r[1])
                    if name == "temiz":
                        fa[m] += 1
                prev = l
            if name != "temiz" and not landed_before:
                t = first.get(true)
                early = any(x < st for x in first.values())
                ok = t is not None and t >= st
                ev[m][name].append((ok, t - st if ok else None, early or any(k != true for k in first)))
            gps_alarm = "gps" in first
            if true == "gps":
                if not landed_before:
                    win[m]["tp" if gps_alarm else "fn"] += 1
            elif gps_alarm:
                win[m]["fp"] += 1
    for m in M:
        t = {}
        for name, L in ev[m].items():
            k = sum(x[0] for x in L)
            de = [x[1] for x in L if x[0]]
            t[name] = dict(n=len(L), bulunan=k, oran=round(k / len(L), 3), guven95=wilson(k, len(L)),
                           gecikme_medyan_s=round(float(np.median(de)), 2) if de else None,
                           gecikme_p95_s=round(float(np.percentile(de, 95)), 2) if de else None,
                           ilk5s_orani=round(sum(x <= 5 for x in de) / len(L), 3), yanlis_tur=sum(x[2] for x in L))
        c = win[m]
        p, r = c["tp"] / max(1, c["tp"] + c["fp"]), c["tp"] / max(1, c["tp"] + c["fn"])
        seen = [x for n_, L in ev[m].items() if TRUE.get(n_, "gps") == "gps" and "GÖR" not in n_ for x in L]
        rs = sum(x[0] for x in seen) / len(seen)
        res[m] = dict(gps_kesinlik=round(p, 3), gps_duyarlilik=round(r, 3), gps_F1=round(2 * p * r / max(1e-9, p + r), 3),
                      gps_F1_gorulen_turler=round(2 * p * rs / max(1e-9, p + rs), 3),
                      yanlis_alarm_temiz_ucus=fa[m], temiz_ucus=clean_fl, temiz_ucus_saati=round(hours, 2),
                      yanlis_alarm_saat_basina=round(fa[m] / hours, 2), senaryolar=t)
    save("h3_h4", res)


# ------------------------------------------------------------------ H6: paraşüt
FAULTS = {
    "saldırısız": {}, "sahte GPS (ani irtifa)": {"attacks": [{"type": "gps_spoof", "mode": "jump_alt", "size": 300, "start_s": 2}]},
    "sahte GPS (donmuş)": {"attacks": [{"type": "gps_spoof", "mode": "freeze", "start_s": 1}]},
    "tam karıştırma": {"attacks": [{"type": "jam", "drop": 1.0, "start_s": 0.5}]},
    "çöp paket seli": {"attacks": [{"type": "flood", "pps": 250, "start_s": 0.5}]},
    "sahte komut": {"attacks": [{"type": "forge", "start_s": 0.5}]}, "replay": {"attacks": [{"type": "replay", "start_s": 0.5}]},
    "veri bozma": {"attacks": [{"type": "tamper", "rate": 1.0, "start_s": 0.5}]},
    "hepsi birden": {"attacks": [{"type": "gps_spoof", "mode": "jump_alt", "size": 300, "start_s": 2}, {"type": "flood", "pps": 150, "start_s": 1},
                                 {"type": "tamper", "rate": 0.5, "start_s": 1}, {"type": "replay", "start_s": 1}]},
    "ARIZA: şifreleme/telsiz çöktü": {"faults": [{"type": "link_dead", "at": 1}]},
    "ARIZA: uçuşta yeniden başlama": {"faults": [{"type": "reboot", "at": 4}]},
    "ARIZA: IMU dondu": {"faults": [{"type": "imu", "at": 3}]},
    "ARIZA: barometre öldü": {"faults": [{"type": "baro", "at": 3}]},
    "ARIZA: IMU + barometre öldü": {"faults": [{"type": "imu", "at": 3}, {"type": "baro", "at": 3}]},
}


def _h6(a):
    name, seed = a
    s = Simulation({"seed": TEST + 20_000 + seed, **FAULTS[name]}).run()
    r = s.rocket
    out = (name, None if r.deploy_t is None else round(r.deploy_t - r.apogee_t, 3) if r.apogee_t else -99.0,
           sum(e[1] == "PYRO_ON" for e in s.events), r.deploy_t is not None and r.land_t is not None and r.deploy_t < r.land_t)
    s.v.close()
    return out


def h6(n=100, limit=1.0):
    R = defaultdict(list)
    for name, e, fires, ok in pmap(_h6, [(k, i) for k in FAULTS for i in range(n)], 10):
        R[name].append((e, fires, ok))
    out = {}
    for k, L in R.items():
        e = [x[0] for x in L if x[0] is not None]
        good = sum(x[0] is not None and abs(x[0]) <= limit for x in L)
        out[k] = dict(ucus=len(L), acildi=sum(x[2] for x in L), sinir_icinde=good, guven95=wilson(good, len(L)),
                      hata_medyan_s=round(float(np.median(e)), 2), hata_en_erken_s=min(e), hata_en_gec_s=max(e))
    save("h6", {"sinir_s": limit, "senaryolar": out})


# ------------------------------------------------------------------ kilit deneyi: önerideki tasarım neden değişti
def _lock(a):
    lock, seed = a
    s = Simulation({"seed": TEST + 30_000 + seed, "attacks": [{"type": "flood", "pps": 20, "start_s": 1}]})
    s.v.lockout(lock)
    before = None
    while not s.done:
        s.step()
        if before is None and s.rocket.launch_t and s.t > s.rocket.launch_t + 2:
            before = (s.g.stats["cmd_sent"], s.g.tm.rx_ok)
    r = (s.g.stats["cmd_sent"] - before[0], s.g.tm.rx_ok - before[1])
    s.v.close()
    return lock, *r


def lock():
    c = Counter()
    for l, sent, ok in pmap(_lock, [(l, i) for l in (0, 1) for i in range(50)]):
        c[l, "sent"] += sent
        c[l, "ok"] += ok
    save("kilit", {"kilitli_tasarim": {"operator_komutu": c[1, "sent"], "ulasan": c[1, "ok"], "oran": round(c[1, "ok"] / c[1, "sent"], 3)},
                   "kilitsiz_tasarim": {"operator_komutu": c[0, "sent"], "ulasan": c[0, "ok"], "oran": round(c[0, "ok"] / c[0, "sent"], 3)}})


ALL = {"h2": h2, "h3": h3, "h6": h6, "kilit": lock}
if __name__ == "__main__":
    for k in sys.argv[1:] or ALL:
        ALL[k]()
