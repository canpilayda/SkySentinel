"""Kanal simülatörü + saldırılar: gerçek UDP soketleriyle uçtan uca küçük test."""
import socket
import time

from attacker.attacks import Replay, Tamper
from attacker.channel_sim import ChannelSim
from common import config
from common.secure_packet import Direction, PacketType, open_packet, seal

KEY, SID = bytes(range(16)), b"SSENT1NL"


def _sock(port):
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    s.bind(("127.0.0.1", port))
    s.settimeout(0.05)
    return s


def _drain(s, t=0.4):
    out, end = [], time.time() + t
    while time.time() < end:
        try:
            out.append(s.recvfrom(4096)[0])
        except socket.timeout:
            pass
    return out


def test_tamper_breaks_every_packet():
    ch = config.load()["channel"]
    ground_rx = _sock(ch["ground_send"])
    sim = ChannelSim(attack=Tamper(start_s=0, duration_s=60, rate=1.0), delay_ms=0, loss_rate=0)
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        for c in range(1, 21):
            tx.sendto(seal(KEY, SID, Direction.DOWNLINK, c, PacketType.TELEMETRY, b"t" * 20),
                      ("127.0.0.1", ch["air_listen"]))
        end = time.time() + 0.3
        while time.time() < end:
            sim.step()
        got = _drain(ground_rx)
        assert len(got) == 20
        assert all(open_packet(KEY, SID, Direction.DOWNLINK, p) is None for p in got)
    finally:
        for s in (ground_rx, tx, sim.air, sim.ground):
            s.close()


def test_replay_injects_recorded_packet():
    ch = config.load()["channel"]
    air_rx = _sock(ch["air_send"])
    sim = ChannelSim(attack=Replay(start_s=0, duration_s=60, interval_s=0.05), delay_ms=0, loss_rate=0)
    tx = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        cmd = seal(KEY, SID, Direction.UPLINK, 1, PacketType.COMMAND, b"LAND")
        tx.sendto(cmd, ("127.0.0.1", ch["ground_listen"]))
        end = time.time() + 0.4
        while time.time() < end:
            sim.step()
            time.sleep(0.005)
        got = _drain(air_rx, 0.2)
        assert got.count(cmd) >= 2  # orijinal + en az bir tekrar
    finally:
        for s in (air_rx, tx, sim.air, sim.ground):
            s.close()
