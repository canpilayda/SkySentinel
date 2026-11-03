from common.replay import ReplayGuard
from ground.link_stats import LinkStats
from ground.physics_check import check

THR = {"gps_baro_alt_diff_m": 8.0, "gps_baro_vz_diff_mps": 2.0,
       "packet_loss_jamming": 0.3, "invalid_max_in_window": 10}


def test_replay_guard():
    g = ReplayGuard()
    assert g.check_and_update(1) and g.check_and_update(5)
    assert not g.check_and_update(5) and not g.check_and_update(3)
    assert g.rejected == 2


def test_physics_normal_and_suspect():
    assert check({"alt_diff_m": 1.0}, THR).state == "NORMAL"
    assert check({"alt_diff_m": 20.0}, THR).state == "SUSPECT"
    assert check({"alt_diff_m": 20.0, "loss_rate": 0.5}, THR).state == "ATTACK"


def test_link_stats_loss():
    s = LinkStats(window_s=10)
    for c, t in [(1, 0.0), (2, 0.1), (5, 0.2)]:  # 3 ve 4 kayıp
        s.on_valid(c, now=100 + t)
    snap = s.snapshot(now=100.5)
    assert snap["lost"] == 2 and abs(snap["loss_rate"] - 0.4) < 1e-9
