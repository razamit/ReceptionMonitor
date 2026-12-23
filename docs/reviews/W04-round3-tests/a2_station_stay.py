"""W04 round 3 review, attack A2: how long a stay inside a station zone can be published.

SPEC.md F5 rule 2 splits a leg at a station when more than 180 s pass between the last fast
fix before the stop (G's last) and the first fast fix after it (H's first), but only when
every on fix from G's last to H's first is placed in that station. When G's last or H's first
lies outside the zone, rule 2 does not apply, and F5 step 3 has no time limit for fixes inside
one station zone (15 s apart, same station). The report says a stay inside a zone is published
"up to 180 s".

Parts:
  break   a rider leaves the train at Binyamina, stays on the platform, takes the next train on.
          Variants of the arrival: clean; no fix for some seconds before the zone; no speed in
          the fix (iOS -1, Android network fix) over the approach; a crawl into the zone.
  leave   the same with the clean arrival and a departure whose first fast fix is past the zone.
  home    W04 re-check 2 N2: a home 60 m from the track inside the Kiryat Haim zone, by car.
  sweep   how many metres without a fix (or without speed) after boarding are enough.
  random  the clean break of journey with random single fix loss.

Run: tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/a2_station_stay.py [part ...]
"""
import random
import sys

from rt import Path, Trace, kinematics, off_train, pairs, run_filter

HOF, ATLIT, BIN, CAES, HAD, NET = 38821.0, 50138.0, 70688.0, 73967.0, 81678.0, 95438.0
BIN_ZONE = (70298.0, 71175.0)


def journey(stay, arrive="clean", depart="clean", arg=0.0, seed=0, drop=0.0, phase=2):
    """Train Hof HaCarmel to Binyamina, `stay` seconds on the platform 8 m from the track,
    the next train on to Netanya. Label "platform" is off the train."""
    tr = Trace(seed=seed, drop=drop, phase=phase)
    p1 = Path([("coast", HOF, BIN)])
    edge = p1.s_of("coast", BIN_ZONE[0])
    stops = [(p1.s_of("coast", ATLIT), 45)]
    dark, no_speed, limits = (), (), ()
    if arrive == "dark":       # no fix from arg metres before the zone edge up to the edge
        dark = ((edge - arg, edge + 60.0),)
    elif arrive == "no_speed":  # fixes without a speed from arg metres before the edge to the platform
        no_speed = ((edge - arg, p1.length),)
    elif arrive == "crawl":    # a speed limit of arg m/s from 40 m inside the zone
        limits = ((edge + 40.0, p1.length, arg),)
    tr.stay("coast", HOF, 6, 60, "platform0")
    tr.run(p1, kinematics(p1.length, 36.0, stops=stops, limits=limits), 4, "train", dark=dark, no_speed=no_speed)
    tr.stay("coast", BIN, 8, stay, "platform")
    p2 = Path([("coast", BIN, NET)])
    out = p2.s_of("coast", BIN_ZONE[1])
    stops2 = [(p2.s_of("coast", CAES), 45), (p2.s_of("coast", HAD), 45)]
    dark2, no_speed2, limits2 = (), (), ()
    if depart == "dark":
        dark2 = ((20.0, out + arg),)
    elif depart == "no_speed":
        no_speed2 = ((0.0, out + arg),)
    elif depart == "crawl":
        limits2 = ((0.0, out - 20.0, arg),)
    tr.run(p2, kinematics(p2.length, 36.0, stops=stops2, limits=limits2), 4, "train", dark=dark2, no_speed=no_speed2)
    tr.stay("coast", NET, 6, 60, "platform9")
    return tr.recording()


def show(name, rec, labels):
    r = run_filter(rec)
    off = off_train(r, labels)
    print(f"   {name:<46} rides {pairs(r)}  platform samples published: {off.get('platform', 0)} ({5 * off.get('platform', 0)} s)")
    return off.get("platform", 0)


def part_break():
    print("== break: train to Binyamina, a stay on the platform, the next train on to Netanya")
    for stay in (150, 240, 600, 1800, 3600):
        show(f"stay {stay} s, clean arrival", *journey(stay))
    for stay in (600, 3600):
        for metres in (100, 200, 300, 500):
            show(f"stay {stay} s, no fix for the last {metres} m before the zone", *journey(stay, "dark", arg=metres))
        for metres in (50, 300):
            show(f"stay {stay} s, fixes without speed from {metres} m before the zone", *journey(stay, "no_speed", arg=metres))
        for v in (7.0, 5.0):
            show(f"stay {stay} s, {v} m/s limit from 40 m inside the zone", *journey(stay, "crawl", arg=v))


def part_leave():
    print("== leave: clean arrival, the departure's first fast fix lies past the zone")
    for stay in (600, 3600):
        show(f"stay {stay} s, no fix until 100 m past the zone", *journey(stay, depart="dark", arg=100.0))
        show(f"stay {stay} s, no speed until 100 m past the zone", *journey(stay, depart="no_speed", arg=100.0))
        show(f"stay {stay} s, 7 m/s limit to 20 m before the zone end", *journey(stay, depart="crawl", arg=7.0))


def part_home():
    """N2 of re-check 2: a car beside the track comes to a home 60 m from the track inside the
    Kiryat Haim zone (m 21100, zone 21015 to 21855), stays, and drives on through the Motzkin
    zone to Akko. The car comes from inside the HaMifratz zone. Variants: the phone gives no
    fix, or fixes without speed, while the car leaves, until it is 100 m past the zone."""
    print("== home: a car to a home 60 m from the track inside the Kiryat Haim zone, a stay, the car on to Akko")
    for stay in (150, 240, 1800, 3600):
        for variant in ("plain", "no fix while leaving", "no speed while leaving"):
            tr = Trace()
            p1 = Path([("coast", 25815.0, 21100.0)])
            tr.stay("coast", 25815.0, 20, 30, "parked")
            tr.run(p1, kinematics(p1.length, 17.0, accel=2.0, brake=2.5), 20, "vehicle")
            tr.stay("coast", 21100.0, 60, stay, "home")
            p2 = Path([("coast", 21100.0, 8960.0)])
            past = p2.s_of("coast", 21015.0) + 100.0
            dark = ((10.0, past),) if variant.startswith("no fix") else ()
            no_speed = ((0.0, past),) if variant.startswith("no speed") else ()
            tr.run(p2, kinematics(p2.length, 17.0, accel=2.0, brake=2.5), 20, "vehicle", dark=dark, no_speed=no_speed)
            tr.stay("coast", 8960.0, 20, 60, "parked")
            rec, labels = tr.recording()
            r = run_filter(rec)
            off = off_train(r, labels)
            print(f"   stay {stay:>4} s, {variant:<22} rides {pairs(r)}  home samples published: {off.get('home', 0)} ({5 * off.get('home', 0)} s)")


def part_sweep():
    """How short a loss is enough. Break of journey of 900 s at Binyamina; the phone has no
    fix (or no speed) for the first `t` seconds after the next train starts. The train
    accelerates at 0.6 m/s2: 8 m/s after 13 s, the zone end (487 m) after 40 s."""
    print("== sweep: 900 s on the Binyamina platform, then no fix (or no speed) for the first seconds of the next train")
    print("   cell = seconds of the platform stay that are published, over the 5 tick phases")
    for kind in ("dark", "no_speed"):
        row = []
        for t in (15, 20, 25, 30, 35, 40, 45, 60):
            got = []
            for phase in range(5):
                rec, labels = journey(900, depart=kind, arg=0.3 * t * t - 487.0, phase=phase)
                got.append(5 * off_train(run_filter(rec), labels).get("platform", 0))
            row.append(f"{t} s: {min(got)} to {max(got)}")
        print(f"   {kind:<9} " + ", ".join(row))


def part_random(n=300):
    print("== random: break of journey of 900 s at Binyamina, each fix lost with a probability, all 5 tick phases")
    for drop in (0.0, 0.05, 0.15, 0.3):
        hit = worst = 0
        for seed in range(n):
            rec, labels = journey(900, seed=seed, drop=drop, phase=seed % 5)
            off = off_train(run_filter(rec), labels).get("platform", 0)
            hit += off > 36
            worst = max(worst, off)
        print(f"   fix loss {drop:.2f}: {hit} of {n} traces publish more than 180 s of the platform stay (most: {5 * worst} s)")


PARTS = {"break": part_break, "leave": part_leave, "home": part_home, "sweep": part_sweep, "random": part_random}

if __name__ == "__main__":
    for name in sys.argv[1:] or PARTS:
        PARTS[name]()
