"""W04 round 3 review, S2a part H1: what the filter does to honest train rides.

Every case is a rider who stays on the train from the first station to the last. Counted per
row: whole, split, shortened and lost rides (hr.py has the meanings) and the share of the
train's ticks that is published.

Parts (stops on the way, this file):
  base      clean rides, the control
  hold      a stop on open track: how long, how near a station zone, twice, single track
  entry     a hold before a station zone that ends as a crawl into it, slow approaches and
            slow departures, gentle braking
  tunnel    a stop inside a tunnel, the station inside the Raanana tunnel
  gps       scatter, fix loss, one far fix and a bad accuracy during a 300 s stop
  slow      a slow zone at 7 to 8.5 m/s for 1 to 6 km
  nospeed   a station stop whose way in or out has fixes without speed, or no fix
  junction  a stop beside a junction (finding 5)
Parts in h1_trips.py: turn, change, routes, dwell.

Run from the repo root, about a minute for all parts (-v lists the rides of rows that are not whole):
  flock /tmp/rm-heavy.lock tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/h1_honest_rides.py [-v] [part ...]
"""
import sys

import hr

HOF, ATLIT, BIN, CAES, HAD, NET = 38821.0, 50138.0, 70688.0, 73967.0, 81678.0, 95438.0
BIN_IN, ATLIT_OUT = 70298.0, 50542.0  # zone edges met on the way south
COAST = (("coast", HOF, NET),)
OPEN = 60000.0  # open track between Atlit and Binyamina, 9 km from either zone
SHARON = (("coast", 113577.0, 112278.0), ("sharon", 0.0, 13935.0), ("east", 39171.0, 42466.0),
          ("petah-tikva", 68.0, 7857.0))
KARMIEL = (("karmiel", 20852.0, 0.0), ("coast", 11630.0, 20369.0))
A1 = (("a1", 10.0, 53899.0),)
PHASES = range(5)


def case(row, pieces=COAST, **kw):
    return (row, pieces, kw)


def do(c):
    row, pieces, kw = c
    return row, hr.line_ride(pieces, **kw)


def part_base():
    out = []
    for name, pieces in (("coast, Hof HaCarmel to Netanya", COAST), ("sharon, Herzliya to Kiryat Arye", SHARON),
                         ("karmiel to Kiryat Motzkin", KARMIEL), ("a1, HaHagana to Navon", A1),
                         ("emek, HaMifratz to Beit Shean", (("emek", 206.0, 57164.0),)),
                         ("negev-west, Ashkelon to Ofakim", (("ayalon", 54104.0, 54218.0), ("negev-west", 0.0, 44194.0)))):
        out += [case(name, pieces, phase=ph) for ph in PHASES]
    return out


def part_hold():
    out = []
    for t in (60, 180, 300, 420, 450, 470, 480, 490, 540, 600, 900):
        out += [case(f"one stop of {t:>3} s, 9 km from a station", holds=(("coast", OPEN, t),), phase=ph) for ph in PHASES]
    for t1, t2 in ((200, 200), (240, 240), (250, 250), (300, 300)):
        out += [case(f"two stops of {t1} s between the same two stations", phase=ph,
                     holds=(("coast", OPEN, t1), ("coast", OPEN + 4000, t2))) for ph in PHASES]
    out += [case("300 s between Atlit and Binyamina and 300 s between Caesarea and Hadera", phase=ph,
                 holds=(("coast", OPEN, 300), ("coast", 78000.0, 300))) for ph in PHASES]
    for d in (30, 60, 100, 150, 200, 400, 1000):
        out += [case(f"300 s, stopped {d:>4} m before the Binyamina zone, then normal speed", phase=ph,
                     holds=(("coast", BIN_IN - d, 300),)) for ph in PHASES]
    for d in (30, 60, 100, 150, 200, 400):
        out += [case(f"300 s, stopped {d:>4} m past the Atlit zone", phase=ph,
                     holds=(("coast", ATLIT_OUT + d, 300),)) for ph in PHASES]
    for t in (300, 480, 600, 900):
        out += [case(f"single track, emek 45 km (Afula to Beit Shean), {t} s", (("emek", 206.0, 57164.0),),
                     holds=(("emek", 45000.0, t),), phase=ph) for ph in PHASES]
    return out


def part_entry():
    out = []
    for frm, name in ((HOF, "station on the way"), (ATLIT, "one stretch, Atlit to Binyamina")):
        to = NET if frm == HOF else BIN
        pieces = (("coast", frm, to),)
        for hold in (0, 60, 300):
            for d in (50, 200, 400, 800):
                for v in (3.0, 5.0, 7.5):
                    holds = (("coast", BIN_IN - d, hold),) if hold else ()
                    out += [case(f"{name}: hold {hold:>3} s at {d:>3} m before the zone, then {v} m/s to the platform",
                                 pieces, holds=holds, limits=(("coast", BIN_IN - d, BIN, v),), phase=ph) for ph in PHASES]
    for d in (0, 100, 300):
        for v in (5.0, 7.5, 8.5):
            out += [case(f"slow way out of Binyamina: {v} m/s until {d:>3} m past the zone", phase=ph,
                         limits=(("coast", BIN, 71175.0 + d, v),)) for ph in PHASES]
    for brake in (0.15, 0.2, 0.3, 0.8):
        out += [case(f"normal stops, braking at {brake} m/s2", brake=brake, phase=ph) for ph in PHASES]
    for v in (8.5, 10.0):
        out += [case(f"limit of {v} m/s from 400 m before the zone to the platform, speed noise 0.5", phase=ph, seed=ph,
                     limits=(("coast", BIN_IN - 400, BIN, v),), gps=hr.cond(speed=0.5)) for ph in PHASES]
    return out


def part_tunnel():
    out = []
    for d in (30, 60, 90, 120, 150, 180, 240):
        out += [case(f"Raanana South (inside the tunnel), train stands {d:>3} s", SHARON, cruise=28.0,
                     dwells={"raanana-south": d}, phase=ph) for ph in PHASES]
    for re_s in (10, 30):
        out += [case(f"Raanana South 60 s, no fix from the portal and for {re_s} s after the tunnel", SHARON,
                     cruise=28.0, portal=0.0, reacquire=re_s, phase=ph) for ph in PHASES]
    for t in (30, 60, 120, 180, 300):
        out += [case(f"sharon tunnel (1.8 km), extra stop of {t:>3} s at m 8700", SHARON, cruise=28.0,
                     holds=(("sharon", 8700.0, t),), phase=ph) for ph in PHASES]
    for t in (60, 180, 300, 420, 600):
        out += [case(f"karmiel tunnel (4.6 km), stop of {t:>3} s inside", KARMIEL,
                     holds=(("karmiel", 14000.0, t),), phase=ph) for ph in PHASES]
    for t in (120, 300, 600, 900, 1100):
        out += [case(f"a1 long tunnel (11.6 km), stop of {t:>4} s inside", A1, cruise=44.0,
                     holds=(("a1", 44000.0, t),), phase=ph) for ph in PHASES]
    return out


def part_gps():
    out = []
    hold = (("coast", OPEN, 300),)
    for rho, kind in ((0.9, "wandering"), (0.0, "jumping")):
        for sigma in (3, 5, 8, 10, 15, 20, 30):
            for acc in (8.0, 15.0, 25.0, 40.0):
                out += [case(f"300 s stop, {kind} error of {sigma:>2} m, stated accuracy {acc:>4.0f} m", holds=hold, acc=acc,
                             gps=hr.cond(lat=sigma, along=sigma, rho=rho), seed=s, phase=s % 5) for s in range(10)]
    for sigma in (5, 10, 15, 20, 30):
        out += [case(f"no stop, wandering error of {sigma:>2} m, stated accuracy 25 m (control)", acc=25.0,
                     gps=hr.cond(lat=sigma, along=sigma, rho=0.9), seed=s, phase=s % 5) for s in range(10)]
    for drop in (0.05, 0.1, 0.2, 0.3, 0.5):
        out += [case(f"300 s stop, each fix lost with probability {drop}", holds=hold,
                     gps=hr.cond(drop=drop), seed=s, phase=s % 5) for s in range(20)]
        out += [case(f"no stop, each fix lost with probability {drop} (control)",
                     gps=hr.cond(drop=drop), seed=s, phase=s % 5) for s in range(20)]
    for sec in (10, 15, 20, 30, 60):
        out += [case(f"300 s stop, no fix for {sec} s in the middle of it", holds=hold,
                     burst=(0, 120, sec, "none"), phase=ph) for ph in PHASES]
        out += [case(f"300 s stop, stated accuracy 60 m for {sec} s in the middle", holds=hold,
                     burst=(0, 120, sec, "acc"), phase=ph) for ph in PHASES]
    for metres in (30, 45, 80, 120):
        out += [case(f"300 s stop, fixes {metres} m from the track for 5 s (one fix)", holds=hold,
                     burst=(0, 120, 5, metres), phase=ph) for ph in PHASES]
    for sec in (20, 30):
        out += [case(f"60 s station stop at Binyamina, no fix for {sec} s of it",
                     burst=("binyamina", 10, sec, "none"), phase=ph) for ph in PHASES]
    return out


def part_slow():
    out = []
    for v in (7.0, 7.5, 7.9, 8.0, 8.5):
        for km in (1, 2, 3, 4, 6):
            for noise in (0.0, 0.5):
                out += [case(f"slow zone at {v} m/s for {km} km, speed noise {noise}", phase=s, seed=s,
                             limits=(("coast", 55000.0, 55000.0 + 1000 * km, v),), gps=hr.cond(speed=noise)) for s in PHASES]
    return out


def part_nospeed():
    """The honest form of finding 1: the last fast fix before a station stop, or the first
    after it, lies outside the zone, because the fixes there carry no speed or are missing."""
    out, z0, z1 = [], BIN_IN, 71175.0
    for dwell in (60, 240):
        for d in (50, 300):
            out += [case(f"train stands {dwell:>3} s at Binyamina, fixes without speed from {d:>3} m before the zone to the platform",
                         dwells={"binyamina": dwell}, no_speed=(("coast", z0 - d, BIN),), phase=ph) for ph in PHASES]
        for d in (100, 300):
            out += [case(f"train stands {dwell:>3} s at Binyamina, no fix for the last {d} m before the zone",
                         dwells={"binyamina": dwell}, dark=(("coast", z0 - d, z0 + 60),), phase=ph) for ph in PHASES]
        out += [case(f"train stands {dwell:>3} s at Binyamina, no fix from the start until 100 m past the zone",
                     dwells={"binyamina": dwell}, dark=(("coast", BIN + 20, z1 + 100),), phase=ph) for ph in PHASES]
        out += [case(f"train stands {dwell:>3} s at Binyamina, fixes without speed from the start until 100 m past the zone",
                     dwells={"binyamina": dwell}, no_speed=(("coast", BIN + 1, z1 + 100),), phase=ph) for ph in PHASES]
    return out


JUNCTIONS = (("coast", 8960.0, 20369.0, 11630.0, "karmiel"), ("coast", 73967.0, 81678.0, 76368.0, "east"),
             ("coast", 101892.0, 113577.0, 112278.0, "sharon"), ("south", 2619.0, 13160.0, 10589.0, "jerusalem-old"),
             ("south", 68616.0, 81148.0, 74605.0, "negev-west"), ("ayalon", 26539.0, 41516.0, 32956.0, "rehovot"))


def part_junction():
    out = []
    for line, a, b, j, other in JUNCTIONS:
        for sigma in (0, 5, 10):
            for off in (-300, -100, -30, 30, 100, 300):
                for side in (4.0, -4.0):
                    for s in range(5):
                        frm, to = (a, b) if s % 2 == 0 else (b, a)
                        out.append(case(f"180 s stop within 300 m of the {other} junction on {line}, wandering error {sigma:>2} m",
                                        ((line, frm, to),), holds=((line, j + off, 180),), lateral=side, acc=15.0,
                                        gps=hr.cond(lat=sigma, along=sigma, rho=0.9), seed=s, phase=s))
    return out


PARTS = {"base": part_base, "hold": part_hold, "entry": part_entry, "tunnel": part_tunnel,
         "gps": part_gps, "slow": part_slow, "nospeed": part_nospeed, "junction": part_junction}


def group(results):
    rows = {}
    for row, res in results:
        for r in row.split(" | "):  # a case may count in two rows
            rows.setdefault(r, []).append(res)
    return rows


def report(name, rows, detail=False):
    print(f"== {name}")
    width = max(len(r) for r in rows)
    for row, res in rows.items():
        print(f"   {row:<{width}}  {hr.tally(res)}")
        if detail:
            for pr in sorted({r[6] for r in res if r[0] != "whole"})[:4]:
                print(f"   {'':<{width}}      not whole: {list(pr)}")


def run_parts(names, parts=None, show=True, detail=False):
    """{part: {row: [judge results]}} for the named parts, filtered with hr.ACTIVE."""
    parts = parts or all_parts()
    cases, where = [], []
    for name in names:
        cs = parts[name]()
        cases += cs
        where += [name] * len(cs)
    results = hr.pool_map(dispatch, cases)
    out = {}
    for name in names:
        out[name] = group([r for r, w in zip(results, where) if w == name])
        if show:
            report(name, out[name], detail)
    return out


def dispatch(c):
    return c[0](c[1:]) if callable(c[0]) else do(c)


def all_parts():
    import h1_trips
    parts = dict(PARTS)
    parts.update(h1_trips.PARTS)
    return parts


if __name__ == "__main__":
    every = all_parts()
    args = [a for a in sys.argv[1:] if a != "-v"]
    run_parts(args or list(every), every, detail="-v" in sys.argv)
