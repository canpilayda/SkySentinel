"""Wokwi'deki ESP32 ile RFC2217 üzerinden çerçeveli haberleşme."""
from __future__ import annotations

import queue
import threading

import serial

from common import config
from common.frame import FrameParser, encode


class WokwiLink:
    def __init__(self, url: str | None = None, baudrate: int | None = None) -> None:
        cfg = config.load()["wokwi"]
        self.ser = serial.serial_for_url(
            url or cfg["rfc2217_url"], baudrate=baudrate or cfg["baudrate"], timeout=0.05
        )
        self.parser = FrameParser()
        self.rx: "queue.Queue[tuple[int, bytes]]" = queue.Queue()
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._t = threading.Thread(target=self._reader, daemon=True)
        self._t.start()

    def _reader(self) -> None:
        while not self._stop.is_set():
            data = self.ser.read(256)
            if data:
                for fr in self.parser.feed(data):
                    self.rx.put(fr)

    def send(self, ftype: int, payload: bytes) -> None:
        with self._lock:
            self.ser.write(encode(ftype, payload))

    def close(self) -> None:
        self._stop.set()
        self._t.join(timeout=1)
        self.ser.close()
