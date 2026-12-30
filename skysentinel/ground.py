"""Yer istasyonu çekirdeği: paket doğrulama, istatistik, özellik çıkarımı ve kurallı alarmlar.

Yalnızca telsizden gelen paketleri görür; benzetimin gerçek durumunu ya da saldırı etiketini görmez.
"""
import json
import math
import pathlib
from collections import deque

from . import protocol as P

LABELS = ["normal", "gps", "dos", "replay", "forged", "tamper"]
TR = {"normal": "Normal", "gps": "GPS sahteciliği", "dos": "Karıştırma / DoS", "replay": "Replay (tekrar)",
      "forged": "Sahte komut", "tamper": "Veri bozma"}
FEATURES = ["alt_diff", "alt_diff_rel", "alt_diff_1s", "alt_diff_trend", "hvel_diff", "hvel_diff_change", "pos_speed_gap",
            "gps_acc_h", "gps_valid", "loss", "bad_tag", "rx_bad", "rx_replay", "rx_expired", "tf", "phase", "vz", "alt",
            "acc", "vehicle_suspect"]
M_LAT = 111_132.0


class CounterFile:
    """Yer tarafının açılış numarası. Program her başladığında artar ve diske yazılır (nonce tekrarı olmaz)."""

    def __init__(self, path=None):
        self.path = pathlib.Path(path) if path else None

    def next(self):
        if not self.path:
            return 1
        n = json.loads(self.path.read_text())["epoch"] + 1 if self.path.exists() else 1
        if n > 0xFFFF:
            raise RuntimeError("açılış numarası tükendi, yeni anahtar üret")
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(json.dumps({"epoch": n}))
        tmp.replace(self.path)
        return n


class GroundStation:
    WINDOW = 2.0

    def __init__(self, master_key, counter_file=None, ttl_ms=1500):
        self.k_down = P.derive_key(master_key, P.DOWN)
        self.k_up = P.derive_key(master_key, P.UP)
        self.epoch, self.ctr, self.ttl = CounterFile(counter_file).next(), 0, ttl_ms
        self.last = (0, 0)              # son kabul edilen (açılış, sayaç)
        self.tm = None
        self.tm_t = None
        self.stats = dict(ok=0, bad=0, replay=0, lost=0, reboots=0, cmd_sent=0)
        self.rx = deque()               # (t, tür) son pencere
        self.hist = deque()             # (t, tm) ~12 s
        self.launch_ms = None
        self.t0 = None

    # ---- telemetri
    def receive(self, t, pkt):
        """Doğrulanan telemetriyi döndürür; reddedilirse None."""
        if self.t0 is None:
            self.t0 = t
        r = P.open_packet(self.k_down, P.DOWN, P.FT_TELEMETRY, P.TM_LEN, pkt)
        if r is None:
            self.stats["bad"] += 1
            self.rx.append((t, "bad", 1))
            return None
        epoch, ctr, pt = r
        if (epoch, ctr) <= self.last:
            self.stats["replay"] += 1
            self.rx.append((t, "replay", 1))
            return None
        if self.tm is None:
            lost = 0
        elif epoch != self.last[0]:
            self.stats["reboots"] += 1
            lost = ctr - 1
        else:
            lost = ctr - self.last[1] - 1
        self.stats["lost"] += lost
        self.stats["ok"] += 1
        self.last = (epoch, ctr)
        self.rx.append((t, "ok", 1))
        self.tm, self.tm_t = P.Telemetry._make(P.TELEMETRY.unpack(pt)), t
        if self.tm.phase == P.PAD:
            self.launch_ms = None
        elif self.launch_ms is None:
            self.launch_ms = self.tm.t_ms
        self.hist.append((t, self.tm))
        while self.hist and self.hist[0][0] < t - 12:
            self.hist.popleft()
        return self.tm

    # ---- komut
    def command(self, t, name, arg=0):
        """Doğrulama etiketli komut paketi. Araç saati bilinmiyorsa komut üretilemez."""
        if self.tm is None:
            raise RuntimeError("telemetri yok: araç saati bilinmeden komut gönderilemez")
        self.ctr += 1
        self.stats["cmd_sent"] += 1
        now = self.tm.t_ms + int((t - self.tm_t) * 1000)
        body = P.COMMAND.pack(P.COMMANDS[name], self.last[0], now + self.ttl, arg)
        return P.seal(self.k_up, P.UP, P.FT_COMMAND, self.epoch, self.ctr, body)

    # ---- özellikler
    def _at(self, t):
        """t anına en yakın eski kayıt."""
        best = None
        for x in self.hist:
            if x[0] <= t:
                best = x
            else:
                break
        return best

    @staticmethod
    def _gps_vel(m):
        s, c = m.gps_speed_cms / 100, math.radians(m.gps_course_cdeg / 100)
        return s * math.sin(c), s * math.cos(c)

    def features(self, t):
        """Son saniyelerin özeti; henüz telemetri yoksa None."""
        while self.rx and self.rx[0][0] < t - self.WINDOW:
            self.rx.popleft()
        if self.tm is None:
            return None
        m = self.tm
        n_ok = sum(1 for x in self.rx if x[1] == "ok")
        n_bad = sum(1 for x in self.rx if x[1] == "bad")
        span = min(self.WINDOW, max(0.5, t - self.t0))
        loss = max(0.0, 1 - (n_ok + n_bad) / (span * 10))
        f = dict.fromkeys(FEATURES, 0.0)
        old2, old1, old8 = self._at(t - 2), self._at(t - 1), self._at(t - 8)
        fresh = bool(m.flags & P.FL["GPS_FIX"]) and m.phase not in (P.PAD, P.LANDED)
        alt, vz = m.kf_alt_cm / 100, m.kf_vz_cms / 100
        tf = (m.t_ms - self.launch_ms) / 1000 if self.launch_ms is not None else 0.0
        f.update(gps_valid=float(fresh), loss=loss, bad_tag=n_bad, tf=tf, phase=m.phase, vz=vz, alt=alt,
                 acc=m.acc_norm_cms2 / 100, vehicle_suspect=float(bool(m.flags & P.FL["GPS_SUSPECT"])))
        if old2 and old2[1].rx_bad <= m.rx_bad:   # yeniden başlatmada sayaçlar sıfırlanır
            o = old2[1]
            f.update(rx_bad=m.rx_bad - o.rx_bad, rx_replay=max(0, m.rx_replay - o.rx_replay),
                     rx_expired=max(0, m.rx_expired - o.rx_expired))
        if fresh and not m.flags & P.FL["BARO_FAIL"]:
            d = (m.gps_alt_cm - m.kf_alt_cm) / 100
            f["alt_diff"] = abs(d)
            f["alt_diff_rel"] = abs(d) / (10 + 0.06 * abs(alt) + 0.25 * abs(vz))
            for key, o in (("alt_diff_1s", old1), ("alt_diff_trend", old8)):
                if o and o[1].flags & P.FL["GPS_FIX"] and o[1].phase not in (P.PAD, P.LANDED):
                    dt = max(0.3, (m.t_ms - o[1].t_ms) / 1000)
                    if dt < 12:
                        f[key] = abs(d - (o[1].gps_alt_cm - o[1].kf_alt_cm) / 100) / dt
        if fresh:
            ge, gn = self._gps_vel(m)
            ins = not m.flags & (P.FL["IMU_FAIL"] | P.FL["RESUMED"])
            if ins and tf < 20:   # IMU yatay hızı zamanla sapar, sonrasında kullanma
                de, dn = ge - m.ins_ve_cms / 100, gn - m.ins_vn_cms / 100
                f["hvel_diff"] = math.hypot(de, dn)
                if old2 and old2[1].flags & P.FL["GPS_FIX"]:
                    o = old2[1]
                    oe, on = self._gps_vel(o)
                    f["hvel_diff_change"] = math.hypot(de - (oe - o.ins_ve_cms / 100), dn - (on - o.ins_vn_cms / 100))
            if old1 and old1[1].flags & P.FL["GPS_FIX"] and old1[1].phase != P.PAD:
                o = old1[1]
                dt = max(0.3, (m.t_ms - o.t_ms) / 1000)
                if dt < 3:
                    cl = math.cos(math.radians(m.gps_lat_e7 / 1e7))
                    pe = (m.gps_lon_e7 - o.gps_lon_e7) / 1e7 * M_LAT * cl / dt
                    pn = (m.gps_lat_e7 - o.gps_lat_e7) / 1e7 * M_LAT / dt
                    oe, on = self._gps_vel(o)
                    f["pos_speed_gap"] = math.hypot(pe - (ge + oe) / 2, pn - (gn + on) / 2)
                    f["gps_acc_h"] = math.hypot(ge - oe, gn - on) / dt
        return f

    def link_stats(self, t):
        f = self.features(t) or {}
        m = self.tm
        return {**self.stats, "son_2s_kayip_orani": round(f.get("loss", 1.0), 2),
                "arac_gecersiz_paket": m.rx_bad if m else None, "arac_replay": m.rx_replay if m else None,
                "arac_suresi_gecmis": m.rx_expired if m else None,
                "arac_son10s_gecersiz": m.rx_bad_10s if m else None,
                "son_telemetri_yasi_s": round(t - self.tm_t, 1) if m else None}


# Eşikler saldırısız uçuşlardaki en büyük değerlere göre seçildi (experiments.py bunu denetler).
RULES = dict(alt_diff_rel=1.9, alt_diff_1s=18.0, hvel_diff_change=12.0, pos_speed_gap=7.0, loss=0.45, flood=10)


def rule_label(f, r=RULES):
    """Kurallı sınıflandırma: açıklanabilir referans yöntem. Alarm nedeniyle birlikte döner."""
    if f is None:
        return "normal", ""
    if f["rx_bad"] >= r["flood"]:
        return "dos", f"araç 2 saniyede {f['rx_bad']:.0f} geçersiz paket aldı"
    if f["bad_tag"] > 0:
        return "tamper", f"son 2 saniyede {f['bad_tag']:.0f} telemetri paketinin etiketi tutmadı"
    if f["loss"] >= r["loss"]:
        return "dos", f"paket kaybı %{100 * f['loss']:.0f}"
    if f["rx_replay"] + f["rx_expired"] > 0:
        return "replay", "araç eski sayaçlı veya süresi geçmiş komut reddetti"
    if f["rx_bad"] > 0:
        return "forged", "araç etiketi tutmayan komut reddetti"
    if f["gps_valid"]:
        for k, why in (("alt_diff_rel", "GPS ile barometre irtifası uyuşmuyor"),
                       ("alt_diff_1s", "GPS irtifası barometreden farklı hızla değişiyor"),
                       ("hvel_diff_change", "GPS yatay hızı IMU ile uyuşmuyor"),
                       ("pos_speed_gap", "GPS konumu, bildirdiği hızla açıklanamayacak kadar sıçradı")):
            if f[k] > r[k]:
                return "gps", f"{why} ({f['alt_diff']:.0f} m fark)" if k == "alt_diff_rel" else why
        if f["vehicle_suspect"]:
            return "gps", "roketin kendi GPS denetimi şüpheli dedi"
    return "normal", ""
