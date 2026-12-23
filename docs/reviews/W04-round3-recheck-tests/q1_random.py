"""Question 1: random stays against rule A (F5 rule 2 as fixed).

Each trace: a train or a car from a station A, at least 6 km, to a place in or at the edge of
the zone of a station S, a stay there with a random mix of what a phone can do, and on to a
station B at least 6 km farther (or back to A). Tick level, on the real bundle.

Three checks per trace:
  rule   for every pair of consecutive moving groups with one direction, rule A written from
         SPEC.md (rc.my_rule_a, own zone lookup) against legs._station_stop: same split tick
  stand  from the output alone (rc.stand_spans): no ride holds two gps samples placed in one
         station more than 180 s apart without a fast gps sample between them
  stay   by ground truth: how many seconds of the stay are in the rides, as gps samples

Usage: q1_random.py [first seed] [count] [procs]     (default 1000 4000 4)
"""
from __future__ import annotations

import collections
import math
import multiprocessing
import random
import sys

import rc
from rc import MERGED, P, RAW, beside
from privacy_ref import legs
from privacy_ref.classify import classify, make_runs

LINE_ZONES = collections.defaultdict(list)  # line: [(lo, hi, m, station)]
for _sid, _ln, _lo, _hi, _m in rc.ZONES:
    LINE_ZONES[_ln].append((_lo, _hi, _m, _sid))
for _v in LINE_ZONES.values():
    _v.sort()

STAYS = (60, 120, 150, 170, 180, 185, 190, 200, 240, 300, 420, 600, 900, 1800)
WINDOWS = (0.0, 50.0, 150.0, 400.0, 1000.0, 3000.0)
MODES = ("plain", "plain", "no_speed", "dark", "rejected", "slow_field")


def pick_place(rng):
    """(line, d, m_from, zone of S, m_to) with 6 km or more on each side of S on one line."""
    while True:
        line = rng.choice(sorted(LINE_ZONES))
        zs = LINE_ZONES[line]
        i = rng.randrange(len(zs))
        lo, hi, m, sid = zs[i]
        before = [z for z in zs if z[2] <= m - 6000]
        after = [z for z in zs if z[2] >= m + 6000]
        if not before or not after:
            continue
        a, b = before[-1], after[0]
        if rng.random() < 0.5:
            return line, 1, a[2], (lo, hi, m, sid), b[2]
        return line, -1, b[2], (lo, hi, m, sid), a[2]


def profile(m_from, m_to, cruise, v0=0.0, accel=0.6, brake=0.6):
    """[(m, v)] per second from m_from to a stop at m_to."""
    d = 1 if m_to >= m_from else -1
    total = abs(m_to - m_from)
    s, v, out = 0.0, v0, []
    while s < total - 0.05:
        allowed = math.sqrt(2 * brake * max(0.0, total - s))
        v = max(min(v + accel, cruise, allowed), 0.6)
        s = min(total, s + v)
        out.append((m_from + d * s, v if s < total else 0.0))
    return out


def scenario(seed):
    rng = random.Random(seed)
    line, d, m_from, (lo, hi, m_st, sid), m_to = pick_place(rng)
    tk = rc.privacy_ref.synth.Ticks(RAW)
    labels, note = [], {"seed": seed, "line": line, "station": sid, "d": d}

    def fix(m, lateral, label, speed=0.0, acc=8.0, **kw):
        lat, lon = beside(RAW, line, m, lateral)
        tk.fix(lat, lon, acc=acc, speed=speed, **kw)
        labels.append(label)

    def none(label, **kw):
        tk.none(**kw)
        labels.append(label)

    # where the stay is
    where = rng.choice(("platform", "platform", "in", "edge_in", "edge_in", "edge_out", "end"))
    edge = lo if rng.random() < 0.5 else hi
    inward = 1 if edge == lo else -1
    if where == "platform":
        m_stay = m_st + rng.uniform(-40, 40)
    elif where == "in":
        m_stay = rng.uniform(lo + 5, hi - 5)
    elif where == "edge_in":
        m_stay = edge + inward * rng.choice((0.5, 3.0, 10.0, 30.0))
    elif where == "edge_out":
        m_stay = edge - inward * rng.choice((0.5, 3.0, 10.0, 30.0))
    else:  # the end of the line, when the zone reaches it
        m_stay = hi if hi >= RAW.by_id[line].length_m - 1 else lo if lo <= 1 else m_st
    m_stay = min(max(m_stay, 0.0), RAW.by_id[line].length_m)
    truth_in = lo <= m_stay <= hi
    lateral = rng.choice((0.0, 6.0, 8.0, 25.0, 45.0, 70.0, 95.0)) * rng.choice((-1, 1))
    car = abs(lateral) > 10 or rng.random() < 0.3
    cruise = rng.uniform(13, 22) if car else rng.uniform(22, 36)
    move_lat = lateral if car else rng.choice((4.0, 6.0))
    stay_s = rng.choice(STAYS)
    back = rng.random() < 0.15
    note.update(where=where, m_stay=round(m_stay, 1), lateral=lateral, stay_s=stay_s, truth_in=truth_in,
                back=back, car=car)

    def travel(prof, mode, window, near, phase):
        """Ticks of a moving stretch; mode applies within `window` metres of the place `near`."""
        for i in range(phase, len(prof), 5):
            m, v = prof[i]
            how = mode if abs(m - near) <= window else "plain"
            if how == "dark":
                none("move")
            elif how == "rejected":
                fix(m, move_lat, "move", speed=round(v, 2), acc=60.0)
            elif how == "no_speed":
                fix(m, move_lat, "move", speed=-1)
            elif how == "slow_field":
                fix(m, move_lat, "move", speed=round(min(v, 5.0), 2))
            else:
                fix(m, move_lat, "move", speed=round(v, 2))

    phase = rng.randrange(5)
    for _ in range(12):
        fix(m_from, move_lat, "start")
    mode_in, win_in = rng.choice(MODES), rng.choice(WINDOWS)
    kin = {"accel": 3.0, "brake": 3.0} if car else {}
    travel(profile(m_from, m_stay, cruise, **kin), mode_in, win_in, m_stay, phase)

    # the stay. gentle: at most a mild mix, so that F5 step 3 keeps the stay and only rule A
    # can cut it; wild: anything at once.
    gentle = rng.random() < 0.6
    if gentle:
        sigma = rng.choice((0.0, 0.0, 3.0))
        alt_kind = rng.choice(("none", "none", "none", "in60", "in150", "out_edge", "out_far", "next_zone", "side"))
        p_alt, periodic = 0.5, 2
        p_lost = rng.choice((0.0, 0.0, 0.1, 0.3))
        p_rej = rng.choice((0.0, 0.0, 0.2))
        p_off, p_gap = 0.0, 0.0
        p_band = rng.choice((0.0, 0.0, 0.1))
        p_stale = rng.choice((0.0, 0.0, 0.1))
        speed_kind = rng.choice(("zero", "zero", "missing", "small", "fast_some"))
        block = None
    else:
        sigma = rng.choice((0.0, 0.0, 3.0, 10.0, 25.0))
        alt_kind = rng.choice(("none", "none", "in60", "in150", "out_edge", "out_far", "next_zone", "side"))
        p_alt = rng.choice((0.1, 0.5, 0.5)) if alt_kind != "none" else 0.0
        periodic = rng.choice((0, 0, 1, 2, 6))  # the other place every n ticks, 0: by chance
        p_lost = rng.choice((0.0, 0.0, 0.1, 0.5, 0.9))
        p_rej = rng.choice((0.0, 0.0, 0.1, 0.5))
        p_off = rng.choice((0.0, 0.0, 0.0, 0.05, 0.3))
        p_band = rng.choice((0.0, 0.0, 0.0, 0.1))
        p_gap = rng.choice((0.0, 0.0, 0.0, 0.05))
        p_stale = rng.choice((0.0, 0.0, 0.0, 0.1))
        speed_kind = rng.choice(("zero", "zero", "missing", "small", "fast_some", "fast_all"))
        block = rng.choice((None, None, "lost", "rejected", "off"))  # one long block in the middle
    n = stay_s // 5
    b0, b1 = sorted((rng.randrange(n + 1), rng.randrange(n + 1)))
    out_edge = edge - inward * rng.choice((5.0, 30.0, 60.0))
    nxt = [z for z in LINE_ZONES[line] if z[3] != sid and (abs(z[0] - m_stay) < 1500 or abs(z[1] - m_stay) < 1500)]
    note.update(gentle=gentle, sigma=sigma, alt=alt_kind, p_alt=p_alt, periodic=periodic, p_lost=p_lost,
                p_rej=p_rej, p_off=p_off, speed=speed_kind, block=block, mode_in=mode_in, win_in=win_in)
    quiet = 0  # ticks in a row without an on fix; a gentle stay allows two
    for i in range(n):
        gap = {"gap_ms": rng.choice((10000, 20000, 40000, 90000))} if rng.random() < p_gap else {}
        if block and b0 <= i < b1:
            if block == "lost":
                none("stay", **gap)
            elif block == "rejected":
                fix(m_stay, lateral, "stay", acc=60.0, **gap)
            else:
                fix(m_stay, 160.0 if lateral >= 0 else -160.0, "stay", **gap)
            continue
        calm = gentle and quiet >= 2  # force a plain fix
        if not calm and rng.random() < p_lost:
            none("stay", **gap)
            quiet += 1
            continue
        use_alt = alt_kind != "none" and ((i % periodic == 0) if periodic else rng.random() < p_alt)
        m, lt = m_stay + rng.gauss(0, sigma), lateral + rng.gauss(0, sigma)
        if use_alt:
            if alt_kind == "in60":
                m = m_stay + inward * 60
            elif alt_kind == "in150":
                m = m_stay + inward * 150
            elif alt_kind == "out_edge":
                m = out_edge
            elif alt_kind == "out_far":
                m = edge - inward * 400
            elif alt_kind == "next_zone" and nxt:
                z = nxt[0]
                m = z[0] + 20 if abs(z[0] - m_stay) < abs(z[1] - m_stay) else z[1] - 20
            elif alt_kind == "side":
                lt = -lateral if lateral else 60.0
        m = min(max(m, 0.0), RAW.by_id[line].length_m)
        sp = {"zero": 0.0, "missing": -1, "small": round(rng.uniform(0, 3), 2),
              "fast_some": round(rng.uniform(8, 12), 2) if rng.random() < 0.1 else 0.0,
              "fast_all": round(rng.uniform(8, 12), 2)}[speed_kind]
        if not calm and rng.random() < p_rej:
            fix(m, lt, "stay", speed=sp, acc=60.0, **gap)
        elif not calm and rng.random() < p_off:
            fix(m, 170.0, "stay", speed=sp, **gap)
        elif not calm and rng.random() < p_band:
            fix(m, 104.0, "stay", speed=sp, **gap)
        elif not calm and rng.random() < p_stale:
            fix(m, lt, "stay", speed=sp, age_ms=6000, **gap)
        else:
            fix(m, lt, "stay", speed=sp, acc=rng.choice((8.0, 8.0, 20.0, 45.0)), **gap)
            quiet = 0
            continue
        quiet += 1

    mode_out, win_out = rng.choice(MODES), rng.choice(WINDOWS)
    note.update(mode_out=mode_out, win_out=win_out)
    goal = m_from if back else m_to
    travel(profile(m_stay, goal, cruise, **kin), mode_out, win_out, m_stay, rng.randrange(5))
    for _ in range(12):
        fix(goal, move_lat, "end")
    return tk.recording(rc.GEOM), labels, note


def check(seed):
    rec, labels, note = scenario(seed)
    res = rc.run(rec)
    out = {"seed": seed, "note": note, "status": res["status"], "rides": rc.pairs(res)}
    # rule: own rule A against the model's, pair by pair
    hits = set()
    infos = classify(rec, MERGED, P, hits)
    runs = make_runs(infos, MERGED, P, hits)
    t_ms = [i.t_ms for i in infos]
    n_pairs = n_split = 0
    bad = []
    for run in runs:
        groups = legs.moving_groups(run, infos, P, hits)
        for g, h in zip(groups, groups[1:]):
            if g.direction != h.direction:
                continue
            n_pairs += 1
            fixes = [k for k in run.fixes if g.fixes[-1] <= k <= h.fixes[0]]
            mine = rc.my_rule_a(fixes, t_ms, lambda k: rc.my_station(*infos[k].pos))
            theirs = legs._station_stop(run, g, h, infos, MERGED, P)
            n_split += theirs is not None
            if mine != theirs:
                bad.append((g.fixes[-1], h.fixes[0], mine, theirs))
    out.update(pairs=n_pairs, splits=n_split, rule_bad=bad)
    # stand: from the output alone
    spans = rc.stand_spans(res, rec)
    out["stand_ms"] = max((s[0] for s in spans), default=0)
    out["stand"] = max(spans, default=None)
    # stay: by ground truth
    gps = rc.published(res, labels, "stay", "gps")
    out["stay_gps_ticks"] = gps
    out["stay_all_ticks"] = rc.published(res, labels, "stay")
    stay_t = [rec["ticks"][s["tick"]]["t_ms"] for r in res["rides"] for s in r["samples"]
              if labels[s["tick"]] == "stay" and s["loc_source"] == "gps"]
    out["stay_gps_span_s"] = (max(stay_t) - min(stay_t)) / 1000 if stay_t else 0
    return out


def main():
    first = int(sys.argv[1]) if len(sys.argv) > 1 else 1000
    count = int(sys.argv[2]) if len(sys.argv) > 2 else 4000
    procs = int(sys.argv[3]) if len(sys.argv) > 3 else 4
    seeds = range(first, first + count)
    with multiprocessing.get_context("fork").Pool(procs) as pool:
        rows = pool.map(check, seeds, chunksize=25)
    err = [r for r in rows if r["status"] != "ok"]
    with_ride = [r for r in rows if r["rides"]]
    print(f"traces {len(rows)}, status not ok {len(err)}, with a ride {len(with_ride)}, "
          f"pairs of one direction {sum(r['pairs'] for r in rows)}, rule A splits {sum(r['splits'] for r in rows)}")
    bad = [r for r in rows if r["rule_bad"]]
    print(f"rule: traces where the own rule A and the model differ: {len(bad)}")
    for r in bad[:10]:
        print("   ", r["seed"], r["rule_bad"][:3])
    over = sorted((r for r in rows if r["stand_ms"] > 180000), key=lambda r: -r["stand_ms"])
    print(f"stand: rides with more than 180 s in one station without a fast fix between: {len(over)}")
    for r in over[:15]:
        print("   ", r["seed"], r["stand"], r["rides"], {k: r["note"][k] for k in ("station", "where", "stay_s", "speed", "back", "alt")})
    at = collections.Counter(min(r["stand_ms"] // 30000 * 30, 210) for r in with_ride)
    print("stand: longest per trace with a ride, by 30 s:", sorted(at.items()))
    # the stay by ground truth
    long_stay = [r for r in rows if r["note"]["truth_in"] and r["stay_gps_span_s"] > 185]
    print(f"stay: true place in the zone, gps samples of the stay over more than 185 s in the rides: {len(long_stay)}")
    by = collections.Counter(r["note"]["speed"] for r in long_stay)
    print("    by speed field of the stay:", dict(by))
    for r in sorted(long_stay, key=lambda r: -r["stay_gps_span_s"])[:12]:
        print("   ", r["seed"], r["stay_gps_span_s"], r["stay_gps_ticks"], r["rides"], r["stand_ms"] // 1000,
              {k: r["note"][k] for k in ("station", "where", "stay_s", "speed", "back", "alt", "sigma", "gentle")})
    out_stay = [r for r in rows if not r["note"]["truth_in"] and r["stay_gps_span_s"] > 185]
    print(f"stay: true place just outside the zone, more than 185 s in the rides: {len(out_stay)}; "
          f"longest {max((r['stay_gps_span_s'] for r in out_stay), default=0)} s")
    for r in sorted(out_stay, key=lambda r: -r["stay_gps_span_s"])[:6]:
        print("   ", r["seed"], r["stay_gps_span_s"], r["stay_gps_ticks"], r["rides"], r["stand_ms"] // 1000,
              {k: r["note"][k] for k in ("station", "where", "m_stay", "stay_s", "speed", "back", "alt", "sigma")})
    kept = [r for r in rows if r["note"]["truth_in"] and r["stay_gps_ticks"] and r["note"]["stay_s"] <= 180]
    print(f"control: stays of up to 180 s in the zone with gps samples in a ride: {len(kept)}")


if __name__ == "__main__":
    main()
