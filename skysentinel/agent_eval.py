"""H5: Claude ajanının teşhis doğruluğu. Claude Code kurulu ve oturum açılmış olmalı; KULLANIM LİMİTİNDEN YER.

  python -m skysentinel.agent_eval --n 1          her türden bir olay (12), önce bununla dene
  python -m skysentinel.agent_eval --n 4          48 olay
  python -m skysentinel.agent_eval --n 4 --sadece-referans     Claude'suz: yalnızca kural ve ML doğruluğu

Her olay saldırıdan bir süre sonra DONDURULUR; ajan o anı MCP araçlarıyla inceler. Ajanın başarısı, aynı
olaylarda tek başına kuralların ve ML modelinin başarısıyla karşılaştırılır: fark yoksa ajan teşhise katkı vermiyordur.
"""
import argparse
import json
import pathlib
import random
import re
import shutil
import subprocess
import sys
import tempfile

from . import station
from .experiments import OUT, wilson
from .ground import LABELS
from .sim import KEY

ROOT = pathlib.Path(__file__).resolve().parents[1]
KINDS = [("normal", []), ("normal", [{"type": "eavesdrop"}])] + \
    [("gps", [{"type": "gps_spoof", "mode": m, **k}]) for m, k in
     (("jump_alt", {"size": 60}), ("slow_alt", {"rate": 3}), ("jump_h", {"size": 100}), ("slow_h", {"rate": 5}), ("freeze", {}))] + \
    [("dos", [{"type": "jam", "drop": 0.6}]), ("dos", [{"type": "flood", "pps": 20}]), ("replay", [{"type": "replay"}]),
     ("forged", [{"type": "forge"}]), ("tamper", [{"type": "tamper", "rate": 0.2}])]
TOOLS = ["get_telemetry_window", "run_physics_check", "query_ml_model", "get_link_stats"]
PROMPT = (ROOT / "ajan/teshis.md")


def ask(cfg, cwd):
    exe = shutil.which("claude")
    if not exe:
        raise SystemExit("claude komutu bulunamadı (Claude Code kurulu mu?)")
    r = subprocess.run([exe, "-p", PROMPT.read_text(encoding="utf-8"), "--mcp-config", str(cfg), "--strict-mcp-config",
                        "--allowedTools", ",".join("mcp__skysentinel__" + t for t in TOOLS),
                        "--disallowedTools", "Bash,Read,Edit,Write,Grep,Glob,WebFetch,WebSearch,Task"],
                       cwd=cwd, capture_output=True, text=True, encoding="utf-8", timeout=300)
    m = re.findall(r"TESHIS:\s*(\w+)", r.stdout)
    return (m[-1] if m and m[-1] in LABELS else "yanıt yok"), r.stdout[-1500:] or r.stderr[-500:]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--n", type=int, default=1)
    a.add_argument("--port", type=int, default=8790)
    a.add_argument("--sadece-referans", action="store_true")
    x = a.parse_args()
    r, rows = random.Random(2026), []
    with tempfile.TemporaryDirectory() as d:
        cfg = pathlib.Path(d) / "mcp.json"
        cfg.write_text(json.dumps({"mcpServers": {"skysentinel": {
            "command": sys.executable, "args": ["-m", "skysentinel.mcp_server"],
            "env": {"PYTHONPATH": str(ROOT), "SKYSENTINEL_URL": f"http://127.0.0.1:{x.port}"}}}}))
        for i in range(x.n * len(KINDS)):
            truth, atk = KINDS[i % len(KINDS)]
            start = round(r.uniform(3, 15), 1)
            st = station.Station({"seed": 900_000 + i, "attacks": [{**q, "start_s": start} for q in atk]}, key=KEY, pin="-", epoch_file=None)
            stop = start + r.uniform(4, 10)
            while not st.sim.done and (st.sim.rocket.launch_t is None or st.sim.t < st.sim.rocket.launch_t + stop):
                st.sim.step()
            ml = st.last_ml["etiket"] if st.last_ml else "?"
            rule = st.physics().get("kural_etiketi")
            station_alarm = st.alarms[-1]["tur"] if st.alarms else "normal"
            row = dict(gercek=truth, saldiri=atk[0].get("mode", atk[0]["type"]) if atk else "yok", kural_anlik=rule, ml_anlik=ml, istasyon=station_alarm)
            if not x.sadece_referans:
                srv = station.serve(st, x.port)
                try:
                    row["ajan"], row["metin"] = ask(cfg, d)
                except subprocess.TimeoutExpired:
                    row["ajan"] = "zaman aşımı"
                srv.shutdown()
                srv.server_close()
            rows.append(row)
            print({k: v for k, v in row.items() if k != "metin"}, flush=True)
    s = {}
    for k in ("kural_anlik", "ml_anlik", "istasyon", "ajan"):
        if k in rows[0]:
            ok = sum(q[k] == q["gercek"] for q in rows)
            s[k] = dict(dogru=ok, toplam=len(rows), oran=round(ok / len(rows), 3), guven95=wilson(ok, len(rows)))
    OUT.mkdir(exist_ok=True)
    f = OUT / ("h5_referans.json" if x.sadece_referans else "h5_ajan.json")
    f.write_text(json.dumps({"ozet": s, "olaylar": rows}, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(s, ensure_ascii=False, indent=1))


if __name__ == "__main__":
    main()
