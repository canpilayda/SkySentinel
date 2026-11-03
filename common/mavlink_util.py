"""pymavlink yardımcıları (ham bayt <-> mesaj)."""
from __future__ import annotations

from pymavlink.dialects.v20 import ardupilotmega as mavlink2


def make_parser() -> "mavlink2.MAVLink":
    """Ham MAVLink baytlarını çözmek için bağımsız bir ayrıştırıcı döndürür."""
    mav = mavlink2.MAVLink(None)
    mav.robust_parsing = True
    return mav


def parse_bytes(mav: "mavlink2.MAVLink", data: bytes) -> list:
    msgs = mav.parse_buffer(data)
    return msgs or []
