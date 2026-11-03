"""Ana köprü: ArduPilot SITL <-> ESP32 (Wokwi) <-> kanal simülatörü.

Akış:
  SITL --MAVLink--> [FC_MAVLINK] --> ESP32 --[RADIO_TX]--> kanal sim. --> yer istasyonu
  SITL --türetilmiş--> [SENSOR_FEED] --> ESP32
  yer istasyonu --> kanal sim. --> [RADIO_RX] --> ESP32 --[FC_CMD]--> SITL

Çalıştırma: python -m bridge.sitl_bridge
"""
from __future__ import annotations

import queue
import socket
import time

from pymavlink import mavutil

from bridge.sensor_feed import build_feed
from bridge.wokwi_link import WokwiLink
from common import config
from common.frame import FrameType

# Modüle iletilecek MAVLink mesajları (telsiz bant genişliğini sınırlı tut)
FORWARD_MSGS = {
    "HEARTBEAT", "GLOBAL_POSITION_INT", "GPS_RAW_INT", "ATTITUDE",
    "VFR_HUD", "SCALED_PRESSURE", "RAW_IMU", "SYS_STATUS",
}


def main() -> None:
    cfg = config.load()
    ch = cfg["channel"]

    print("SITL'e bağlanılıyor:", cfg["sitl"]["mavlink_url"])
    mav = mavutil.mavlink_connection(cfg["sitl"]["mavlink_url"])
    mav.wait_heartbeat()
    print("SITL heartbeat alındı (sistem", mav.target_system, ")")

    link = WokwiLink()
    radio = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    radio.bind(("127.0.0.1", ch["air_send"]))      # kanal sim. -> hava tarafı
    radio.setblocking(False)
    radio_peer = ("127.0.0.1", ch["air_listen"])   # hava tarafı -> kanal sim.

    try:
        while True:
            # 1) SITL -> ESP32
            msg = mav.recv_match(blocking=False)
            if msg is not None and msg.get_type() in FORWARD_MSGS:
                link.send(FrameType.FC_MAVLINK, msg.get_msgbuf())
                if msg.get_type() == "GLOBAL_POSITION_INT":
                    # TODO(İP2): ivmeyi RAW_IMU/SCALED_IMU'dan al; şimdilik dikey hız
                    alt = msg.relative_alt / 1000.0
                    vz = -msg.vz / 100.0
                    link.send(FrameType.SENSOR_FEED,
                              build_feed(msg.time_boot_ms, alt, 0.0, 0.0, 9.81, vz))

            # 2) ESP32 -> telsiz / SITL / ekran
            try:
                while True:
                    ftype, data = link.rx.get_nowait()
                    if ftype == FrameType.RADIO_TX:
                        radio.sendto(data, radio_peer)
                    elif ftype == FrameType.FC_CMD:
                        # Doğrulanmış komut: ham MAVLink baytlarını SITL'e yaz
                        mav.write(data)
                    elif ftype == FrameType.LOG:
                        print("[ESP32]", data.decode(errors="replace"))
                    elif ftype in (FrameType.STATUS, FrameType.TIMING):
                        pass  # TODO: data/raw altına kaydet (H1 ölçümleri)
            except queue.Empty:
                pass

            # 3) telsiz (yer istasyonundan gelen komut) -> ESP32
            try:
                while True:
                    pkt, _ = radio.recvfrom(2048)
                    link.send(FrameType.RADIO_RX, pkt)
            except BlockingIOError:
                pass

            time.sleep(0.001)
    except KeyboardInterrupt:
        pass
    finally:
        link.close()


if __name__ == "__main__":
    main()
