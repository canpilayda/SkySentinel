"""Kimlik doğrulamalı (etiketli) komut gönderici.

Bu modül anahtara erişir; Claude ajanı bu modülü yalnızca MCP sunucusu
üzerinden ve OPERATÖR ONAYINDAN SONRA kullanabilir.
"""
from __future__ import annotations

import json
import socket
from pathlib import Path

from pymavlink.dialects.v20 import ardupilotmega as mavlink2

from common import config
from common.replay import TxCounter
from common.secure_packet import Direction, PacketType, seal

# Ajanın/operatörün gönderebileceği komutlar (yetki listesi).
# Motor durdurma (disarm, MAV_CMD_COMPONENT_ARM_DISARM) ve fail-safe ayarlarını
# değiştiren komutlar BİLEREK listede yok.
ALLOWED_COMMANDS = {
    "LOITER": mavlink2.MAV_CMD_NAV_LOITER_UNLIM,
    "LAND": mavlink2.MAV_CMD_NAV_LAND,
    # "BRAKE" / mod değişimi (MAV_CMD_DO_SET_MODE) İP6'da değerlendirilecek
}

COUNTER_FILE = Path("data/uplink_counter.json")


class CommandSender:
    def __init__(self) -> None:
        cfg = config.load()
        self.key, self.sid = config.load_key(), config.session_id()
        self.dest = ("127.0.0.1", cfg["channel"]["ground_listen"])
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        start = json.loads(COUNTER_FILE.read_text())["counter"] if COUNTER_FILE.exists() else 0
        self.counter = TxCounter(start)
        self.mav = mavlink2.MAVLink(None, srcSystem=255, srcComponent=190)

    def _persist(self) -> None:
        COUNTER_FILE.parent.mkdir(parents=True, exist_ok=True)
        COUNTER_FILE.write_text(json.dumps({"counter": self.counter.value}))

    def send(self, name: str, target_system: int = 1, target_component: int = 1) -> int:
        if name not in ALLOWED_COMMANDS:
            raise PermissionError(f"{name} yetki listesinde değil")
        msg = self.mav.command_long_encode(target_system, target_component,
                                           ALLOWED_COMMANDS[name], 0, 0, 0, 0, 0, 0, 0, 0)
        payload = msg.pack(self.mav)
        ctr = self.counter.next()
        self._persist()  # yeniden başlatmada sayaç geri gitmesin
        self.sock.sendto(seal(self.key, self.sid, Direction.UPLINK, ctr,
                              PacketType.COMMAND, payload), self.dest)
        return ctr
