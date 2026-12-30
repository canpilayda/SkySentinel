"""Bütün parçaları birbirine bağlar: roket fiziği -> uçuş bilgisayarı -> kanal + saldırgan -> yer istasyonu."""
import random
import time

from . import attacks, protocol as P
from .channel import Channel
from .flightsim import DT, CsvRocket, Rocket, Sensors, nmea
from .ground import GroundStation, rule_label
from .vehicle import HostVehicle

KEY = bytes.fromhex("8f1d3a5be2744c90a1b6c7d8091e2f33")   # yalnızca benzetim; gerçek anahtarı keys.py üretir


class Simulation:
    """Bir uçuş. step() 20 ms ilerletir; run() sonuna kadar götürür.

    scenario: {"seed", "attacks": [...], "loss", "faults": [...], "flight": csv, "params": {...}}
    """
    EVAL = 0.5      # özellik/alarm aralığı, s

    def __init__(self, scenario=None, vehicle=None, key=KEY, ground=None, ping=True):
        sc = self.sc = scenario or {}
        seed = sc.get("seed", 0)
        # Ayrı üreteçler: saldırı eklemek uçuşun fiziğini değiştirmesin
        self.rocket = CsvRocket(sc["flight"]) if sc.get("flight") else \
            Rocket(random.Random(f"{seed}-f"), params=sc.get("params"))
        self.sensors = Sensors(random.Random(f"{seed}-s"))
        rc = random.Random(f"{seed}-c")
        self.down, self.up = Channel(rc, sc.get("loss", 0.02)), Channel(rc, sc.get("loss", 0.02))
        self.attacks = [attacks.make(a, random.Random(f"{seed}-a{i}")) for i, a in enumerate(sc.get("attacks", []))]
        self.v = vehicle or HostVehicle()
        self.v.feed(P.frame(P.FT_KEY, key))
        self.g = ground or GroundStation(key)
        self.ping, self.next_ping, self.next_eval = ping, 3.0, 1.0
        self.events, self.rows, self.accepted, self.raw = [], [], [], []
        self.faults = {f["type"]: f for f in sc.get("faults", [])}
        self.restarted = False
        self.on_eval = None
        self.tm_sent = 0

    @property
    def t(self):
        return self.rocket.t

    def truth_label(self, t):
        for a in self.attacks:
            if a.visible(t) and a.label != "normal":
                return a.label
        return "normal"

    def send_command(self, name):
        pkt = self.g.command(self.t, name)
        self._uplink(pkt)

    def _uplink(self, pkt):
        pkts = [pkt]
        for a in self.attacks:
            pkts = [q for p in pkts for q in a.on_uplink(self.t, p)]
        for p in pkts:
            self.up.send(self.t, p, self.rocket.pos[2])

    def step(self):
        r, t = self.rocket, None
        r.step(self.v.pyro())
        t = r.t
        if r.launch_t is not None:
            for a in self.attacks:
                a.t0 = r.launch_t
        tf = t - r.launch_t if r.launch_t is not None else -1
        acc, gyr, press, temp = self.sensors.imu_baro(r)
        fl = self.faults
        if "imu" in fl and tf >= fl["imu"]["at"]:
            acc, gyr = [0, 0, 0], [0, 0, 0]
        if "baro" in fl and tf >= fl["baro"]["at"]:
            press = 0
        if "reboot" in fl and tf >= fl["reboot"]["at"] and not self.restarted:
            self.restarted = True
            self.v.restart()
        if "link_dead" in fl and tf >= fl["link_dead"]["at"]:
            self.v.link_dead()
        out = bytearray()
        fix = self.sensors.gps(r)
        if fix is not None:
            for a in self.attacks:
                fix = a.on_gps(t, fix)
            for line in nmea(fix, t):
                out += P.frame(P.FT_GPS, line)
        out += P.frame(P.FT_SENSOR, P.SENSOR.pack(round(t * 1000), *acc, *gyr, press, temp))
        for a in self.attacks:
            for p in a.inject(t):
                out += P.frame(P.FT_COMMAND, p[:P.FRAME_MAX])   # saldırgan rokete yakın: kanal kaybı yok
        for p in self.up.receive(t):
            out += P.frame(P.FT_COMMAND, p)
        self.v.feed(bytes(out))
        for a in self.attacks:
            a.visible(t)
        for ft, d in self.v.read():
            if ft == P.FT_TELEMETRY:
                self.tm_sent += 1
                pk = [d]
                for a in self.attacks:
                    pk = [q for p in pk for q in a.on_downlink(t, p)]
                for p in pk:
                    self.down.send(t, p, r.pos[2])
            elif ft == P.FT_EVENT:
                e = P.EVENT.unpack(d)
                self.events.append((e[0] / 1000, P.EVENTS.get(e[1], str(e[1])), e[2], e[3] / 100))
            elif ft == P.FT_LOG:
                self.events.append((t, "LOG", 0, d.decode("utf-8", "replace")))
        for p in self.down.receive(t):
            self.g.receive(t, p)
        if self.ping and t >= self.next_ping and self.g.tm is not None:
            self.next_ping = t + 2.0
            self._uplink(self.g.command(t, "PING"))
        if t >= self.next_eval:
            self.next_eval += self.EVAL
            f = self.g.features(t)
            row = dict(t=t, tf=tf, label=self.truth_label(t), f=f, rule=rule_label(f))
            self.rows.append(row)
            if self.on_eval:
                self.on_eval(self, row)

    @property
    def done(self):
        r = self.rocket
        return r.t > 240 or (r.land_t is not None and r.t > r.land_t + 8)

    def run(self, speed=None):
        """speed: None = olabildiğince hızlı; 1 = gerçek zaman (Wokwi/QEMU/kart için şart)."""
        speed = speed or (1.0 if self.v.realtime else None)
        w0, t0 = time.monotonic(), self.t
        while not self.done:
            self.step()
            if speed:
                lag = (self.t - t0) / speed - (time.monotonic() - w0)
                if lag > 0:
                    time.sleep(lag)
        return self

    def summary(self):
        r = self.rocket
        return dict(apogee_m=round(r.apogee, 1), apogee_t=r.apogee_t, deploy_t=r.deploy_t,
                    deploy_error_s=None if r.deploy_t is None or r.apogee_t is None else round(r.deploy_t - r.apogee_t, 2),
                    ground=dict(self.g.stats), attack_packets=sum(a.sent for a in self.attacks),
                    vehicle_rx={k: getattr(self.g.tm, k) for k in ("rx_ok", "rx_bad", "rx_replay", "rx_expired")}
                    if self.g.tm else None)
