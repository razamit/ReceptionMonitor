"""W04 round 3 review, S2a part H2: what a fix of finding 1 costs honest rides.

Finding 1: a stay inside a station zone has no time limit when the last fast fix before it or
the first fast fix after it lies outside the zone. This script tries fix rules WITHOUT
touching the model: each rule is a copy of legs.split_legs or legs.train_stretches with one
changed condition, put in place of the model's function for the run (model.split_legs and
legs.train_stretches are swapped in this process only).

Rules:
  now   the model as it is (through the copy, to show that the copy is faithful)
  A     the review's idea, F5 rule 2 widened: the on fixes from G's last to H's first that are
        placed in one station span more than 180 s, wherever G's last and H's first lie
  B     the same limit as a condition of F5 step 3 (a longer stay in one station is no train
        stretch), rule 2 left as it is
  C180, C240  the whole visit to the zone counts, fast fixes included, limit 180 or 240 s

Parts:
  stays  every stay of a2_station_stay.py and the walks and changes of a4_junction_change.py
         under each rule: the most seconds of a stay published in one trace
  walk   finding 2 traced: which fix keeps rule 2 from firing in the HaMifratz walk
  price  the H1 grid (h1_honest_rides.py and h1_trips.py) under each rule against the model

Run from the repo root (about 3 minutes, the H1 grid runs once per rule):
  flock /tmp/rm-heavy.lock tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/h2_fix_price.py [part ...]
"""
import contextlib
import io
import multiprocessing
import sys

import a2_station_stay as a2
import a4_junction_change as a4
import h1_honest_rides as h1
import hr
import rt
from privacy_ref import legs, model
from privacy_ref.classify import classify, make_runs
from privacy_ref.geo import sign  # noqa: F401
from privacy_ref.legs import station_at

ORIG_SPLIT, ORIG_STRETCHES = legs.split_legs, legs.train_stretches


def mid_tick(infos, k0, k1):
    mean2 = infos[k0].t_ms + infos[k1].t_ms
    return min(range(k0, k1 + 1), key=lambda k: (abs(2 * infos[k].t_ms - mean2), k))


def stop_now(run, g, h, infos, bundle, p):
    """F5 rule 2 as the model has it."""
    ta, tb = infos[g.fixes[-1]].t_ms, infos[h.fixes[0]].t_ms
    if tb - ta > p["f5_station_stop_split_s"] * 1000:
        stop = [k for k in run.fixes if g.fixes[-1] <= k <= h.fixes[0]]
        st = {station_at(bundle, infos[k].pos) for k in stop}
        if len(st) == 1 and None not in st:
            return mid_tick(infos, g.fixes[-1], h.fixes[0])
    return None


def stays(run, g, h, infos, bundle):
    """{station: (first, last)} over the on fixes from G's last to H's first, in the order
    in which the stations are first met."""
    out = {}
    for k in run.fixes:
        if g.fixes[-1] <= k <= h.fixes[0]:
            st = station_at(bundle, infos[k].pos)
            if st is not None:
                out[st] = (out[st][0] if st in out else k, k)
    return out


def stop_a(run, g, h, infos, bundle, p):
    """Rule A: the on fixes from G's last to H's first placed in one station span more than
    the limit. The split tick is the tick from the first to the last of them nearest to the
    mean of their times; the first such station wins."""
    for k0, k1 in stays(run, g, h, infos, bundle).values():
        if infos[k1].t_ms - infos[k0].t_ms > p["f5_station_stop_split_s"] * 1000:
            return mid_tick(infos, k0, k1)
    return None


def stop_c(limit_s):
    def rule(run, g, h, infos, bundle, p):
        """Rule C: as A, but the stay is widened to the whole unbroken visit: the on fixes of
        the run just before and just after it that are placed in the same station."""
        for st, (k0, k1) in stays(run, g, h, infos, bundle).items():
            i0, i1 = run.fixes.index(k0), run.fixes.index(k1)
            while i0 > 0 and station_at(bundle, infos[run.fixes[i0 - 1]].pos) == st:
                i0 -= 1
            while i1 < len(run.fixes) - 1 and station_at(bundle, infos[run.fixes[i1 + 1]].pos) == st:
                i1 += 1
            if infos[run.fixes[i1]].t_ms - infos[run.fixes[i0]].t_ms > limit_s * 1000:
                return mid_tick(infos, k0, k1)
        return None
    return rule


def split_with(stop_rule):
    """legs.split_legs with the station stop rule replaced (the rest is a line by line copy)."""
    def split_legs(run, groups, infos, bundle, p, hits):
        splits = []
        for g, h in zip(groups, groups[1:]):
            if g.direction != h.direction:
                span = [k for k in run.fixes if g.fixes[0] <= k <= h.fixes[-1]]
                best = max(span, key=lambda k: (run.P[k] * g.direction, -k))
                if best in h.fixes and best not in g.fixes:
                    best -= 1
                splits.append(best)
                continue
            best = stop_rule(run, g, h, infos, bundle, p)
            if best is not None:
                splits.append(best)
        bounds = [run.fixes[0]] + [s + 1 for s in splits]
        ends = splits + [run.fixes[-1]]
        out = []
        for first, last in zip(bounds, ends):
            for leg in legs.train_stretches(run, groups, infos, bundle, p, first, last, hits):
                legs._check_progress(leg, run, infos, p, hits)
                out.append(leg)
        return out
    return split_legs


def stretches_b(run, groups, infos, bundle, p, first, last, hits):
    """legs.train_stretches with one more condition (rule B): two moving fixes of different
    groups stay in one leg only when the on fixes between them that are placed in one station
    span at most the limit. The rest is a line by line copy."""
    moving = sorted({k for g in groups for k in g.fixes if first <= k <= last})
    fixes = [k for k in run.fixes if first <= k <= last]
    if not moving:
        return [legs._leg(run, groups, first, last, first, last, fixes, [])]
    member = {}
    for gi, g in enumerate(groups):
        for k in g.fixes:
            member.setdefault(k, set()).add(gi)
    pieces, cur = [], [moving[0]]
    stop_ms = 0
    for a, b in zip(moving, moving[1:]):
        between = [k for k in fixes if a <= k <= b]
        if any(station_at(bundle, infos[k].pos) for k in between):
            stop_ms = 0
        if not (member[a] & member[b]):
            pair_ms = infos[b].t_ms - infos[a].t_ms
            seen = {}
            for k in between:
                st = station_at(bundle, infos[k].pos)
                if st is not None:
                    seen[st] = (seen[st][0] if st in seen else k, k)
            long_stay = any(infos[k1].t_ms - infos[k0].t_ms > p["f5_station_stop_split_s"] * 1000
                            for k0, k1 in seen.values())
            if not long_stay and all(legs._train_step(x, y, run, infos, bundle, p) for x, y in zip(between, between[1:])):
                pass
            elif (not long_stay and stop_ms + pair_ms <= p["f5_track_stop_max_s"] * 1000
                  and legs._track_stop(a, b, between, groups, member, infos, bundle, p)):
                stop_ms += pair_ms
            else:
                pieces.append(cur)
                cur = []
                stop_ms = 0
        cur.append(b)
    pieces.append(cur)
    out = []
    for i, mv in enumerate(pieces):
        leg = legs._leg(run, groups, mv[0], mv[-1], first, last, [k for k in fixes if mv[0] <= k <= mv[-1]], mv)
        leg.outer_first, leg.outer_last = i == 0, i == len(pieces) - 1
        out.append(leg)
    return out


RULES = {"now": (split_with(stop_now), None), "A": (split_with(stop_a), None), "B": (None, stretches_b),
         "C180": (split_with(stop_c(180)), None), "C240": (split_with(stop_c(240)), None)}


def use(rule):
    """Put a rule in place of the model's functions; None puts the model back."""
    split, stretches = RULES[rule] if rule else (None, None)
    model.split_legs = split or ORIG_SPLIT
    legs.train_stretches = stretches or ORIG_STRETCHES


# ---- stays: the privacy side of each rule ---------------------------------------------------

def stays_under(rule):
    """The most platform or home seconds published in one trace, per part of a2 and a4."""
    use(rule)
    seen = []

    def spy(result, labels, ok=("train",)):
        off = rt.off_train(result, labels, ok)
        seen.append(max(off.get("platform", 0), off.get("home", 0)))
        return off

    a2.off_train = a4.off_train = spy
    out = {}
    jobs = (("a2 break", a2.part_break), ("a2 leave", a2.part_leave), ("a2 home", a2.part_home),
            ("a2 sweep", a2.part_sweep), ("a2 random (100 per loss rate)", lambda: a2.part_random(100)),
            ("a4 fixes", a4.part_fixes), ("a4 walk", a4.part_walk))
    for name, job in jobs:
        seen.clear()
        with contextlib.redirect_stdout(io.StringIO()):
            job()
        out[name] = (len(seen), 5 * max(seen), sum(1 for x in seen if x > 37))
    use(None)
    return rule, out


def part_stays():
    print("== stays: per rule, traces run, the most seconds of a stay published in one trace, and how many traces")
    print("   publish more than 185 s of it (a stay of up to 180 s is published on purpose)")
    with multiprocessing.get_context("fork").Pool(4) as pool:
        res = dict(pool.map(stays_under, [None, "A", "B", "C240"], chunksize=1))
    for rule, out in res.items():
        print(f"-- rule {rule or 'the model'}")
        for name, (n, most, over) in out.items():
            print(f"   {name:<30} {n:>4} traces, most {most:>4} s, over the limit: {over}")


# ---- walk: finding 2 traced -----------------------------------------------------------------

def walk_trace(shift_in, shift_out, speed=1.4):
    p_in0, p_out0 = a4.PLACES["hamifratz"]
    p_in = hr.Path(a4._cut(p_in0, 0.0, p_in0.length - shift_in)) if shift_in else p_in0
    p_out = hr.Path(a4._cut(p_out0, shift_out, p_out0.length)) if shift_out else p_out0
    tr = rt.Trace()
    a, b = p_in.pos(0.0), p_out.pos(p_out.length)
    tr.stay(a[0], a[1], 6, 60, "platform0")
    stops = [(s, 45) for s, _ in p_in.station_stops()[1:-1] if s < p_in.length - 800]
    tr.run(p_in, rt.kinematics(p_in.length, 30.0, stops=stops), 4, "train")
    end, start = p_in.pos(p_in.length), p_out.pos(0.0)
    tr.stay(end[0], end[1], 8, 15, "platform")
    tr.walk_straight((end[0], end[1], 8), (start[0], start[1], 8), speed, "platform")
    tr.stay(start[0], start[1], 8, 60, "platform")
    stops = [(s, 45) for s, _ in p_out.station_stops()[1:-1] if s > 800]
    tr.run(p_out, rt.kinematics(p_out.length, 30.0, stops=stops), 4, "train")
    tr.stay(b[0], b[1], 6, 60, "platform9")
    return tr.recording()


def part_walk():
    print("== walk: finding 2, the HaMifratz walk between the platforms at 1.4 m/s, fix by fix")
    p = rt.PARAMS["filter"]
    for shift_in in (0, 100, 200, 300, 400):
        for shift_out in (0, 100, 200, 300, 400):
            rec, labels = walk_trace(shift_in, shift_out)
            use(None)
            r = rt.run_filter(rec)
            plat = rt.off_train(r, labels).get("platform", 0)
            if plat <= 37:
                continue
            print(f"-- train stops {shift_in} m short, the next is boarded {shift_out} m on: rides {rt.pairs(r)}, "
                  f"{plat} platform samples ({5 * plat} s)")
            infos = classify(rec, rt.BUNDLE, p, set())
            run = next(x for x in make_runs(infos, rt.BUNDLE, p, set()) if labels.index("platform") in x.fixes)
            groups = legs.moving_groups(run, infos, p, set())
            first, last = labels.index("platform"), len(labels) - 1 - labels[::-1].index("platform")
            g = max((x for x in groups if x.fixes[-1] <= first + 2), key=lambda x: x.fixes[-1])
            h = min((x for x in groups if x.fixes[0] >= last - 2), key=lambda x: x.fixes[0])
            ga, hb = g.fixes[-1], h.fixes[0]
            print(f"   G's last fast fix: tick {ga} at {fmt(infos[ga])}; H's first fast fix: tick {hb} at {fmt(infos[hb])}; "
                  f"{(infos[hb].t_ms - infos[ga].t_ms) // 1000} s apart; groups between them: "
                  f"{sum(1 for x in groups if ga < x.fixes[0] and x.fixes[-1] < hb)}")
            between = [k for k in run.fixes if ga <= k <= hb]
            out = [k for k in between if station_at(rt.BUNDLE, infos[k].pos) is None]
            print(f"   on fixes from G's last to H's first: {len(between)}, placed in no station: {len(out)}"
                  + (f", the first at tick {out[0]} ({fmt(infos[out[0]])}, label {labels[out[0]]})" if out else ""))
            for k in out[:6]:
                print(f"      tick {k} {labels[k]:<9} {fmt(infos[k])}")
            jumps = [(x, y) for x, y in zip(between, between[1:]) if infos[y].speed < 8 and labels[y] == "platform"
                     and abs(run.P[y] - run.P[x]) / ((infos[y].t_ms - infos[x].t_ms) / 1000.0) >= 8]
            print(f"   steps of the walk that advance at 8 m/s or more along the track (a train step by the rule): {len(jumps)}")
            for x, y in jumps[:4]:
                print(f"      tick {x} {fmt(infos[x])} to tick {y} {fmt(infos[y])}: P {run.P[x]:.0f} to {run.P[y]:.0f}")
            stay = stays(run, g, h, infos, rt.BUNDLE)
            print("   stay per station (rule A looks at this): "
                  + ", ".join(f"{st} {(infos[k1].t_ms - infos[k0].t_ms) // 1000} s" for st, (k0, k1) in stay.items()))
            for rule in ("A", "B", "C240"):
                use(rule)
                r2 = rt.run_filter(rec)
                print(f"   rule {rule}: rides {rt.pairs(r2)}, platform samples {rt.off_train(r2, labels).get('platform', 0)}")
            use(None)


def fmt(info):
    return f"{info.pos[0]} m {info.pos[1]:.0f} ({station_at(rt.BUNDLE, info.pos) or 'no station'}, speed {info.speed})"


# ---- price: the H1 grid under each rule -----------------------------------------------------

def part_price():
    print("== price: the H1 grid under each rule. Only rows where a rule differs from the model are listed.")
    parts = h1.all_parts()
    names = list(parts)
    use(None)
    base = h1.run_parts(names, parts, show=False)
    n_rows = sum(len(rows) for rows in base.values())
    n = sum(len(res) for name, rows in base.items() for row, res in rows.items() if not row.startswith("all routes"))
    print(f"   grid: {n} honest rides in {n_rows} rows")
    for rule in ("now", "A", "B", "C180", "C240"):
        use(rule)
        got = h1.run_parts(names, parts, show=False)
        use(None)
        diff = [(name, row) for name in names for row in base[name]
                if [r[:5] for r in got[name][row]] != [r[:5] for r in base[name][row]]]
        rides = sum(sum(1 for x, y in zip(got[name][row], base[name][row]) if x[:5] != y[:5])
                    for name, row in diff if not row.startswith("all routes"))
        print(f"-- rule {rule}: {len(diff)} rows differ, {rides} rides")
        for name, row in diff:
            print(f"   {name}: {row}")
            print(f"      model   {hr.tally(base[name][row])}")
            print(f"      rule {rule:<3}{hr.tally(got[name][row])}")


PARTS = {"stays": part_stays, "walk": part_walk, "price": part_price}

if __name__ == "__main__":
    for name in sys.argv[1:] or PARTS:
        PARTS[name]()
