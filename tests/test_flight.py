import random
import pytest
from skysentinel import protocol as P
from skysentinel.ground import GroundStation
from skysentinel.sim import KEY, Simulation
from skysentinel.vehicle import HostVehicle


def fly(**sc):
    return Simulation({"seed": 1, **sc}).run()


def deploy_ok(s, lim=0.5):
    r = s.rocket
    return r.deploy_t is not None and abs(r.deploy_t - r.apogee_t) <= lim


def test_nominal():
    s = fly()
    assert deploy_ok(s) and s.g.tm.phase == P.LANDED
    assert s.g.tm.rx_bad == s.g.tm.rx_replay == s.g.tm.rx_expired == 0
    assert all(r["rule"][0] == "normal" for r in s.rows)


@pytest.mark.parametrize("fault", ["reboot", "imu", "link_dead"])
def test_faults_do_not_stop_recovery(fault):
    assert deploy_ok(fly(faults=[{"type": fault, "at": 3}]))


def test_all_sensors_dead_uses_backup_timer():
    s = fly(faults=[{"type": "imu", "at": 3}, {"type": "baro", "at": 3}])
    ev = [e for e in s.events if e[1] == "PYRO_ON"]
    assert len(ev) == 1 and s.rocket.deploy_t - s.rocket.launch_t < 20.5


def test_reboot_never_reuses_nonce_and_pyro_fires_once():
    s = Simulation({"seed": 2, "faults": [{"type": "reboot", "at": 3}]})
    seen, orig = [], s.g.receive
    s.g.receive = lambda t, p: (seen.append(p[1:7]), orig(t, p))[1]
    s.run()
    assert len(seen) == len(set(seen)) and s.g.stats["reboots"] == 1
    assert sum(e[1] == "PYRO_ON" for e in s.events) == 1


def pad(v, t0=0, n=100, press=90000, acc=2048):
    r, pyro = random.Random(0), False
    for i in range(n):
        v.feed(P.frame(P.FT_SENSOR, P.SENSOR.pack(t0 + i * 20, r.randint(-9, 9), r.randint(-9, 9), acc + r.randint(-9, 9),
                                                  *[r.randint(-9, 9) for _ in range(3)], press + r.randint(-5, 5), 2000)))
        pyro |= v.pyro()
    return pyro


def test_stale_flight_record_does_not_fire_on_pad():
    """Uçuş ortasında gücü kesilen kart ertesi gün rampada (farklı hava basıncıyla) açılırsa ateşlememeli."""
    s = Simulation({"seed": 3})
    while s.t < 13:
        s.step()
    assert s.v.L.sky_phase(s.v.h) in (P.BOOST, P.COAST)
    s.v.restart()
    assert not pad(s.v, n=3000, press=88000)       # kayıtlı basınca göre ~+200 m görünür
    assert s.v.L.sky_phase(s.v.h) == P.PAD


def test_pad_bump_is_not_launch():
    v = HostVehicle()
    pad(v)
    pad(v, 2000, 3, acc=12000)                      # 60 ms'lik darbe
    assert not pad(v, 2060, 200) and v.L.sky_phase(v.h) == P.PAD


def link():
    v, g = HostVehicle(), GroundStation(KEY)
    v.feed(P.frame(P.FT_KEY, KEY))
    pad(v)
    for t, d in v.read():
        if t == P.FT_TELEMETRY:
            g.receive(2.0, d)
    return v, g


def accepted(v):
    return sum(t == P.FT_EVENT and P.EVENT.unpack(d)[1] == 8 for t, d in v.read())


def test_command_accept_then_replay_reject():
    v, g = link()
    c = P.frame(P.FT_COMMAND, g.command(2.0, "PING"))
    v.feed(c); assert accepted(v) == 1
    v.feed(c); assert accepted(v) == 0


def test_command_from_previous_boot_rejected():
    v, g = link()
    c = P.frame(P.FT_COMMAND, g.command(2.0, "SAFE_ON"))    # yakalandı, hiç ulaşmadı
    v.restart()
    pad(v)
    v.feed(c); assert accepted(v) == 0


def test_expired_command_rejected():
    v, g = link()
    c = P.frame(P.FT_COMMAND, g.command(2.0, "SAFE_ON"))
    pad(v, 2000, 150)                                        # 3 s sonra
    v.feed(c); assert accepted(v) == 0


def test_no_encryption_if_counter_cannot_be_saved():
    v = HostVehicle()
    v.feed(P.frame(P.FT_KEY, KEY))
    v.store_broken()
    v.restart()
    pad(v)
    assert not any(t == P.FT_TELEMETRY for t, _ in v.read())


def test_key_not_accepted_in_flight():
    s = Simulation({"seed": 1})
    while s.t < 11:
        s.step()
    e = s.v.L.sky_epoch(s.v.h)
    s.v.feed(P.frame(P.FT_KEY, bytes(16)))
    assert s.v.L.sky_epoch(s.v.h) == e


def test_ground_counter_survives_restart(tmp_path):
    f = tmp_path / "c.json"
    assert GroundStation(KEY, f).epoch == 1 and GroundStation(KEY, f).epoch == 2


def test_parser_survives_garbage():
    r = random.Random(4)
    p, good = P.FrameParser(), 0
    for i in range(300):
        p.feed(r.randbytes(r.randrange(40)))
        good += sum(d == b"merhaba" for _, d in p.feed(P.frame(0x30, b"merhaba") + bytes(205)))
    assert good == 300


def test_openrocket_csv(tmp_path):
    f = tmp_path / "ucus.csv"
    rows = ["# Örnek", "# Time (s),Altitude (m),Vertical velocity (m/s),Vertical acceleration (m/s²)"]
    h = v = 0.0
    for i in range(3000):
        t = i * 0.02
        a = 40.0 if t < 2 else -9.8 if v > -8 else 0.0
        v += a * 0.02; h = max(0, h + v * 0.02)
        rows.append(f"{t:.2f},{h:.2f},{v:.2f},{a:.2f}")
    f.write_text("\n".join(rows), encoding="utf-8")
    s = Simulation({"seed": 1, "flight": str(f)}).run()
    assert deploy_ok(s)
