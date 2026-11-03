"""İP2'nin en riskli adımı: Wokwi <-> Python iki yönlü seri haberleşme testi.

Kullanım:
  1. VS Code'da firmware/ klasörünü aç, `pio run` ile derle.
  2. "Wokwi: Start Simulator" ile simülasyonu başlat (wokwi.toml'da
     rfc2217ServerPort = 4000 açık olmalı).
  3. python -m bridge.rfc2217_smoke_test
"""
from __future__ import annotations

import os
import queue
import statistics
import time

from bridge.wokwi_link import WokwiLink
from common.frame import FrameType


def main(n: int = 20) -> None:
    link = WokwiLink()
    rtts = []
    try:
        for i in range(n):
            payload = os.urandom(16)
            t0 = time.perf_counter()
            link.send(FrameType.PING, payload)
            deadline = t0 + 2.0
            while time.perf_counter() < deadline:
                try:
                    ftype, data = link.rx.get(timeout=0.1)
                except queue.Empty:
                    continue
                if ftype == FrameType.PING and data == payload:
                    rtts.append((time.perf_counter() - t0) * 1000)
                    break
                if ftype == FrameType.LOG:
                    print("[ESP32]", data.decode(errors="replace"))
            else:
                print(f"#{i}: yanıt yok")
        if rtts:
            print(f"{len(rtts)}/{n} başarılı · RTT ort {statistics.mean(rtts):.1f} ms, "
                  f"maks {max(rtts):.1f} ms")
        print(f"CRC hatası: {link.parser.crc_errors}")
    finally:
        link.close()


if __name__ == "__main__":
    main()
