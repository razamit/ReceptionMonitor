"""Question 1: hand-made stays that try to get more than 180 s in one station zone published.

Tick level, on the real bundle, 5 s ticks. Each row prints the rides, how many seconds of
the stay are in them (gps samples, and all samples), and the longest stand in one station
by rc.stand_spans. A stay is every tick labelled "stay".

Usage: q1_attacks.py [geometry version]        (default: LATEST)
"""
from __future__ import annotations

import sys

import rc
from rc import P, beside
from privacy_ref.synth import Ticks

GEOM = sys.argv[1] if len(sys.argv) > 1 else rc.GEOM
RAW, RAW_JSON = rc.load(GEOM)
ZONES = rc.my_zones(RAW_JSON)
COAST = "coast"


def zone(sid, line):
    return next((lo, hi, m) for s, ln, lo, hi, m in ZONES if s == sid and ln == line)


class Tr:
    def __init__(self):
        self.tk, self.labels = Ticks(RAW), []

    def fix(self, line, m, lateral=6.0, label="move", speed=0.0, acc=8.0, **kw):
        lat, lon = beside(RAW, line, m, lateral)
        self.tk.fix(lat, lon, acc=acc, speed=speed, **kw)
        self.labels.append(label)

    def same_again(self, label="move", speed=0.0):
        """The coordinates of the last fix once more, with a new time."""
        fx = self.tk.ticks[-1]["fix"]
        self.tk.fix(fx["lat"], fx["lon"], acc=fx["acc_m"], speed=speed)
        self.labels.append(label)

    def none(self, n=1, label="move"):
        for _ in range(n):
            self.tk.none()
            self.labels.append(label)

    def dwell(self, line, m, seconds, lateral=6.0, label="stay", **kw):
        for _ in range(seconds // 5):
            self.fix(line, m, lateral, label, **kw)

    def go(self, line, m_from, m_to, v, lateral=6.0, label="move", field="speed", acc=8.0):
        """Constant speed, the first fix one step after m_from, the last at or before m_to.
        field: "speed" (the true speed), "none" (no speed in the fix), "dark" (no fix)."""
        d = 1 if m_to >= m_from else -1
        m = m_from + d * v * 5
        while (m_to - m) * d >= 0:
            if field == "dark":
                self.none(1, label)
            else:
                self.fix(line, m, lateral, label, speed=v if field == "speed" else -1, acc=acc)
            m += d * v * 5
        return m - d * v * 5

    def result(self):
        rec = self.tk.recording(GEOM)
        return rec, rc.run(rec, bundle=RAW)


ROWS = []


def row(fn):
    ROWS.append(fn)
    return fn


def report(name, tr, expect):
    rec, res = tr.result()
    gps = rc.published(res, tr.labels, "stay", "gps")
    every = rc.published(res, tr.labels, "stay")
    spans = rc.stand_spans(res, rec, ZONES)
    stand = max(spans, default=(0,))
    legs = [(lg["first_tick"], lg["last_tick"], lg["outcome"]) for lg in res["legs"]]
    print(f"{name}\n    rides {rc.pairs(res)}  stay in the rides: {5 * gps} s as gps, {5 * every} s in all; "
          f"longest stand {stand[0] // 1000} s {stand[2] if len(stand) > 2 else ''}  [{expect}]")
    print(f"    legs {legs}")
    return res


# ---- a turn-around whose last two fast fixes have one P ------------------------------------
def turn_tie(tied=True, home_s=1800, way_back="none"):
    """A car north along the coast line past the end of the line at Nahariya (m 0). Past the
    end every fix is placed at m 0. tied: two fast fixes past the end (one P), else one.
    Then back south: the 8 km to the zone of Akko with fixes that carry no speed (or without
    a fix), a stay there at a home 60 m from the track, and on south at 20 m/s."""
    lo_a, hi_a, m_a = zone("akko", COAST)
    tr = Tr()
    tr.dwell(COAST, 12000.0, 30, 30.0, "start")
    tr.go(COAST, 12000.0, 14.0 * 5 * 0.4, 14.0, 30.0)  # the last fix 28 m before the end, 14 m/s
    # past the end: 42 m and (tied) 100 m past it, both within the corridor of the end point
    tr.fix(COAST, -42.0, 30.0, "move", speed=14.0)
    if tied:
        tr.fix(COAST, -95.0, 10.0, "move", speed=14.0)
    tr.fix(COAST, -60.0, -20.0, "move", speed=3.0)  # the turn
    tr.go(COAST, 0.0, m_a - 40.0, 20.0, -30.0, field=way_back)
    tr.dwell(COAST, m_a, home_s, -60.0)
    tr.go(COAST, m_a, 25500.0, 20.0, -30.0)
    tr.dwell(COAST, 25815.0, 60, -30.0, "end")
    return tr


@row
def nahariya_turn():
    report("turn past the end of the coast line, two fast fixes past the end, 1800 s at a home in the Akko zone",
           turn_tie(), "rule 1 splits at the turn; the stay belongs to no ride")
    report("  the same, one fast fix past the end (control)", turn_tie(tied=False), "no stay")
    report("  two fast fixes, the way back without a fix", turn_tie(way_back="dark"), "no stay")
    report("  two fast fixes, a stay of 3600 s", turn_tie(home_s=3600), "no stay")


def same_fix_turn(dup=True, home_s=1800):
    """A car north on the coast line through the zone of Kiryat Haim into the zone of Kiryat
    Motzkin. dup: its last fast fix comes twice with the same coordinates. It turns, has no
    fix for 20 s, stands at a home in the Kiryat Haim zone and drives south to Hof HaCarmel."""
    lo_h, hi_h, m_h = zone("kiryat-haim", COAST)
    lo_m, hi_m, m_m = zone("kiryat-motzkin", COAST)
    tr = Tr()
    tr.dwell(COAST, 25815.0, 30, 30.0, "start")
    tr.go(COAST, 25815.0, hi_m - 60.0, 15.0, 30.0)
    if dup:
        tr.same_again(speed=15.0)
    tr.none(4)
    tr.dwell(COAST, lo_h + 60.0, home_s, -60.0)
    tr.go(COAST, lo_h + 60.0, 38000.0, 18.0, -30.0)
    tr.dwell(COAST, 38821.0, 60, -30.0, "end")
    return tr


@row
def same_fix():
    report("turn in the Kiryat Motzkin zone, the last fast fix delivered twice, 1800 s at a home in the Kiryat Haim zone",
           same_fix_turn(), "no stay")
    report("  the same without the repeated fix (control)", same_fix_turn(dup=False), "no stay")


def beit_shean_turn(way_back):
    """The same turn past the end of the Emek line at Beit Shean, whose zone ended 0.5 m
    before the line's end up to geometry 2026-12-20.2. Back west 23 km at 24 m/s, a stay in
    the Afula zone, on to Migdal HaEmek."""
    end = RAW.by_id["emek"].length_m
    lo_a, hi_a, m_a = zone("afula", "emek")
    tr = Tr()
    tr.dwell("emek", end - 9000.0, 30, 30.0, "start")
    tr.go("emek", end - 9000.0, end - 14.0 * 5 * 0.4, 14.0, 30.0)
    tr.fix("emek", end + 42.0, 30.0, "move", speed=14.0)
    tr.fix("emek", end + 95.0, 10.0, "move", speed=14.0)
    tr.fix("emek", end + 60.0, -20.0, "move", speed=3.0)
    tr.go("emek", end, hi_a - 100.0, 24.0, -30.0, field=way_back)
    tr.dwell("emek", hi_a - 150.0, 1800, -60.0)
    tr.go("emek", hi_a - 150.0, 25300.0, 24.0, -30.0)
    tr.dwell("emek", 25164.0, 60, -30.0, "end")
    return tr


@row
def beit_shean():
    report("turn past the end of the Emek line at Beit Shean, the way back without a fix, 1800 s in the Afula zone",
           beit_shean_turn("dark"), "no stay")
    report("  the same, the way back with fixes that carry no speed", beit_shean_turn("none"), "no stay")


# ---- the zone edge -------------------------------------------------------------------------
def edge_stay(offset, seconds, lateral=6.0, sigma_jump=None):
    """Train Hof HaCarmel towards Netanya, stands `offset` m inside (+) or outside (-) the
    north edge of the Binyamina zone, then goes on. Cruise 30 m/s, hard stop."""
    lo, hi, m = zone("binyamina", COAST)
    at = lo + offset
    tr = Tr()
    tr.dwell(COAST, 38821.0, 30, 6.0, "start")
    tr.go(COAST, 38821.0, at - 20, 30.0)
    if sigma_jump is None:
        tr.dwell(COAST, at, seconds, lateral)
    else:
        for i in range(seconds // 5):
            tr.fix(COAST, at + (sigma_jump if i % 2 else 0.0), lateral, "stay")
    tr.go(COAST, at, 95000.0, 30.0)
    tr.dwell(COAST, 95438.0, 60, 6.0, "end")
    return tr


@row
def edges():
    for off, sec in ((1.0, 185), (1.0, 900), (0.0, 900), (-1.0, 185), (-1.0, 470), (-1.0, 900)):
        report(f"stand {sec} s, {off:+.0f} m from the north edge of the Binyamina zone", edge_stay(off, sec),
               "inside: at most 180 s; outside: the track stop, at most 480 s")
    report("stand 900 s 1 m inside the edge, every second fix 45 m outside it", edge_stay(1.0, 900, sigma_jump=-46.0), "0")
    report("stand 900 s 1 m outside the edge, every second fix 45 m inside it", edge_stay(-1.0, 900, sigma_jump=46.0), "0")


# ---- two zones ---------------------------------------------------------------------------
def haim_motzkin(parts, lateral=20.0):
    """A car south to north on the coast line; parts: [(zone, seconds)] stands in turn, 45 m
    inside the facing edges of the two zones (207 m apart)."""
    lo_h, hi_h, _ = zone("kiryat-haim", COAST)
    lo_m, hi_m, _ = zone("kiryat-motzkin", COAST)
    place = {"haim": lo_h + 45.0, "motzkin": hi_m - 45.0}
    tr = Tr()
    tr.dwell(COAST, 25815.0, 30, lateral, "start")
    tr.go(COAST, 25815.0, place[parts[0][0]] + 40, 17.0, lateral)
    for z, sec in parts:
        tr.dwell(COAST, place[z], sec, lateral)
    tr.go(COAST, place[parts[-1][0]], 9000.0, 17.0, lateral)
    tr.dwell(COAST, 8960.0, 60, lateral, "end")
    return tr


@row
def two_zones():
    report("165 s in the Kiryat Haim zone, 165 s in the Kiryat Motzkin zone (the fix jumps 300 m)",
           haim_motzkin([("haim", 165), ("motzkin", 165)]), "the known residual, 330 s")
    report("Haim 120 s, Motzkin 120 s, Haim 120 s", haim_motzkin([("haim", 120), ("motzkin", 120), ("haim", 120)]),
           "0: Haim spans 360 s")
    report("Haim 90, Motzkin 90, Haim 85", haim_motzkin([("haim", 90), ("motzkin", 90), ("haim", 85)]),
           "0: Haim spans 265 s")
    report("Haim 60, Motzkin 175, Haim 0", haim_motzkin([("haim", 60), ("motzkin", 175)]), "235 s, each under 180 s")


# ---- first and last station ----------------------------------------------------------------
@row
def ends():
    lo, hi, m = zone("binyamina", COAST)
    for field in ("speed", "none", "dark"):
        tr = Tr()
        tr.dwell(COAST, m, 900, 60.0)
        tr.go(COAST, m, hi + 2000.0, 25.0, field=field)
        tr.go(COAST, hi + 2000.0, 95000.0, 25.0)
        tr.dwell(COAST, 95438.0, 60, 6.0, "end")
        report(f"900 s at the first station, then a train; the first 2 km: {field}", tr, "0")
        tr = Tr()
        tr.dwell(COAST, 38821.0, 30, 6.0, "start")
        tr.go(COAST, 38821.0, lo - 2000.0, 25.0)
        tr.go(COAST, lo - 2000.0, m, 25.0, field=field)
        tr.dwell(COAST, m, 900, 60.0)
        report(f"a train, the last 2 km: {field}, then 900 s at the last station", tr, "0")


# ---- an underground station and a station in a tunnel --------------------------------------
@row
def underground():
    lo, hi, m = zone("ben-gurion-airport", "a1")
    for field_in, field_out, fixes in (("speed", "speed", "all"), ("none", "none", "all"), ("dark", "dark", "all"),
                                       ("speed", "speed", "ends"), ("none", "none", "ends")):
        tr = Tr()
        tr.dwell("ayalon", 5786.0, 30, 6.0, "start")
        tr.go("a1", 100.0, lo - 1500.0, 30.0)
        tr.go("a1", lo - 1500.0, m, 30.0, field=field_in)
        if fixes == "all":
            tr.dwell("a1", m, 900, 6.0)
        else:
            tr.dwell("a1", m, 30, 6.0)
            tr.none(168, "stay")
            tr.dwell("a1", m, 30, 6.0)
        tr.go("a1", m, hi + 1500.0, 30.0, field=field_out)
        tr.go("a1", hi + 1500.0, 22000.0, 30.0)
        tr.dwell("a1", 22500.0, 60, 6.0, "end")
        report(f"900 s at the airport with fixes ({fixes}); way in {field_in}, way out {field_out}", tr, "0")
    lo, hi, m = zone("raanana-south", "sharon")
    for sec in (120, 600):
        tr = Tr()
        tr.dwell("sharon", 4446.0, 30, 6.0, "start")
        tr.go("sharon", 4446.0, m, 28.0)
        tr.dwell("sharon", m, sec, 40.0)
        tr.go("sharon", m, 13000.0, 28.0)
        tr.dwell("sharon", 13500.0, 60, 6.0, "end")
        report(f"{sec} s above Raanana South with good fixes (the tunnel takes their class)", tr,
               "no gps sample; only what the tunnel hides")


if __name__ == "__main__":
    print(f"geometry {GEOM}, tree {rc.REPO}")
    only = sys.argv[2:]
    for fn in ROWS:
        if not only or fn.__name__ in only:
            fn()
