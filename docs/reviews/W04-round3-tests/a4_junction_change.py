"""W04 round 3 review, attack A4: a change of train at a junction station that turns back onto
the other line (ticket 0028, "Turn-off without a track").

The rider comes in on one line of a junction, waits on the platform and leaves on the other
line on the side where both lines run together. That is two rides. The turn-off rule makes it
one ride when no fix lies near the junction. Measured here: for a stay on the platform and a
stretch without a fix on both sides of the station, is it one ride, and what does that ride
hold from the platform (label "platform") and how many made-up (interpolated) samples.

Places: Tel Aviv HaHagana (Lod side on a1 to Bat Yam on ayalon), HaMifratz (Yokneam on emek to
Akko on coast), Tel Aviv University (Herzliya on coast to Petah Tikva).

Parts:
  dark     no fix for D metres on both sides of the station and none on the platform
  fixes    fixes on the platform, the rider at different places along the two platforms
  walk     the rider walks or runs from one platform to the other, with or without fixes on the way
  straight the control: the same stays for a rider who goes on in the same direction

Run: tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/a4_junction_change.py [part ...]
"""
import sys

from rt import Path, Trace, kinematics, off_train, pairs, run_filter

PLACES = {
    "hahagana": (Path([("lod", 9414.0, 0.0), ("a1", 6814.0, 10.0)]), Path([("ayalon", 5796.0, 13663.0)])),
    "hamifratz": (Path([("emek", 16099.0, 206.0)]), Path([("coast", 25815.0, 8960.0)])),
    "university": (Path([("coast", 113577.0, 120508.0)]), Path([("coast", 120508.0, 120156.0), ("petah-tikva", 13417.0, 4157.0)])),
}


def change(place, stay, dark_m, platform_fix, cruise=30.0, shift_in=0.0, shift_out=0.0, phase=2):
    """shift_in: the rider's train stops that many metres before the platform point;
    shift_out: the next train is boarded that many metres further along its way."""
    p_in, p_out = PLACES[place]
    tr = Trace(phase=phase)
    a, b = p_in.pos(0.0), p_out.pos(p_out.length)
    tr.stay(a[0], a[1], 6, 60, "platform0")
    if shift_in:
        p_in = Path(_cut(p_in, 0.0, p_in.length - shift_in))
    if shift_out:
        p_out = Path(_cut(p_out, shift_out, p_out.length))
    stops = [(s, 45) for s, _ in p_in.station_stops()[1:-1] if s < p_in.length - 800]
    tr.run(p_in, kinematics(p_in.length, cruise, stops=stops), 4, "train", dark=((p_in.length - dark_m, p_in.length),) if dark_m else ())
    end, start = p_in.pos(p_in.length), p_out.pos(0.0)
    half = int(stay) // 2
    if platform_fix:
        tr.stay(end[0], end[1], 8, half, "platform")
        tr.stay(start[0], start[1], 8, stay - half, "platform")
    else:
        tr.dark(stay, "platform")
    stops = [(s, 45) for s, _ in p_out.station_stops()[1:-1] if s > 800]
    tr.run(p_out, kinematics(p_out.length, cruise, stops=stops), 4, "train", dark=((0.0, dark_m),) if dark_m else ())
    tr.stay(b[0], b[1], 6, 60, "platform9")
    return tr.recording()


def _cut(path, s_from, s_to):
    out, off = [], 0.0
    for line, a, b in path.pieces:
        span = abs(b - a)
        lo, hi = max(s_from, off), min(s_to, off + span)
        if hi > lo:
            d = 1 if b >= a else -1
            out.append((line, a + d * (lo - off), a + d * (hi - off)))
        off += span
    return out


def measure(rec, labels):
    r = run_filter(rec)
    n = len(r["rides"])
    plat = off_train(r, labels).get("platform", 0)
    interp = sum(1 for x in r["rides"] for s in x["samples"] if s["loc_source"] == "interpolated")
    whole = any(x["samples"] and labels[x["samples"][0]["tick"]] == "train" and
                x["samples"][0]["tick"] < labels.index("platform") < x["samples"][-1]["tick"] for x in r["rides"])
    return n, whole, plat, interp, pairs(r)


def part_dark():
    print("== dark: no fix on the platform and for D metres on both sides. Cell: M = missed (one ride over the change), ")
    print("   with the interpolated samples of that ride; '2' = two rides; other = what came out")
    for place in PLACES:
        print(f"-- {place}")
        dists = (300, 700, 1000, 1500, 2000, 3000, 4000, 6000)
        print("   stay s | " + " | ".join(f"D={d:>4}" for d in dists))
        for stay in (60, 120, 180, 300, 600, 900, 1100):
            row = []
            for d in dists:
                n, whole, plat, interp, pr = measure(*change(place, stay, d, False))
                row.append(f"M {interp:>4}" if whole else f"{n} ride".ljust(6))
            print(f"   {stay:>6} | " + " | ".join(row))


def part_fixes():
    print("== fixes: fixes on the platform all the time (8 m from the track), the stay split between the two platforms.")
    print("   The rider's train stops `in` metres short of the platform point and the next one is boarded `out` metres on.")
    for place in PLACES:
        missed, total, worst = 0, 0, 0
        cases = []
        for stay in (60, 120, 170):
            for shift_in in (0, 100, 200, 300, 400):
                for shift_out in (0, 100, 200, 300, 400):
                    n, whole, plat, interp, pr = measure(*change(place, stay, 0, True, shift_in=shift_in, shift_out=shift_out))
                    total += 1
                    if whole:
                        missed += 1
                        worst = max(worst, plat)
                        cases.append((stay, shift_in, shift_out, plat))
        print(f"-- {place}: missed {missed} of {total}; most platform samples in one ride {worst} ({5 * worst} s)")
        for c in cases[:6]:
            print(f"      stay {c[0]} s, in {c[1]} m, out {c[2]} m: {c[3]} platform samples")


def part_walk():
    print("== walk: the rider walks (1.4 m/s) or runs (3.5 m/s) in a straight line from where the first train stopped to")
    print("   where the next is boarded, with a fix every 5 s or with none on the way, then waits 60 s and boards.")
    for place in PLACES:
        p_in0, p_out0 = PLACES[place]
        for speed in (1.4, 3.5):
            for fix in (True, False):
                missed, total, worst, times = 0, 0, 0, []
                for shift_in in (0, 100, 200, 300, 400):
                    for shift_out in (0, 100, 200, 300, 400):
                        p_in = Path(_cut(p_in0, 0.0, p_in0.length - shift_in)) if shift_in else p_in0
                        p_out = Path(_cut(p_out0, shift_out, p_out0.length)) if shift_out else p_out0
                        tr = Trace()
                        a, b = p_in.pos(0.0), p_out.pos(p_out.length)
                        tr.stay(a[0], a[1], 6, 60, "platform0")
                        stops = [(s, 45) for s, _ in p_in.station_stops()[1:-1] if s < p_in.length - 800]
                        tr.run(p_in, kinematics(p_in.length, 30.0, stops=stops), 4, "train")
                        end, start = p_in.pos(p_in.length), p_out.pos(0.0)
                        tr.stay(end[0], end[1], 8, 15, "platform")
                        t = tr.walk_straight((end[0], end[1], 8), (start[0], start[1], 8), speed, "platform", fix=fix)
                        tr.stay(start[0], start[1], 8, 60, "platform")
                        stops = [(s, 45) for s, _ in p_out.station_stops()[1:-1] if s > 800]
                        tr.run(p_out, kinematics(p_out.length, 30.0, stops=stops), 4, "train")
                        tr.stay(b[0], b[1], 6, 60, "platform9")
                        n, whole, plat, interp, pr = measure(*tr.recording())
                        total += 1
                        times.append(t)
                        if whole:
                            missed += 1
                            worst = max(worst, plat)
                print(f"   {place:<10} {speed} m/s, {'fixes' if fix else 'no fix'} on the way ({min(times)} to {max(times)} s): "
                      f"missed {missed} of {total}; most platform samples in one ride {worst} ({5 * worst} s)")


def part_straight():
    print("== straight: the control. Same line on, same stays, no fix for D metres on both sides and on the platform.")
    p = Path([("coast", 38821.0, 95438.0)])
    s_bin = p.s_of("coast", 70688.0)
    for stay in (60, 300, 600):
        row = []
        for d in (700, 2000, 4000):
            tr = Trace()
            tr.stay("coast", 38821.0, 6, 60, "platform0")
            tr.run(p, kinematics(p.length, 30.0, stops=[(s_bin, 0)]), 4, "train", dark=((s_bin - d, s_bin + d),))
            rec, labels = tr.recording()
            k = labels.index("train") + 1
            r = run_filter(rec)
            row.append(f"D={d}: {pairs(r)}")
        print(f"   pass through Binyamina, {stay} s: " + "; ".join(row))


PARTS = {"dark": part_dark, "fixes": part_fixes, "walk": part_walk, "straight": part_straight}

if __name__ == "__main__":
    for name in sys.argv[1:] or ("dark", "fixes", "walk"):
        PARTS[name]()
