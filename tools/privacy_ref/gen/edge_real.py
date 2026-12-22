"""Hand-made cases on the real phone bundle for W04 review finding 1 and the F2 tunnel
note: a rider who leaves the train near an underground station, or walks above a
tunnel, must not be published. Each case gives a recording and a check; the fixture
writer stores the model's full result like the other edge cases.

Motion here is plain and deterministic (no random draws): a train that accelerates,
cruises and brakes on a path, 5 s ticks, no fix inside tunnels."""

from __future__ import annotations

from privacy_ref.synth import Ticks, beside

from .motion import Path, route_paths

ROUTE_PM = "tel-aviv-hashalom"  # the route through Paatei Modiin starts here
PM, MC, NAVON, AIRPORT = "paatei-modiin", "modiin-center", "jerusalem-navon", "ben-gurion-airport"
CASES = []


def case(fn):
    rule = "F7" if fn.__name__.startswith("pm_") else "F2"
    CASES.append({"id": f"real-{fn.__name__.replace('_', '-')}", "rule": rule, "build": fn})
    return fn


def _pm_route(bundle, geom):
    for _, p in route_paths(bundle, geom):
        ids = [s for _, s in p.stops]
        if PM in ids and AIRPORT in ids:
            return p
    raise RuntimeError("no route through Paatei Modiin")


def _stop(path, sid):
    return next(d for d, s in path.stops if s == sid)


def _profile(length, cruise, accel=0.6, brake=0.5):
    """Per second (s, v) from rest to rest over length metres."""
    out, s, v = [], 0.0, 0.0
    while s < length:
        left = length - s
        if v * v / (2 * brake) >= left:
            v = max(1.0, v - brake)
        else:
            v = min(cruise, v + accel)
        s = min(length, s + v)
        out.append((s, v))
    return out


class Rider:
    """Per-second states turned into 5 s ticks: None (no fix) or (lat, lon, speed),
    with a ground truth label for each tick."""

    def __init__(self, bundle):
        self.bundle = bundle
        self.sec = []
        self.labels = []

    def add(self, state, label, n=1):
        for _ in range(int(n)):
            self.sec.append(state)
            self.labels.append(label)

    def train(self, path, cruise=30.0, lateral=6.0, dark_last_s=0):
        start = len(self.sec)
        for s, v in _profile(path.length, cruise):
            if path.tunnel_at(s, -150.0):
                self.add(None, "tunnel")
            else:
                line, m = path.pos(s)
                self.add((*beside(self.bundle, line, m, lateral), v), "train")
        for k in range(max(start, len(self.sec) - dark_last_s), len(self.sec)):
            self.sec[k] = None

    def dwell(self, line, m, lateral, seconds, label):
        self.add((*beside(self.bundle, line, m, lateral), 0.0), label, seconds)

    def walk_along(self, path, lateral, label="walk", speed=1.4):
        s = 0.0
        while s <= path.length:
            line, m = path.pos(s)
            self.add((*beside(self.bundle, line, m, lateral), speed), label)
            s += speed

    def walk_side(self, line, m, lat_from, lat_to, label="walk", speed=1.4):
        n = max(1, int(abs(lat_to - lat_from) / speed))
        for k in range(n + 1):
            d = lat_from + (lat_to - lat_from) * k / n
            self.add((*beside(self.bundle, line, m, d), speed), label)

    def recording(self, geom, missing_speed_every=0):
        tk = Ticks(self.bundle)
        labels = []
        for k in range(len(self.sec) // 5):
            st, lab = self.sec[5 * k + 2], self.labels[5 * k + 2]
            labels.append(lab)
            if st is None:
                tk.none()
                continue
            lat, lon, v = st
            speed = -1 if missing_speed_every and k % missing_speed_every == 0 else round(v, 2)
            tk.fix(lat, lon, acc=8.0, speed=speed)
        rec = tk.recording(geom)
        return rec, labels


def _no_walk_out(labels):
    def check(r):
        return all(labels[s["tick"]] not in ("walk", "home", "indoors")
                   for ride in r["rides"] for s in ride["samples"])
    return check


def _pm_arrival(bundle, geom, walk_m, indoor_s, missing=0, dark=0, after="stop"):
    """Train from Tel Aviv HaHagana to Paatei Modiin, then a walk on inside the corridor
    to a home 60 m from the track, indoors without a fix, then Stop (or off fixes)."""
    path = _pm_route(bundle, geom)
    d_pm = _stop(path, PM)
    rd = Rider(bundle)
    line0, m0 = path.pos(_stop(path, "tel-aviv-hahagana"))
    rd.dwell(line0, m0, 8, 60, "platform")
    rd.train(path.sub(_stop(path, "tel-aviv-hahagana"), d_pm), dark_last_s=dark)
    line, m = path.pos(d_pm)
    if not dark:  # a dark arrival has no fix on the platform either
        rd.dwell(line, m, 8, 20, "platform")
    if walk_m:
        onward = path.sub(d_pm, d_pm + walk_m)
        rd.walk_along(onward, 15.0)
        rd.walk_side(*onward.pos(onward.length), 15.0, 60.0)
    rd.add(None, "indoors", indoor_s)
    if after == "off":
        rd.dwell(line, m, 900, 120, "home")
    rec, labels = rd.recording(geom, missing)
    good = _no_walk_out(labels)
    return rec, lambda r: good(r) and all(x["to_station"] != MC for x in r["rides"])


@case
def pm_walk_900m(bundle, geom):  # the reviewer's trace
    return _pm_arrival(bundle, geom, 900, 300)


@case
def pm_walk_300m(bundle, geom):
    return _pm_arrival(bundle, geom, 300, 300)


@case
def pm_walk_150m(bundle, geom):
    return _pm_arrival(bundle, geom, 150, 600)


@case
def pm_no_walk_155s_then_off(bundle, geom):  # reviewer: 155 s without a usable fix
    return _pm_arrival(bundle, geom, 0, 155, after="off")


@case
def pm_walk_900m_ios_speed_missing(bundle, geom):  # every second fix -1
    return _pm_arrival(bundle, geom, 900, 300, missing=2)


@case
def pm_walk_300m_ios_speed_every_4th_missing(bundle, geom):  # moving groups still form
    return _pm_arrival(bundle, geom, 300, 300, missing=4)


@case
def pm_dark_arrival_then_indoors(bundle, geom):  # fix lost while braking into the zone
    return _pm_arrival(bundle, geom, 0, 600, dark=25, after="off")


@case
def pm_walk_900m_ios_no_speed_after_arrival(bundle, geom):
    """Every fix from the braking on reports -1: F7 derives their speed from P. The
    walk ends past the station zone, so only the speed rule stops F7 here."""
    rec, check = _pm_arrival(bundle, geom, 900, 300)
    fast = False
    for t in rec["ticks"]:
        fx = t.get("fix")
        fast = fast or bool(fx and fx["speed_mps"] > 20)
        if fast and fx and fx["speed_mps"] < 8:
            first_slow = t  # the train brakes into Paatei Modiin
            break
    seen = False
    for t in rec["ticks"]:
        seen = seen or t is first_slow
        if seen and "fix" in t:
            t["fix"]["speed_mps"] = -1
    return rec, check


@case
def pm_dark_last_10s_in_zone(bundle, geom):  # last fix moving inside the zone: the zone rule
    return _pm_arrival(bundle, geom, 0, 600, dark=10, after="off")


@case
def pm_mirror_walk_then_train(bundle, geom):
    """200 s indoors, a walk in the corridor to Paatei Modiin, the train to Tel Aviv."""
    path = _pm_route(bundle, geom).reversed()
    d_pm = _stop(path, PM)
    rd = Rider(bundle)
    walk = path.sub(max(0.0, d_pm - 900), d_pm)
    rd.walk_side(*walk.pos(0.0), 60.0, 15.0, label="home")
    rd.add(None, "indoors", 200)
    rd.walk_along(walk, 15.0)
    line, m = path.pos(d_pm)
    rd.dwell(line, m, 8, 60, "platform")
    rd.train(path.sub(d_pm, _stop(path, "tel-aviv-hahagana")))
    rd.dwell(*path.pos(_stop(path, "tel-aviv-hahagana")), 8, 60, "platform")
    rec, labels = rd.recording(geom)
    good = _no_walk_out(labels)
    return rec, lambda r: good(r) and all(x["from_station"] != MC for x in r["rides"])


def _navon(bundle):
    a1 = bundle.by_id["a1"]
    return Path(bundle, [("a1", 10942.0, 53899.0)]), a1


@case
def navon_walk_out_through_city(bundle, geom):
    """Airport to Navon, 3 min up to the street, then a walk west through the city 250 m
    beside the line, above Tunnel 4: those fixes are off, so the run ends."""
    path, _ = _navon(bundle)
    rd = Rider(bundle)
    rd.dwell("a1", 10942.0, 8, 60, "platform")
    rd.train(path, cruise=44.0)
    rd.add(None, "platform", 180)
    rd.walk_along(Path(bundle, [("a1", 53700.0, 52300.0)]), 250.0)
    rd.walk_along(Path(bundle, [("a1", 52300.0, 51700.0)]), 40.0)  # back beside the open track
    rec, labels = rd.recording(geom)
    good = _no_walk_out(labels)
    return rec, lambda r: good(r) and [(x["from_station"], x["to_station"]) for x in r["rides"]] == [(AIRPORT, NAVON)]


@case
def navon_walk_above_tunnel_in_corridor(bundle, geom):
    """Airport to Navon, then a walk along the street right above Tunnel 4 (within 100 m,
    no fix) back to the open track: the walk must not be published."""
    path, _ = _navon(bundle)
    rd = Rider(bundle)
    rd.dwell("a1", 10942.0, 8, 60, "platform")
    rd.train(path, cruise=44.0)
    rd.add(None, "platform", 180)
    rd.walk_along(Path(bundle, [("a1", 53700.0, 51700.0)]), 30.0)
    rec, labels = rd.recording(geom)
    return rec, _no_walk_out(labels)


@case
def navon_city_walk_then_departure(bundle, geom):
    """A walk through the city above Tunnel 4 to Navon, 2 min down, the train to the
    airport: the departure extension must hold no walk tick."""
    path, _ = _navon(bundle)
    rd = Rider(bundle)
    rd.walk_along(Path(bundle, [("a1", 52200.0, 53850.0)]), 300.0)
    rd.add(None, "platform", 120)
    rd.train(path.reversed(), cruise=44.0)
    rd.dwell("a1", 10942.0, 8, 60, "platform")
    rec, labels = rd.recording(geom)
    good = _no_walk_out(labels)
    return rec, lambda r: good(r) and [(x["from_station"], x["to_station"]) for x in r["rides"]] == [(NAVON, AIRPORT)]


@case
def jerusalem_tunnel3_walk_above(bundle, geom):
    """Airport to Navon, then later a walk 400 m beside the line above Tunnel 3 (far from
    any station): off fixes, never part of a ride."""
    path, _ = _navon(bundle)
    rd = Rider(bundle)
    rd.dwell("a1", 10942.0, 8, 60, "platform")
    rd.train(path, cruise=44.0)
    rd.add(None, "platform", 200)
    rd.walk_along(Path(bundle, [("a1", 42000.0, 41000.0)]), 400.0)
    rec, labels = rd.recording(geom)
    return rec, _no_walk_out(labels)


@case
def tel_aviv_ayalon_tunnel_walk_above(bundle, geom):
    """A walk 200 m beside the Ayalon line above its tunnel near Yavne West, then the
    train from Yavne West north: the walk stays out of the ride."""
    rd = Rider(bundle)
    rd.walk_along(Path(bundle, [("ayalon", 28200.0, 27200.0)]), 200.0)
    rd.walk_side("ayalon", 26539.0, 200.0, 8.0)
    rd.dwell("ayalon", 26539.0, 8, 60, "platform")
    rd.train(Path(bundle, [("ayalon", 26539.0, 5760.0)]), cruise=33.0)
    rd.dwell("ayalon", 5760.0, 8, 60, "platform")
    rec, labels = rd.recording(geom)
    return rec, _no_walk_out(labels)


def build(c, bundle, geom):
    return c["build"](bundle, geom)
