"""Yer istasyonu alıcısı: güvenli paketleri çözer, doğrular ve kaydeder.

python -m ground.receiver
"""
from __future__ import annotations

import csv
import socket
import time
from pathlib import Path

from common import config
from common.mavlink_util import make_parser, parse_bytes
from common.replay import ReplayGuard
from common.secure_packet import Direction, PacketType, open_packet
from ground.link_stats import LinkStats


def main() -> None:
    cfg = config.load()
    key, sid = config.load_key(), config.session_id()
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("127.0.0.1", cfg["channel"]["ground_send"]))

    guard = ReplayGuard()
    stats = LinkStats(window_s=cfg["thresholds"]["invalid_window_s"])
    mav = make_parser()

    log_dir = Path(cfg["ground"]["log_dir"])
    log_dir.mkdir(parents=True, exist_ok=True)
    log_path = log_dir / f"telemetry_{time.strftime('%Y%m%d_%H%M%S')}.csv"
    with open(log_path, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["t", "counter", "msg", "lat", "lon", "alt_m", "rel_alt_m",
                    "vz_mps", "press_abs_hpa", "status"])
        print("Dinleniyor... günlük:", log_path)
        while True:
            pkt, _ = sock.recvfrom(4096)
            now = time.time()
            opened = open_packet(key, sid, Direction.DOWNLINK, pkt)
            if opened is None:
                stats.on_invalid(now)
                w.writerow([now, "", "", "", "", "", "", "", "", "INVALID_TAG"])
                continue
            if not guard.check_and_update(opened.counter):
                stats.on_replay(now)
                w.writerow([now, opened.counter, "", "", "", "", "", "", "", "REPLAY"])
                continue
            stats.on_valid(opened.counter, now)
            if opened.ptype == PacketType.TELEMETRY:
                for m in parse_bytes(mav, opened.plaintext):
                    t = m.get_type()
                    if t == "GLOBAL_POSITION_INT":
                        w.writerow([now, opened.counter, t, m.lat / 1e7, m.lon / 1e7,
                                    m.alt / 1000, m.relative_alt / 1000, -m.vz / 100, "", "OK"])
                    elif t == "SCALED_PRESSURE":
                        w.writerow([now, opened.counter, t, "", "", "", "", "",
                                    m.press_abs, "OK"])
            elif opened.ptype == PacketType.ALERT:
                print("MODÜL ALARMI:", opened.plaintext.decode(errors="replace"))
            # TODO(İP5): pencere dolunca features -> detector -> durum/alarm
            f.flush()


if __name__ == "__main__":
    main()
