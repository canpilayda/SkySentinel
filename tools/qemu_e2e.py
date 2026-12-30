"""Derlenmiş ESP32 firmware'ini QEMU'da gerçek zamanlı uçurur ve sonucu denetler.
  python tools/qemu_e2e.py <qemu-system-xtensa> <hil klasörü> <linkhang klasörü>"""
import json, pathlib, shutil, socket, subprocess, sys, tempfile, time
from concurrent.futures import ThreadPoolExecutor
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from skysentinel import protocol as P
from skysentinel.sim import Simulation
from skysentinel.vehicle import SerialVehicle

QEMU, HIL, HANG = sys.argv[1:4]
CASES = {
    "saldirisiz": {}, "gps_ani": {"attacks": [{"type": "gps_spoof", "mode": "jump_alt", "size": 200, "start_s": 4}]},
    "cop_sel": {"attacks": [{"type": "flood", "pps": 60, "start_s": 2, "duration_s": 15}]},
    "sahte_ve_replay": {"attacks": [{"type": "forge", "start_s": 1}, {"type": "replay", "start_s": 1}]},
    "guc_kesintisi": {}, "sifreleme_gorevi_kilitlendi": {},
}
PARAMS = dict(dry=1.5, prop=0.12, thrust=80, burn=2.0, cd=0.6, descent=11, wind=3)


def one(i, name):
    d = tempfile.mkdtemp()
    shutil.copy(pathlib.Path(HANG if "kilitlendi" in name else HIL) / "flash.bin", d + "/f.bin")
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]
    def power_on():
        return subprocess.Popen([QEMU, "-nographic", "-machine", "esp32", "-m", "4M", "-drive", f"file={d}/f.bin,if=mtd,format=raw",
                          "-serial", f"tcp:127.0.0.1:{port},server=on,wait=on", "-monitor", "none", "-nic", "none",
                          "-global", "driver=timer.esp32.timg,property=wdt_disable,value=true"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    q = power_on()
    try:
        time.sleep(1.5)
        v = SerialVehicle(f"socket://127.0.0.1:{port}")
        time.sleep(3)
        v.read()
        v.feed(P.frame(P.FT_NEW_FLIGHT)); v.feed(P.frame(P.FT_BENCH)); time.sleep(1)
        bench = [x.decode() for t, x in v.read() if t == P.FT_LOG]
        s = Simulation({"seed": 5, "params": PARAMS, **CASES[name]}, vehicle=v)
        eps = set(); cut = False; w0 = time.monotonic()
        while not s.done and s.t < 45:
            s.step()
            if name == "guc_kesintisi" and q and s.rocket.launch_t and s.t > s.rocket.launch_t + 3 and not cut:
                # Gerçek güç kesintisi: emülatörü öldür, AYNI flash dosyasıyla yeniden aç
                cut = True
                v.close(); q.kill(); q.wait()
                q = power_on()
                for _ in range(100):
                    try:
                        v = s.v = SerialVehicle(f"socket://127.0.0.1:{port}")
                        break
                    except Exception:
                        time.sleep(0.02)
            eps.add(s.g.last[0])
            lag = s.t - (time.monotonic() - w0)
            if lag > 0: time.sleep(lag)
        r = s.summary(); m = s.g.tm
        return name, dict(tepe_m=r["apogee_m"], parasut_hatasi_s=r["deploy_error_s"], atesleme=sum(e[1] == "PYRO_ON" for e in s.events),
                          dogrulanan_telemetri=r["ground"]["ok"], arac=r["vehicle_rx"], operator_komutu=r["ground"]["cmd_sent"],
                          acilis_no=sorted(eps - {0}), gps_supheli=any(e[1] == "GPS_SUSPECT" for e in s.events),
                          devam_etti=any(e[1] == "RESUMED" for e in s.events), son_telemetri_s=m.t_ms / 1000, dongu_en_uzun_us=m.loop_max_us,
                          kurallar=sorted({x["rule"][0] for x in s.rows} - {"normal"}), olcum=bench)
    finally:
        q.kill(); q.wait(); shutil.rmtree(d, ignore_errors=True)


with ThreadPoolExecutor(2) as ex:
    res = dict(ex.map(lambda a: one(*a), enumerate(CASES)))
out = pathlib.Path(__file__).resolve().parents[1] / "sonuclar/qemu.json"
out.write_text(json.dumps(res, ensure_ascii=False, indent=1))
print(json.dumps(res, ensure_ascii=False, indent=1))
bad = [k for k, r in res.items() if r["parasut_hatasi_s"] is None or abs(r["parasut_hatasi_s"]) > 1]
sys.exit(f"BAŞARISIZ: {bad}" if bad else 0)
