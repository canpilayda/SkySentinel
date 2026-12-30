"""Canlı yer istasyonu: uçuşu yürütür, alarm üretir, web ekranını ve ajan API'sini sunar.

  python -m skysentinel.station --senaryo gps_ani                    PC'deki uçuş koduyla
  python -m skysentinel.station --senaryo gps_ani --arac wokwi       Wokwi'deki ESP32 ile (rfc2217 :4000)

Ekran: http://127.0.0.1:8765   Anahtar yalnızca BU süreçtedir. Ajan (mcp_server.py) ayrı süreçtir ve
yalnızca sayısal veri okuyup öneri bırakabilir; komut, operatör PIN'iyle onaylanmadan gönderilmez.
"""
import argparse
import hmac
import json
import pathlib
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from . import protocol as P
from .ground import FEATURES, TR, GroundStation, rule_label
from .keys import EPOCH, load_key, load_pin
from .sim import Simulation
from .vehicle import connect

ROOT = pathlib.Path(__file__).resolve().parents[1]
HTML = pathlib.Path(__file__).with_name("ekran.html")
ALLOWED = ["SAFE_ON", "SAFE_OFF", "GPS_EXCLUDE", "GPS_INCLUDE", "PING", "BEACON_ON", "BEACON_OFF"]


def load_scenario(name):
    p = pathlib.Path(name)
    p = p if p.exists() else ROOT / "scenarios" / f"{name}.json"
    if not p.exists():
        raise SystemExit("Senaryo yok. Seçenekler: " + ", ".join(sorted(x.stem for x in (ROOT / "scenarios").glob("*.json"))))
    sc = json.loads(p.read_text(encoding="utf-8"))
    if sc.get("flight"):
        sc["flight"] = str(ROOT / sc["flight"])
    return sc


class Station:
    def __init__(self, scenario, vehicle="host", speed=1.0, key=None, pin=None, epoch_file=EPOCH, detector=True):
        self.lock = threading.RLock()
        self.pin = pin or load_pin()
        key = key or load_key()
        epoch_file and pathlib.Path(epoch_file).parent.mkdir(exist_ok=True)
        self.sim = Simulation(scenario, connect(vehicle), key, GroundStation(key, epoch_file))
        self.sim.on_eval = self._eval
        self.name, self.speed = scenario.get("ad", "senaryo"), speed
        self.det = None
        if detector:
            try:
                from .ml import Detector
                self.det = Detector()
            except (FileNotFoundError, ImportError):
                pass
        self.alarms, self.actions, self.series, self.last_ml = [], [], [], None
        self.prev, self.gps_latched, self.finished, self.fail_pin, self.error = "normal", False, False, 0, None
        self.log = []

    # ---- benzetim döngüsünden çağrılır (kilit altında)
    def _eval(self, sim, row):
        f, t = row["f"], row["t"]
        if f is None or not 0 <= row["tf"] or sim.g.tm.phase in (P.PAD, P.LANDED):
            return
        rule, why = rule_label(f)
        self.last_ml = self.det.explain(f) if self.det else None
        label, src = rule, "kural"
        if rule == "normal" and self.last_ml and self.last_ml["etiket"] != "normal":
            label, src, why = self.last_ml["etiket"], "ML", "model olağandışı örüntü buldu"
        if label != "normal" and label == self.prev:     # iki ardışık pencere
            open_ = next((a for a in self.alarms if a["tur"] == label and t - a["son_t"] < 10), None)
            if open_:
                open_["son_t"] = round(t, 1)
            else:
                self.alarms.append(dict(id=len(self.alarms) + 1, tur=label, ad=TR[label], kaynak=src, neden=why,
                                        t=round(t, 1), son_t=round(t, 1), irtifa_m=round(f["alt"]), evre=P.PHASES[int(f["phase"])]))
            self.gps_latched |= label == "gps"
        self.prev = label

    def loop(self):
        s = self.sim
        try:
            w0, t0, k = time.monotonic(), s.t, 0
            while not s.done:
                with self.lock:
                    s.step()
                    k += 1
                    if k % 5 == 0 and s.g.tm:
                        m = s.g.tm
                        self.series.append([round(s.t, 1), m.kf_alt_cm / 100, m.gps_alt_cm / 100 if m.flags & P.FL["GPS_FIX"] else None,
                                            m.kf_vz_cms / 100, m.rx_bad_10s])
                lag = (s.t - t0) / self.speed - (time.monotonic() - w0)
                time.sleep(max(0.0, lag) if lag > 0.001 else 0)
        except Exception as e:           # bağlantı koptu vb.: ekranda görünsün
            self.error = f"{type(e).__name__}: {e}"
        self.finished = True

    # ---- API
    def telemetry_row(self, t, m):
        return dict(t=round(t, 2), arac_ms=m.t_ms, evre=P.PHASES[m.phase], irtifa_m=round(m.kf_alt_cm / 100, 1),
                    baro_m=round(m.baro_alt_cm / 100, 1), dikey_hiz=round(m.kf_vz_cms / 100, 1),
                    ivme=round(m.acc_norm_cms2 / 100, 1), gps_irtifa_m=round(m.gps_alt_cm / 100, 1),
                    gps_enlem=m.gps_lat_e7 / 1e7, gps_boylam=m.gps_lon_e7 / 1e7, gps_hiz=round(m.gps_speed_cms / 100, 1),
                    imu_yatay_hiz=round((m.ins_ve_cms ** 2 + m.ins_vn_cms ** 2) ** .5 / 100, 1), uydu=m.gps_sats,
                    bayraklar=[n for n, b in P.FL.items() if m.flags & b])

    def window(self, seconds, max_rows=40):
        with self.lock:
            now = self.sim.t
            rows = [(t, m) for t, m in self.sim.g.hist if t >= now - seconds]
            step = max(1, len(rows) // max_rows)
            return [self.telemetry_row(t, m) for t, m in rows[::step]]

    def physics(self):
        with self.lock:
            f = self.sim.g.features(self.sim.t)
            if f is None:
                return {"durum": "telemetri yok"}
            lab, why = rule_label(f)
            return {"ozellikler": {k: round(float(f[k]), 2) for k in FEATURES}, "kural_etiketi": lab, "neden": why,
                    "aciklama": "alt_diff: GPS-barometre farkı (m); alt_diff_rel: beklenen sınıra oranı (~1 normal, >1.9 alarm); "
                                "hvel_diff_change: GPS/IMU yatay hız farkının 2 s'deki değişimi (m/s); pos_speed_gap: konum sıçraması (m/s)"}

    def state(self):
        with self.lock:
            s, g = self.sim, self.sim.g
            return dict(ad=self.name, t=round(s.t, 1), bitti=self.finished, hata=self.error,
                        tm=self.telemetry_row(g.tm_t, g.tm) if g.tm else None, baglanti=g.link_stats(s.t),
                        alarmlar=self.alarms[-20:], eylemler=self.actions[-20:], ml=self.last_ml,
                        gps_kilitli=self.gps_latched, sonuc=TR.get(self.prev), seri=self.series[-1500::3],
                        olaylar=[dict(t=round(e[0], 1), ad=e[1], arg=e[2]) for e in s.events if e[1] in
                                 ("PHASE", "PYRO_ON", "GPS_SUSPECT", "RESUMED", "LINK_ALARM")][-20:])

    def propose(self, command, reason):
        if command not in ALLOWED:
            return {"hata": f"izin verilmeyen komut. İzinliler: {ALLOWED}"}
        with self.lock:
            a = dict(id=len(self.actions) + 1, komut=command, gerekce=str(reason)[:500], durum="onay bekliyor", t=round(self.sim.t, 1))
            self.actions.append(a)
            return dict(a)

    def decide(self, aid, ok, pin):
        with self.lock:
            if self.fail_pin >= 5:
                return {"hata": "çok fazla hatalı PIN; yer istasyonunu yeniden başlat"}
            if not hmac.compare_digest(str(pin).encode(), self.pin.encode()):
                self.fail_pin += 1
                return {"hata": "PIN yanlış"}
            self.fail_pin = 0
            a = next((x for x in self.actions if x["id"] == aid and x["durum"] == "onay bekliyor"), None)
            if not a:
                return {"hata": "bekleyen öneri yok"}
            a["durum"] = "onaylandı" if ok else "reddedildi"
            a["onay_t"] = round(self.sim.t, 1)
            return dict(a)

    def send(self, aid):
        """Yalnızca operatörün onayladığı öneriyi, bir kez ve onaydan sonraki 60 s içinde gönderir."""
        with self.lock:
            a = next((x for x in self.actions if x["id"] == aid), None)
            if not a or a["durum"] != "onaylandı":
                return {"hata": "bu öneri operatör tarafından onaylanmadı", "durum": a and a["durum"]}
            if self.sim.t - a["onay_t"] > 60:
                a["durum"] = "onay süresi doldu"
                return {"hata": a["durum"]}
            if self.finished or self.sim.g.tm is None:
                return {"hata": "araçla bağlantı yok"}
            self.sim.send_command(a["komut"])
            a["durum"] = "gönderildi"
            a["sayac"] = self.sim.g.ctr
            return dict(a)


def make_handler(st):
    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def out(self, d, code=200, ctype="application/json; charset=utf-8"):
            b = d if isinstance(d, bytes) else json.dumps(d, ensure_ascii=False).encode()
            self.send_response(code)
            self.send_header("Content-Type", ctype)
            self.send_header("Content-Length", str(len(b)))
            self.send_header("Cache-Control", "no-store")
            self.end_headers()
            self.wfile.write(b)

        def local(self):
            # Başka bir web sitesinin tarayıcı üzerinden bu sunucuya istek atmasını engelle (DNS rebinding / CSRF)
            host = (self.headers.get("Host") or "").split(":")[0]
            org = self.headers.get("Origin")
            return host in ("127.0.0.1", "localhost") and (org is None or org.split("//")[-1].split(":")[0] in ("127.0.0.1", "localhost"))

        def do_GET(self):
            if not self.local():
                return self.out({"hata": "yalnızca yerel"}, 403)
            p, _, q = self.path.partition("?")
            if p == "/":
                return self.out(HTML.read_bytes(), ctype="text/html; charset=utf-8")
            if p == "/api/state":
                return self.out(st.state())
            if p == "/api/window":
                try:
                    s = min(12.0, max(0.5, float(q.partition("=")[2] or 5)))
                except ValueError:
                    s = 5.0
                return self.out(st.window(s))
            if p == "/api/physics":
                return self.out(st.physics())
            self.out({"hata": "yok"}, 404)

        def do_POST(self):
            if not self.local() or "application/json" not in (self.headers.get("Content-Type") or ""):
                return self.out({"hata": "yalnızca yerel JSON"}, 403)
            try:
                d = json.loads(self.rfile.read(min(10000, int(self.headers.get("Content-Length") or 0))) or b"{}")
                if self.path == "/api/propose":
                    return self.out(st.propose(d.get("komut"), d.get("gerekce", "")))
                if self.path == "/api/decide":
                    return self.out(st.decide(int(d["id"]), bool(d["onay"]), d.get("pin", "")))
                if self.path == "/api/send":
                    return self.out(st.send(int(d["id"])))
            except (ValueError, KeyError, TypeError) as e:
                return self.out({"hata": f"geçersiz istek: {e}"}, 400)
            self.out({"hata": "yok"}, 404)
    return H


def serve(st, port=8765):
    srv = ThreadingHTTPServer(("127.0.0.1", port), make_handler(st))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    return srv


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--senaryo", default="gps_ani")
    a.add_argument("--arac", default="host", help="host | wokwi | COM3 | /dev/ttyUSB0 | socket://...")
    a.add_argument("--hiz", type=float, default=1.0, help="benzetim hızı (yalnızca host)")
    a.add_argument("--port", type=int, default=8765)
    x = a.parse_args()
    st = Station(load_scenario(x.senaryo), x.arac, x.hiz if x.arac == "host" else 1.0)
    serve(st, x.port)
    print(f"Ekran: http://127.0.0.1:{x.port}   Operatör PIN'i: {st.pin}   Çıkış: Ctrl+C")
    threading.Thread(target=st.loop, daemon=True).start()
    try:
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
