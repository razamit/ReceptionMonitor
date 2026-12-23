"""W04 round 3 review, S2a part H2: attacks on rule A (the fix for finding 1) by the second
reviewer, and the honest price of its strictness.

Rule A (h2_fix_price.stop_a): F5 rule 2 widened. If the on fixes from G's last to H's first
that are placed in one station span more than 180 s, split there, wherever G's last and H's
first lie. Each case runs under the model as it is ("now"), under A and under C240 (the whole
visit to the zone counts, fast fixes included, limit 240 s).

Every stay here uses the trigger of finding 1 unless a row says otherwise: the fixes of the
next train carry no speed until it is 100 m past the zone, so H's first lies outside the zone
and the model's rule 2 does not fire.

Parts (privacy: the most seconds of the stay that are published in one trace, 5 tick phases):
  edge     a stay of 100 to 200 s in 5 s steps: where each rule starts to cut
  jump     fixes that jump during the stay: between two places in the zone, out of the zone and
           back, between the zones of Kiryat Motzkin and Kiryat Haim (207 m apart)
  off      a stay 95 to 110 m from the track: every second fix is off the corridor
  both     no speed on the way in and on the way out, a short one and a long one
  two      a long stay with only two fixes in the zone (the rest: no fix, or a rejected fix)
  walkout  the rider walks out of the zone along the track and comes back
  zones    a car that stands in two neighbouring zones (Kiryat Haim, Kiryat Motzkin)
  hops     a car that stands several times in one zone and moves on fast between the stands
Part (honest rides):
  dwell    a train that stands 60 to 240 s with no speed on the way in or out: where A splits it

Run from the repo root (about a minute on 4 processes):
  flock /tmp/rm-heavy.lock tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/h2_attack_a.py [part ...]
"""
import multiprocessing
import sys

import h2_fix_price as h2
import hr
import rt
from rt import Path, Trace, kinematics

HOF, ATLIT, BIN, CAES, HAD, NET = 38821.0, 50138.0, 70688.0, 73967.0, 81678.0, 95438.0
BIN_ZONE = (70298.0, 71175.0)
RULES = ("now", "A", "C240")
PHASES = range(5)


def bin_trip(stay, phase=2, arrive_ns=None, depart_ns=100.0, depart_dark=None, arrive_dark=None):
    """Train Hof HaCarmel to Binyamina, a stay built by stay(trace), the next train to Netanya.
    arrive_ns: fixes without speed from that many metres before the zone to the platform.
    depart_ns: fixes without speed until that many metres past the zone (None: clean).
    depart_dark, arrive_dark: no fix on those metres instead."""
    tr = Trace(phase=phase)
    p1 = Path([("coast", HOF, BIN)])
    edge = p1.s_of("coast", BIN_ZONE[0])
    ns = ((edge - arrive_ns, p1.length),) if arrive_ns is not None else ()
    dark = ((edge - arrive_dark, edge + 60.0),) if arrive_dark is not None else ()
    tr.stay("coast", HOF, 6, 60, "platform0")
    tr.run(p1, kinematics(p1.length, 36.0, stops=[(p1.s_of("coast", ATLIT), 45)]), 4, "train", dark=dark, no_speed=ns)
    stay(tr)
    p2 = Path([("coast", BIN, NET)])
    out = p2.s_of("coast", BIN_ZONE[1])
    ns2 = ((0.0, out + depart_ns),) if depart_ns is not None else ()
    dark2 = ((0.0, out + depart_dark),) if depart_dark is not None else ()
    stops2 = [(p2.s_of("coast", CAES), 45), (p2.s_of("coast", HAD), 45)]
    tr.run(p2, kinematics(p2.length, 36.0, stops=stops2), 4, "train", dark=dark2, no_speed=ns2)
    tr.stay("coast", NET, 6, 60, "platform9")
    return tr.recording()


def plain(seconds, m=BIN, lateral=8.0):
    return lambda tr: tr.stay("coast", m, lateral, seconds, "stay")


def alternate(seconds, a, b, block=5):
    """A stay whose fixes alternate between two states every `block` seconds."""
    def stay(tr):
        for i in range(seconds):
            tr.add(a if (i // block) % 2 == 0 else b, "stay")
    return stay


def sparse(seconds, keep, other=None):
    """A stay with a fix only in the seconds listed in `keep` (pairs from, to); the other
    seconds have no fix, or the state `other`."""
    def stay(tr):
        for i in range(seconds):
            on = any(a <= i < b for a, b in keep)
            tr.add(("coast", BIN, 8.0, 0.0, 8.0) if on else other, "stay")
    return stay


def walk_out(metres, wait, side):
    """Walk along the track out of the zone by `metres`, wait there, walk back (1.4 m/s)."""
    edge = BIN_ZONE[0] if side < 0 else BIN_ZONE[1]
    far = edge + side * metres

    def stay(tr):
        tr.stay("coast", BIN, 8, 30, "stay")
        tr.walk_straight(("coast", BIN, 8), ("coast", far, 8), 1.4, "stay")
        tr.stay("coast", far, 8, wait, "stay")
        tr.walk_straight(("coast", far, 8), ("coast", BIN, 8), 1.4, "stay")
        tr.stay("coast", BIN, 8, 30, "stay")
    return stay


def car_trip(m_from, m_to, stands, phase=2, ns_hops=False, accel=3.0, brake=3.0, lateral=20.0, ns_tail=None):
    """A car beside the coast line from m_from to m_to that stands at stands = [(m, seconds)].
    The standing seconds carry the label "stay". ns_hops: the fixes between the first and the
    last stand carry no speed. ns_tail: no speed for that many metres after the last stand."""
    path = Path([("coast", m_from, m_to)])
    stops = [(path.s_of("coast", m), t) for m, t in stands]
    prof = kinematics(path.length, 17.0, stops=stops, accel=accel, brake=brake)
    tr = Trace(phase=phase)
    tr.stay("coast", m_from, lateral, 30, "parked")
    s_first, s_last = stops[0][0], stops[-1][0]
    for s, v in prof:
        line, m = path.pos(s)
        stay = v == 0.0 and any(abs(s - x) < 0.01 for x, _ in stops)
        if ns_hops and s_first < s < s_last and not stay:
            v = -1
        if ns_tail is not None and s_last < s < s_last + ns_tail:
            v = -1
        tr.add((line, m, lateral, v, 8.0), "stay" if stay else "vehicle")
    tr.stay("coast", m_to, lateral, 60, "parked")
    return tr.recording()


def measure(job):
    """(rule, published seconds of the stay, of them from real fixes, the rides)."""
    rule, rec, labels = job
    h2.use(rule)
    r = rt.run_filter(rec)
    h2.use(None)
    n = gps = 0
    for ride in r["rides"]:
        for s in ride["samples"]:
            if labels[s["tick"]] == "stay":
                n += 1
                gps += s["loc_source"] == "gps"
    return rule, 5 * n, 5 * gps, tuple(rt.pairs(r))


def table(rows):
    """rows: [(name, [(rec, labels) per phase])]. Prints per rule the most seconds of the stay
    published in one trace (and how much of it comes from real fixes when that differs)."""
    jobs = [(rule, rec, labels) for _, traces in rows for rec, labels in traces for rule in RULES]
    with multiprocessing.get_context("fork").Pool(4) as pool:
        res = pool.map(measure, jobs, chunksize=4)
    width = max(len(name) for name, _ in rows)
    i = 0
    for name, traces in rows:
        part = res[i:i + len(traces) * len(RULES)]
        i += len(part)
        cells = []
        for rule in RULES:
            mine = [x for x in part if x[0] == rule]
            most = max(mine, key=lambda x: x[1])
            cut = sum(1 for x in mine if x[1] == 0)
            cells.append(f"{rule} {most[1]:>4} s" + (f" ({most[2]} s real)" if most[2] != most[1] else "")
                         + f", nothing in {cut} of {len(mine)}")
        rides = sorted({x[3] for x in part if x[0] == "A"}, key=len)
        print(f"   {name:<{width}}  " + " | ".join(cells) + f" | rides under A: {list(rides[-1])}")


def part_edge():
    print("== edge: a stay of 100 to 200 s on the platform, 5 phases. Trigger: no speed until 100 m past the zone")
    rows = [(f"stay {t:>3} s", [bin_trip(plain(t), ph) for ph in PHASES]) for t in range(100, 205, 5)]
    table(rows)
    print("   the same with fast fixes on both sides inside the zone (the model's rule 2 applies)")
    table([(f"stay {t:>3} s, clean", [bin_trip(plain(t), ph, depart_ns=None) for ph in PHASES]) for t in range(120, 205, 5)])


def part_jump():
    print("== jump: 900 s on the platform, the fixes alternate between two places")
    here = ("coast", BIN, 8.0, 0.0, 8.0)
    rows = []
    for name, other in (("60 m along, inside the zone", ("coast", BIN + 60, 8.0, 0.0, 8.0)),
                        ("out of the zone and back (450 m along, past the zone start)", ("coast", BIN_ZONE[0] - 60, 8.0, 0.0, 8.0)),
                        ("out of the zone and back, 30 m past the zone end", ("coast", BIN_ZONE[1] + 30, 8.0, 0.0, 8.0))):
        for block in (5, 30):
            rows.append((f"{name}, every {block} s", [bin_trip(alternate(900, here, other, block), ph) for ph in PHASES]))
    table(rows)
    print("   a car from the HaMifratz zone to Akko stands 900 s between the Kiryat Haim and Kiryat Motzkin zones (207 m")
    print("   apart); its fixes alternate between the two zones (20 m inside each), or lie in the gap and in one zone")
    rows = []
    for name, a, b in (("fixes alternate between the two zones", 21035.0, 20788.0),
                       ("fixes alternate between the gap and the Motzkin zone", 20900.0, 20788.0),
                       ("fixes alternate between two places in the gap, 60 m apart", 20940.0, 20880.0)):
        traces = []
        for ph in PHASES:
            rec, labels = car_trip(25815.0, 8960.0, [(20910.0, 900)], ph)
            for k, lab in enumerate(labels):
                if lab == "stay":
                    m = a if (k % 2 == 0) else b
                    lat, lon = rt.offset_point("coast", m, 20.0)
                    rec["ticks"][k]["fix"].update(lat=lat, lon=lon)
            traces.append((rec, labels))
        rows.append((name, traces))
    table(rows)


def part_off():
    print("== off: 900 s at a place inside the zone, every second fix is more than 100 m from the track (off)")
    rows = []
    for d_on, d_off in ((95.0, 110.0), (60.0, 140.0), (8.0, 400.0)):
        a, b = ("coast", BIN - 200, d_on, 0.0, 8.0), ("coast", BIN - 200, d_off, 0.0, 8.0)
        rows.append((f"{d_on:.0f} m and {d_off:.0f} m from the track, a fix every 5 s", [bin_trip(alternate(900, a, b), ph) for ph in PHASES]))
    a, b = ("coast", BIN - 200, 95.0, 0.0, 8.0), ("coast", BIN - 200, 110.0, 0.0, 8.0)

    def one_in_three(tr):
        for i in range(900):
            tr.add(a if (i // 5) % 3 == 0 else b, "stay")
    rows.append(("95 m and 110 m, two of three fixes off (ends the run)", [bin_trip(one_in_three, ph) for ph in PHASES]))
    table(rows)


def part_both():
    print("== both: 900 s on the platform, fixes without speed on the way in and on the way out")
    rows = [("no speed from 300 m before the zone until 100 m past it", [bin_trip(plain(900), ph, arrive_ns=300.0) for ph in PHASES]),
            ("no speed from 5 km before the zone until 3 km past it (through Caesarea)",
             [bin_trip(plain(900), ph, arrive_ns=5000.0, depart_ns=4000.0) for ph in PHASES]),
            ("no speed from 300 m before, no fix until 100 m past",
             [bin_trip(plain(900), ph, arrive_ns=300.0, depart_ns=None, depart_dark=100.0) for ph in PHASES]),
            ("no fix for the last 300 m before the zone, no fix until 100 m past",
             [bin_trip(plain(900), ph, arrive_dark=300.0, depart_ns=None, depart_dark=100.0) for ph in PHASES]),
            ("stay 170 s, no speed from 300 m before until 100 m past", [bin_trip(plain(170), ph, arrive_ns=300.0) for ph in PHASES])]
    table(rows)


def part_two():
    print("== two: a long stay on the platform with only two fixes, or two short groups of fixes, in the zone")
    rejected = ("coast", BIN, 8.0, 0.0, 60.0)
    rows = []
    for total in (300, 900):
        rows.append((f"stay {total} s, a fix in the first and the last 5 s only", [bin_trip(sparse(total, ((0, 5), (total - 5, total))), ph) for ph in PHASES]))
        rows.append((f"stay {total} s, a fix in the first and the last 5 s, rejected fixes between",
                     [bin_trip(sparse(total, ((0, 5), (total - 5, total)), rejected), ph) for ph in PHASES]))
        rows.append((f"stay {total} s, fixes in the first and the last 20 s only", [bin_trip(sparse(total, ((0, 20), (total - 20, total))), ph) for ph in PHASES]))
        rows.append((f"stay {total} s, fixes in the first 10 s only, the next train without a fix for 100 m past the zone",
                     [bin_trip(sparse(total, ((0, 10),)), ph, depart_ns=None, depart_dark=100.0) for ph in PHASES]))
        for km in (3, 8):
            rows.append((f"stay {total} s, fixes in the first 10 s only, the next train without a fix for {km} km",
                         [bin_trip(sparse(total, ((0, 10),)), ph, depart_ns=None, depart_dark=km * 1000.0 - 487.0) for ph in PHASES]))
    table(rows)


def part_walkout():
    print("== walkout: the rider walks out of the zone along the track, waits and walks back to the platform")
    rows = []
    for side, name in ((-1, "toward Atlit"), (1, "toward Caesarea")):
        for metres in (20, 100):
            for wait in (0, 120):
                rows.append((f"{metres:>3} m past the zone {name}, wait {wait:>3} s there",
                             [bin_trip(walk_out(metres, wait, side), ph) for ph in PHASES]))
    table(rows)


HAIM, MOTZKIN = (21015.0, 21855.0), (19963.0, 20808.0)


def part_zones():
    print("== zones: a car from the HaMifratz zone to Akko stands in the Kiryat Haim zone and again in the Kiryat Motzkin")
    print("   zone, 207 m on (the two nearest zones of the network). Seconds are the sum of both stands.")
    rows = []
    for t1, t2 in ((165, 165), (165, 900), (900, 165), (900, 900)):
        for ns in (False, True):
            stands = [(HAIM[0] + 45, t1), (MOTZKIN[1] - 45, t2)]
            name = f"{t1:>3} s in Kiryat Haim, {t2:>3} s in Kiryat Motzkin, " + ("no speed between the stands" if ns else "fast fixes between")
            rows.append((name, [car_trip(25815.0, 8960.0, stands, ph, ns_hops=ns) for ph in PHASES]))
            rows.append((name + ", no speed for 150 m after", [car_trip(25815.0, 8960.0, stands, ph, ns_hops=ns, ns_tail=150.0) for ph in PHASES]))
    table(rows)


def part_hops():
    print("== hops: a car from the Atlit zone to Hadera stands n times inside the Binyamina zone (877 m) and moves on")
    print("   between the stands. Seconds are the sum of all stands.")
    rows = []
    for hop in (120, 200, 260):
        n = int((BIN_ZONE[1] - BIN_ZONE[0] - 80) // hop) + 1
        for t in (165, 600):
            for ns in (False, True):
                stands = [(BIN_ZONE[0] + 40 + i * hop, t) for i in range(n)]
                name = f"{n} stands of {t} s, {hop} m apart" + (", no speed between the stands" if ns else "")
                rows.append((name, [car_trip(ATLIT, HAD, stands, ph, ns_hops=ns) for ph in PHASES]))
    table(rows)


# ---- the honest side: where A splits a train that the model keeps whole ----------------------

def dwell_case(c):
    rule, dwell, kind, ph = c
    h2.use(rule)
    z0, z1 = BIN_ZONE
    kw = {"in": {"no_speed": (("coast", z0 - 300, BIN),)},
          "out": {"no_speed": (("coast", BIN + 1, z1 + 100),)},
          "both": {"no_speed": (("coast", z0 - 300, z1 + 100),)},
          "dark out": {"dark": (("coast", BIN + 20, z1 + 100),)},
          "clean": {}}[kind]
    res = hr.line_ride((("coast", HOF, NET),), dwells={"binyamina": dwell}, phase=ph, **kw)
    h2.use(None)
    return res


def part_dwell():
    print("== dwell: an honest train Hof HaCarmel to Netanya that stands at Binyamina, 5 phases; the fixes carry no speed")
    print("   from 300 m before the zone to the platform (in), from the platform until 100 m past the zone (out), or both")
    dwells = (60, 80, 90, 100, 110, 120, 130, 140, 150, 180, 240)
    for kind in ("clean", "in", "out", "both", "dark out"):
        for rule in ("now", "A"):
            cases = [(rule, d, kind, ph) for d in dwells for ph in PHASES]
            with multiprocessing.get_context("fork").Pool(4) as pool:
                res = pool.map(dwell_case, cases, chunksize=5)
            cells = []
            for i, d in enumerate(dwells):
                mine = res[5 * i:5 * i + 5]
                whole = sum(1 for r in mine if r[0] == "whole")
                cells.append(f"{d}: {whole}/5 {100 * sum(r[2] for r in mine) / 5:.0f}%")
            print(f"   {kind:<8} {rule:<3} whole of 5 and share published, by seconds standing: " + ", ".join(cells))


PARTS = {"edge": part_edge, "jump": part_jump, "off": part_off, "both": part_both, "two": part_two,
         "walkout": part_walkout, "zones": part_zones, "hops": part_hops, "dwell": part_dwell}

if __name__ == "__main__":
    for name in sys.argv[1:] or PARTS:
        PARTS[name]()
