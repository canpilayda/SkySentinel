"""Roket uçuş benzetimi: fizik + gürültülü sensörler.

Kapalı döngüdür: paraşüt ancak uçuş bilgisayarı ateşleme çıkışını açınca açılır.
Nokta kütle modeli (3 öteleme ekseni); burun bağıl rüzgâra yönelir. OpenRocket kadar ayrıntılı değildir,
OpenRocket CSV'si oynatmak için `CsvRocket` sınıfına bak.
Eksenler: x = doğu, y = kuzey, z = yukarı.
"""
import csv
import math
import random

G = 9.80665
DT = 0.02               # sensör periyodu, 50 Hz
LAT0, LON0 = 37.7203, 30.2908   # Burdur çevresi, temsilî fırlatma noktası
MSL0 = 950.0
M_LAT = 111_132.0


def _unit(v):
    n = math.sqrt(v[0] ** 2 + v[1] ** 2 + v[2] ** 2) or 1.0
    return (v[0] / n, v[1] / n, v[2] / n)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def _dot(a, b):
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _rot(v, axis, ang):
    """v'yi birim eksen etrafında döndür (Rodrigues)."""
    c, s = math.cos(ang), math.sin(ang)
    d, k = _dot(axis, v) * (1 - c), _cross(axis, v)
    return tuple(v[i] * c + k[i] * s + axis[i] * d for i in range(3))


class Rocket:
    """Gerçek (hatasız) durum. step() her çağrıda 20 ms ilerler."""

    def __init__(self, rng, pad_s=8.0, params=None):
        u = rng.uniform
        p = dict(dry=u(1.2, 1.9), prop=u(0.09, 0.16), thrust=u(65, 115), burn=u(1.5, 2.6), cd=u(0.45, 0.70),
                 area=0.0036, descent=u(6, 11), open_s=u(0.4, 1.0), wind=u(0, 8), wind_dir=u(0, 2 * math.pi),
                 gust=u(0.2, 1.5), rail_deg=u(0, 5), rail_az=u(0, 2 * math.pi), roll=u(-1.5, 1.5),
                 swing_deg=u(5, 20), swing_hz=u(0.3, 0.7), swing_az=u(0, math.pi))
        p.update(params or {})
        self.p, self.rng, self.pad_s = p, rng, pad_s
        self.t = 0.0
        self.pos, self.vel, self.acc = (0.0, 0.0, 0.0), (0.0, 0.0, 0.0), (0.0, 0.0, 0.0)
        r = math.radians(p["rail_deg"])
        self.bz = (math.sin(r) * math.cos(p["rail_az"]), math.sin(r) * math.sin(p["rail_az"]), math.cos(r))
        self.bx = _unit(_cross((0, 1, 0), self.bz))   # IMU'nun X ekseni doğuya bakar
        self.rail = self.bz
        self.gx = self.gy = 0.0
        self.deploy_t = self.apogee_t = self.launch_t = self.land_t = None
        self.apogee = 0.0
        self.omega = (0.0, 0.0, 0.0)
        # paraşüt alanı: istenen iniş hızından
        self.chute_k = p["dry"] * G / p["descent"] ** 2

    @property
    def landed(self):
        return self.land_t is not None

    def step(self, pyro):
        self.t += DT
        t, p = self.t, self.p
        if pyro and self.deploy_t is None and self.launch_t is not None:
            self.deploy_t = t
        n = 2
        h = DT / n
        v0 = self.vel
        for _ in range(n):
            self._sub(h)
        self.acc = tuple((self.vel[i] - v0[i]) / DT for i in range(3))
        self._attitude()
        if self.launch_t is not None and self.apogee_t is None and self.vel[2] < 0:
            self.apogee_t, self.apogee = t, self.pos[2]

    def _sub(self, h):
        p, t = self.p, self.t
        tb = t - self.pad_s
        if tb < 0 or self.landed:
            self.vel = (0.0, 0.0, 0.0)
            return
        if self.launch_t is None:
            self.launch_t = t
        burning = tb < p["burn"]
        m = p["dry"] + p["prop"] * max(0.0, 1 - tb / p["burn"])
        # rüzgâr: yükseldikçe artar, üstüne bağıntılı türbülans
        k = h / 1.5
        s = p["gust"] * math.sqrt(2 * k)
        self.gx += -self.gx * k + s * self.rng.gauss(0, 1)
        self.gy += -self.gy * k + s * self.rng.gauss(0, 1)
        w = p["wind"] * min(1.6, (max(self.pos[2], 2) / 50) ** 0.14)
        rel = (self.vel[0] - w * math.cos(p["wind_dir"]) - self.gx,
               self.vel[1] - w * math.sin(p["wind_dir"]) - self.gy, self.vel[2])
        sp = math.sqrt(_dot(rel, rel))
        rho = 1.225 * math.exp(-(self.pos[2] + MSL0) / 8500)
        kd = 0.5 * rho * p["cd"] * p["area"]
        if self.deploy_t is not None:
            kd += self.chute_k * min(1.0, max(0.0, (t - self.deploy_t) / p["open_s"])) ** 2
        a = [-kd * sp * rel[i] / m for i in range(3)]
        # Paraşüt açılırken sürükleme çok sert: adım başına hız değişimini bağıl hızla sınırla.
        lim = 1.0 / max(1.0, kd * sp * h / m * 2)
        a = [x * lim for x in a]
        a[2] -= G
        if burning:
            f = p["thrust"] * (1.35 if tb < 0.25 * p["burn"] else 0.88) * min(1, tb / 0.05 + 0.1) / m
            a = [a[i] + f * self.bz[i] for i in range(3)]
        if self.pos[2] < 1.5 and burning:       # rayda: yalnızca ray boyunca hareket
            al = max(0.0, _dot(a, self.rail))
            a = [al * self.rail[i] for i in range(3)]
        self.vel = tuple(self.vel[i] + a[i] * h for i in range(3))
        self.pos = tuple(self.pos[i] + self.vel[i] * h for i in range(3))
        self.rel = rel
        if self.pos[2] <= 0 and tb > 1:
            self.pos = (self.pos[0], self.pos[1], 0.0)
            self.vel = (0.0, 0.0, 0.0)
            self.land_t = t

    def _attitude(self):
        p, oz, ox = self.p, self.bz, self.bx
        if self.launch_t is None or self.landed:
            self.omega = (0.0, 0.0, 0.0)
            return
        if self.deploy_t is None:
            sp = math.sqrt(_dot(self.rel, self.rel))
            tgt, tau = (_unit(self.rel), 0.12 + 6.0 / (sp + 1)) if self.pos[2] > 1.5 and sp > 3 else (oz, 1.0)
            roll = p["roll"]
        else:
            a = math.radians(p["swing_deg"]) * math.sin(2 * math.pi * p["swing_hz"] * (self.t - self.deploy_t))
            tgt = (math.sin(a) * math.cos(p["swing_az"]), math.sin(a) * math.sin(p["swing_az"]), math.cos(a))
            tau, roll = 0.35, 0.3
        # burnu hedefe doğru döndür (en çok 8 rad/s)
        ax = _cross(oz, tgt)
        sn = math.sqrt(_dot(ax, ax))
        ang = math.atan2(sn, _dot(oz, tgt))
        axis = _unit(ax) if sn > 1e-6 else ox
        if ang > 3.1:
            axis = ox
        step = min(ang * (1 - math.exp(-DT / tau)), 8 * DT)
        self.bz = _unit(_rot(oz, axis, step))
        self.bx = _rot(_rot(ox, axis, step), self.bz, roll * DT)
        self.omega = tuple(axis[i] * step / DT + oz[i] * roll for i in range(3))


class CsvRocket:
    """OpenRocket'tan dışa aktarılan CSV'yi oynatır (açık döngü: paraşüt anı dosyadakidir).

    Gerekli sütunlar: Time, Altitude, Vertical velocity, Vertical acceleration; varsa Lateral distance /
    Lateral velocity. Birimler SI olmalı (OpenRocket dışa aktarma penceresinde ayarlanır).
    """
    landed = False

    def __init__(self, path, pad_s=8.0):
        names, rows = None, []
        with open(path, encoding="utf-8-sig") as f:
            for r in csv.reader(l.lstrip("# ") if l.startswith("# Time") else l for l in f):
                if not r or r[0].startswith("#"):
                    continue
                if names is None:
                    names = [c.strip().lower() for c in r]
                    continue
                try:
                    rows.append([float(c) if c.strip() not in ("", "NaN") else math.nan for c in r])
                except ValueError:
                    continue
        def col(*keys):
            for i, n in enumerate(names or []):
                if any(n.startswith(k) for k in keys):
                    return i
            return None
        ci = [col("time"), col("altitude"), col("vertical velocity"), col("vertical acceleration")]
        if None in ci or len(rows) < 10:
            raise ValueError("CSV'de Time, Altitude, Vertical velocity, Vertical acceleration sütunları bulunamadı")
        lat = col("lateral distance")
        lv = col("lateral velocity")
        self.rows = [[r[i] for i in ci] + [r[lat] if lat is not None else 0.0, r[lv] if lv is not None else 0.0]
                     for r in rows if not any(math.isnan(r[i]) for i in ci)]
        self.pad_s, self.t, self.i = pad_s, 0.0, 0
        self.pos = self.vel = self.acc = self.omega = (0.0, 0.0, 0.0)
        self.bz, self.bx = (0.0, 0.0, 1.0), (1.0, 0.0, 0.0)
        self.launch_t = self.deploy_t = self.land_t = None
        k = max(range(len(self.rows)), key=lambda j: self.rows[j][1])
        self.apogee, self.apogee_t = self.rows[k][1], None
        self._apo = pad_s + self.rows[k][0]

    def step(self, pyro):
        self.t += DT
        x = self.t - self.pad_s
        if pyro and self.deploy_t is None:
            self.deploy_t = self.t
        if x < 0:
            return
        self.launch_t = self.launch_t or self.t
        if self.t >= self._apo:
            self.apogee_t = self._apo
        while self.i < len(self.rows) - 2 and self.rows[self.i + 1][0] < x:
            self.i += 1
        a, b = self.rows[self.i], self.rows[self.i + 1]
        k = min(1.0, max(0.0, (x - a[0]) / max(1e-6, b[0] - a[0])))
        v = [a[j] + k * (b[j] - a[j]) for j in range(6)]
        if x > self.rows[-1][0]:
            v = [x, 0, 0, 0, v[4], 0]
            self.landed, self.land_t = True, self.land_t or self.t
        self.pos, self.vel, self.acc = (v[4], 0.0, v[1]), (v[5], 0.0, v[2]), (0.0, 0.0, v[3])


class Sensors:
    """Gerçek durumdan MPU6050, barometre ve NEO-6M çıktısı üretir (gürültü, sapma, doyma, gecikme)."""

    def __init__(self, rng):
        g, u = rng.gauss, rng.uniform
        self.rng = rng
        self.ab = [g(0, 0.15) for _ in range(3)]
        self.asc = [1 + g(0, 0.008) for _ in range(3)]
        self.gb = [g(0, 0.02) for _ in range(3)]
        self.gsc = [1 + g(0, 0.01) for _ in range(3)]
        self.gdrift = [0.0] * 3
        self.p0 = u(89000, 92000)                  # ~950 m rakım
        self.tscale = 1 + u(-0.06, 0.06)           # hava 15 °C'den farklı: irtifa ölçek hatası
        self.dyn = u(-3e-4, 3e-4)                  # hıza bağlı basınç hatası, m/(m/s)²
        # GPS
        self.lat_s = u(0.12, 0.25)
        self.err = [g(0, 2), g(0, 2), g(0, 4)]
        self.hist = []
        self.next_gps = 0.0
        self.lost_until = 0.0
        self.k = 0

    def imu_baro(self, r):
        g = self.rng.gauss
        by = _cross(r.bz, r.bx)
        f = (r.acc[0], r.acc[1], r.acc[2] + G)
        vib = 2.5 if r.launch_t is not None and r.acc[2] > 20 else 0.08
        acc, gyr = [], []
        for i, ax in enumerate((r.bx, by, r.bz)):
            a = _dot(f, ax) * self.asc[i] + self.ab[i] + g(0, vib)
            self.gdrift[i] += g(0, 0.00002)
            w = _dot(r.omega, ax) * self.gsc[i] + self.gb[i] + self.gdrift[i] + g(0, 0.004)
            acc.append(max(-32768, min(32767, round(a / G * 2048))))
            gyr.append(max(-32768, min(32767, round(math.degrees(w) * 32.8))))
        v2 = _dot(r.vel, r.vel)
        h = r.pos[2] * self.tscale + self.dyn * v2
        press = self.p0 * (1 - h / 44330) ** 5.2549 + g(0, 4)
        return acc, gyr, max(0, round(press)), 2000

    def gps(self, r):
        """5 Hz. Ölçüm zamanı değilse None; konum yoksa {'valid': False}."""
        t = r.t
        self.hist.append((t, r.pos, r.vel))
        if len(self.hist) > 20:
            self.hist.pop(0)
        am = math.sqrt(_dot(r.acc, r.acc))
        if am > 4 * G:                             # NEO-6M dinamik sınırı 4 g
            self.lost_until = t + self.rng.uniform(0.4, 1.5)
        if t + 1e-9 < self.next_gps:
            return None
        self.next_gps += 0.2
        g = self.rng.gauss
        if self.rng.random() < 0.0004:             # saldırısız kısa kopma
            self.lost_until = max(self.lost_until, t + self.rng.uniform(0.4, 2))
        for i, s in enumerate((2, 2, 4)):
            k = 0.2 / 40
            self.err[i] += -self.err[i] * k + s * math.sqrt(2 * k) * g(0, 1)
        if t < self.lost_until:
            return {"valid": False}
        tt = t - self.lat_s
        _, pos, vel = min(self.hist, key=lambda x: abs(x[0] - tt))
        ve, vn = vel[0] + g(0, 0.2), vel[1] + g(0, 0.2)
        return {"valid": True, "e": pos[0] + self.err[0] + g(0, 0.3), "n": pos[1] + self.err[1] + g(0, 0.3),
                "alt": pos[2] + MSL0 + self.err[2] + g(0, 0.5), "ve": ve, "vn": vn, "sats": 8 + int(self.rng.random() * 3)}


def _nmea(body):
    c = 0
    for ch in body.encode():
        c ^= ch
    return f"${body}*{c:02X}\r\n".encode()


def to_latlon(e, n):
    return LAT0 + n / M_LAT, LON0 + e / (M_LAT * math.cos(math.radians(LAT0)))


def nmea(fix, t):
    """GPS ölçümünü gerçek modüllerin gönderdiği RMC ve GGA cümlelerine çevirir."""
    s = 36000 + t
    hms = f"{int(s // 3600) % 24:02d}{int(s // 60) % 60:02d}{s % 60:05.2f}"
    if not fix["valid"]:
        return [_nmea(f"GPRMC,{hms},V,,,,,,,291226,,,N"), _nmea(f"GPGGA,{hms},,,,,0,00,99.9,,M,,M,,")]
    lat, lon = to_latlon(fix["e"], fix["n"])
    def dm(v, w):
        d = int(abs(v))
        return f"{d:0{w}d}{(abs(v) - d) * 60:08.5f}"
    la, lo = f"{dm(lat, 2)},{'N' if lat >= 0 else 'S'}", f"{dm(lon, 3)},{'E' if lon >= 0 else 'W'}"
    kn = math.hypot(fix["ve"], fix["vn"]) / 0.514444
    crs = math.degrees(math.atan2(fix["ve"], fix["vn"])) % 360
    return [_nmea(f"GPRMC,{hms},A,{la},{lo},{kn:.2f},{crs:.2f},291226,,,A"),
            _nmea(f"GPGGA,{hms},{la},{lo},1,{fix['sats']:02d},0.9,{fix['alt']:.1f},M,36.0,M,,")]
