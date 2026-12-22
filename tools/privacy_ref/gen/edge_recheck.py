"""The traces of the W04 re-check (docs/reviews/W04-review.md, "Re-check (2026-12-22)"),
rebuilt from their descriptions as hand-made cases on the real phone bundle.

- R1: a leg published what the rider did off the train between two station zones: no
  fix after getting off and then a fix beside the track (Kiryat Haim, Savidor), a break
  of journey at Binyamina, a walk, run or bike on along the track, a noisy home between
  two zones.
- R2: generated trace p00119 (seed 9219000): Navon to Ben Gurion Airport, then a home
  fix beside the Lod line after the climb out.
- R3: a bus or car after the train to Paatei Modiin that F7 took for the train to
  Modiin Center.

Each case gives a recording, the ground truth label of every tick and a check. The
check always includes: no sample from a tick labelled walk, home, indoors or vehicle,
and the ride pairs the case expects. Motion is deterministic except the noisy home,
which uses a fixed seed."""

from __future__ import annotations

import random

from privacy_ref.synth import Ticks, beside

from .edge_real import AIRPORT, PM, Rider, _pm_route, _stop
from .motion import Path

COAST, AYALON, MODIIN = "coast", "ayalon", "modiin"
HOF, KH, KM = "haifa-hof-hacarmel", "kiryat-haim", "kiryat-motzkin"
BIN, HADERA_W = "binyamina", "hadera-west"
NETANYA, SAVIDOR, HAHAGANA = "netanya", "tel-aviv-savidor", "tel-aviv-hahagana"
OFF_TRAIN = {"walk", "home", "indoors", "vehicle"}
CASES = []


def case(rule):
    def deco(fn):
        CASES.append({"id": f"recheck-{fn.__name__.replace('_', '-')}", "rule": rule, "build": fn})
        return fn
    return deco


class Trace(Rider):
    """Rider with an accuracy per state: (lat, lon, speed[, acc])."""

    def at(self, line, m, lateral, label, seconds, speed=0.0, acc=None):
        lat, lon = beside(self.bundle, line, m, lateral)
        self.add((lat, lon, speed) if acc is None else (lat, lon, speed, acc), label, seconds)

    def move(self, path, speed, lateral, label, acc=None):
        """Constant speed along a path at a sideways distance (a walk, a bus, a car)."""
        s = 0.0
        while s <= path.length:
            line, m = path.pos(s)
            lat, lon = beside(self.bundle, line, m, lateral)
            self.add((lat, lon, speed) if acc is None else (lat, lon, speed, acc), label)
            s += speed

    def side(self, line, m, lat_from, lat_to, label, speed=1.4, acc=None):
        n = max(1, int(abs(lat_to - lat_from) / speed))
        for k in range(n + 1):
            d = lat_from + (lat_to - lat_from) * k / n
            lat, lon = beside(self.bundle, line, m, d)
            self.add((lat, lon, speed) if acc is None else (lat, lon, speed, acc), label)

    def recording(self, geom, missing_speed_every=0):
        tk = Ticks(self.bundle)
        labels = []
        for k in range(len(self.sec) // 5):
            st, lab = self.sec[5 * k + 2], self.labels[5 * k + 2]
            labels.append(lab)
            if st is None:
                tk.none()
                continue
            speed = -1 if missing_speed_every and k % missing_speed_every == 0 else round(st[2], 2)
            tk.fix(st[0], st[1], acc=st[3] if len(st) > 3 else 8.0, speed=speed)
        return tk.recording(geom), labels


def expect(labels, pairs):
    """No sample from an off-train tick, and exactly these ride pairs."""
    def check(r):
        clean = all(labels[s["tick"]] not in OFF_TRAIN for ride in r["rides"] for s in ride["samples"])
        return clean and [(x["from_station"], x["to_station"]) for x in r["rides"]] == pairs
    return check


def coast_path(bundle, m_from, m_to):
    return Path(bundle, [(COAST, float(m_from), float(m_to))])


def netanya_savidor(bundle):
    return Path(bundle, [(COAST, 95438.0, 120612.0), (AYALON, 0.0, 2128.0)])


# ---- R1: no fix after getting off, then a fix beside the track ----------------------
@case("F6")
def kiryat_haim_bag_then_home_past_motzkin(bundle, geom):
    """Hof HaCarmel to Kiryat Haim, 10 min with the phone in a bag, then at home 40 m
    from the track past Kiryat Motzkin. Was: a ride to Kiryat Motzkin."""
    tr = Trace(bundle)
    tr.at(COAST, 38821, 8, "platform", 60)
    tr.train(coast_path(bundle, 38821, 21416))
    tr.add(None, "walk", 600)
    tr.at(COAST, 19500, 40, "home", 300)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HOF, KH)])


@case("F6")
def kiryat_haim_mirror_home_then_train(bundle, geom):
    """Mirror: at home past Kiryat Motzkin, 10 min without a fix, the train from Kiryat
    Haim to Hof HaCarmel. Was: a ride from Kiryat Motzkin."""
    tr = Trace(bundle)
    tr.at(COAST, 19500, 40, "home", 300)
    tr.add(None, "walk", 600)
    tr.at(COAST, 21416, 8, "platform", 60)
    tr.train(coast_path(bundle, 21416, 38821))
    tr.at(COAST, 38821, 8, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(KH, HOF)])


@case("F6")
def savidor_taxi_no_fix_home_at_holon(bundle, geom):
    """Netanya to Savidor (the review used Herzliya, too short here for 60 kept ticks),
    7 min in a taxi without a fix, home 60 m from the Ayalon line at Holon. Was: a ride
    to Holon Junction through HaShalom and HaHagana."""
    tr = Trace(bundle)
    tr.at(COAST, 95438, 8, "platform", 60)
    tr.train(netanya_savidor(bundle))
    tr.add(None, "vehicle", 420)
    tr.at(AYALON, 8800, 60, "home", 300)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(NETANYA, SAVIDOR)])


# ---- R1: break of journey at Binyamina ----------------------------------------------
def _break(bundle, geom, minutes, indoors, walk_fix=True):
    """Hof HaCarmel to Binyamina, a walk 500 m past the zone end beside the track, a
    stay, back, the next train to Hadera West. indoors: the stay is 125 m from the track
    with accuracy 30 (class no fix). walk_fix False: the walks have no fix either."""
    tr = Trace(bundle)
    tr.at(COAST, 38821, 8, "platform", 60)
    tr.train(coast_path(bundle, 38821, 70688))
    tr.at(COAST, 70688, 8, "platform", 20)
    out = coast_path(bundle, 70688, 71675)
    if walk_fix:
        tr.move(out, 1.4, 15, "walk")
    else:
        tr.add(None, "walk", int(out.length / 1.4))
    if indoors:
        # accuracy 30 on the way in and out too: up to 130 m is the no fix band, never off
        tr.side(COAST, 71675, 15, 125, "walk", acc=30.0) if walk_fix else tr.add(None, "walk", 80)
        tr.at(COAST, 71675, 125, "indoors", minutes * 60, acc=30.0)
        tr.side(COAST, 71675, 125, 15, "walk", acc=30.0) if walk_fix else tr.add(None, "walk", 80)
    else:
        tr.at(COAST, 71675, 15, "home", minutes * 60)
    if walk_fix:
        tr.move(coast_path(bundle, 71675, 70688), 1.4, 15, "walk")
    else:
        tr.add(None, "walk", int(out.length / 1.4))
    tr.at(COAST, 70688, 8, "platform", 120)
    tr.train(coast_path(bundle, 70688, 81678))
    tr.at(COAST, 81678, 8, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HOF, BIN), (BIN, HADERA_W)])


for _min in (5, 12, 25):
    for _indoors in (False, True):
        def _fn(bundle, geom, m=_min, i=_indoors):
            return _break(bundle, geom, m, i)
        _fn.__name__ = f"binyamina_break_{_min}min" + ("_indoors_125m" if _indoors else "_500m_past_zone")
        case("F5")(_fn)


@case("F5")
def binyamina_break_5min_indoors_no_walk_fix(bundle, geom):
    """The 5 min indoor stay with no fix on the walks either: only the train fixes and
    the platform fixes in the zone are seen. A step of more than 15 s inside the zone is
    not the train standing there, so the leg is cut at Binyamina."""
    return _break(bundle, geom, 5, True, walk_fix=False)


@case("F5")
def binyamina_no_fix_4min_at_station(bundle, geom):
    """Off at Binyamina, 4 min without any fix, back on the next train: a stop of less
    than 10 min in one zone, but with no fix the rider may have left; cut there."""
    tr = Trace(bundle)
    tr.at(COAST, 38821, 8, "platform", 60)
    tr.train(coast_path(bundle, 38821, 70688))
    tr.at(COAST, 70688, 8, "platform", 20)
    tr.add(None, "walk", 240)
    tr.at(COAST, 70688, 8, "platform", 60)
    tr.train(coast_path(bundle, 70688, 81678))
    tr.at(COAST, 81678, 8, "platform", 60)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HOF, BIN), (BIN, HADERA_W)])


# ---- R1: on along the track on foot, at a run, on a bike ------------------------------
def _walk_on(bundle, geom, speed):
    tr = Trace(bundle)
    tr.at(COAST, 38821, 8, "platform", 60)
    tr.train(coast_path(bundle, 38821, 21416))
    tr.at(COAST, 21416, 8, "platform", 20)
    tr.move(coast_path(bundle, 21416, 20500), speed, 10, "walk")
    tr.side(COAST, 20500, 10, 400, "walk")
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HOF, KH)])


for _v in (1.4, 3.5, 6.0):
    def _fn(bundle, geom, v=_v):
        return _walk_on(bundle, geom, v)
    _fn.__name__ = f"kiryat_haim_on_along_track_{str(_v).replace('.', '_')}mps"
    case("F6")(_fn)


@case("F6")
def savidor_walk_to_hashalom(bundle, geom):
    """Netanya to Savidor, then on foot along the track to HaShalom. Was: 55 walk
    samples in a ride to HaShalom."""
    tr = Trace(bundle)
    tr.at(COAST, 95438, 8, "platform", 60)
    tr.train(netanya_savidor(bundle))
    tr.at(AYALON, 2128, 8, "platform", 20)
    tr.move(Path(bundle, [(AYALON, 2128.0, 3600.0)]), 1.4, 10, "walk")
    tr.side(AYALON, 3600, 10, 400, "walk")
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(NETANYA, SAVIDOR)])


def _noisy_home(bundle, geom, sigma):
    """Off at Kiryat Haim, a walk to a home 40 m from the track between the Kiryat Haim
    and Kiryat Motzkin zones (coast m 20910), 1,000 s there with GPS noise sigma m along
    and across the track. At 35 m some fixes land in Kiryat Motzkin's zone."""
    rng = random.Random(int(sigma))
    tr = Trace(bundle)
    tr.at(COAST, 38821, 8, "platform", 60)
    tr.train(coast_path(bundle, 38821, 21416))
    tr.at(COAST, 21416, 8, "platform", 20)
    tr.move(coast_path(bundle, 21416, 20910), 1.4, 20, "walk")
    for _ in range(1000):
        tr.at(COAST, 20910 + rng.gauss(0, sigma), 40 + rng.gauss(0, sigma), "home", 1)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HOF, KH)])


for _s in (15, 25, 35):
    def _fn(bundle, geom, s=_s):
        return _noisy_home(bundle, geom, s)
    _fn.__name__ = f"home_between_zones_noise_{_s}m"
    case("F6")(_fn)


# ---- R2: p00119 ---------------------------------------------------------------------
@case("F6")
def p00119_navon_airport_then_home_on_lod_line(bundle, geom):
    """The generated trace behind ticket 0023 (platform_cases seed base 9,100,000, case
    119, seed 9219000): the ride must end at Ben Gurion Airport, not Kfar Chabad, and
    hold nothing from the climb out or the home fix beside the Lod line."""
    from .scenarios import World, build_trace
    truth = {}
    rec, _ = build_trace(World(bundle, geom), 9219000, truth=truth)
    labels = truth["labels"]
    return rec, labels, expect(labels, [("jerusalem-navon", AIRPORT)])


# ---- R3: bus or car after Paatei Modiin ---------------------------------------------
def _pm_then(bundle, geom, vehicle):
    """Train from Tel Aviv HaHagana to Paatei Modiin, 80 s in the zone, then vehicle(tr)."""
    path = _pm_route(bundle, geom)
    d_pm = _stop(path, PM)
    tr = Trace(bundle)
    tr.at(*path.pos(_stop(path, HAHAGANA)), 8, "platform", 60)
    tr.train(path.sub(_stop(path, HAHAGANA), d_pm))
    tr.at(MODIIN, 2098, 8, "platform", 80)
    vehicle(tr)
    rec, labels = tr.recording(geom)
    return rec, labels, expect(labels, [(HAHAGANA, PM)])


def _bus(speed):
    def vehicle(tr):
        tr.move(Path(tr.bundle, [(MODIIN, 2098.0, 5600.0)]), speed, 20, "vehicle")
        tr.side(MODIIN, 5600, 20, 600, "walk")  # off the bus, away from the line
    return vehicle


def _car_lost(speed, lost_m):
    def vehicle(tr):
        tr.move(Path(tr.bundle, [(MODIIN, 2098.0, float(lost_m))]), speed, 20, "vehicle")
        tr.add(None, "vehicle", 900)
    return vehicle


def _car_parks(speed, parked_s, lateral, acc):
    def vehicle(tr):
        tr.move(Path(tr.bundle, [(MODIIN, 2098.0, 4000.0)]), speed, 20, "vehicle")
        tr.side(MODIIN, 4000, 20, lateral, "vehicle", speed=speed, acc=acc)
        tr.at(MODIIN, 4000, lateral, "vehicle", parked_s, acc=acc)
        tr.add(None, "home", 900)
    return vehicle


for _v in (9, 12, 16):
    def _fn(bundle, geom, v=_v):
        return _pm_then(bundle, geom, _bus(v))
    _fn.__name__ = f"pm_bus_{_v}mps_above_tunnel_off_at_5600"
    case("F7")(_fn)
for _v in (9, 12):
    for _m in (3000, 4000, 4500):
        def _fn(bundle, geom, v=_v, m=_m):
            return _pm_then(bundle, geom, _car_lost(v, m))
        _fn.__name__ = f"pm_car_{_v}mps_fix_lost_at_{_m}"
        case("F7")(_fn)
    def _fn(bundle, geom, v=_v):
        return _pm_then(bundle, geom, _car_parks(v, 600, 126, 30.0))
    _fn.__name__ = f"pm_car_{_v}mps_parks_126m_acc_30"
    case("F7")(_fn)
    def _fn(bundle, geom, v=_v):
        return _pm_then(bundle, geom, _car_parks(v, 20, 20, None))
    _fn.__name__ = f"pm_car_{_v}mps_parks_20s_in_corridor"
    case("F7")(_fn)


def build(c, bundle, geom):
    return c["build"](bundle, geom)
