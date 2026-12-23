"""W04 round 3 review, S2a part H3: the price of a fix for finding 6 (a slow way into a station
zone cuts the ride), tried as copies outside the model. Nothing in the model is changed.

Variants (all on top of rule A of h2_fix_price.py, the fix for finding 1):
  now      the model as it is
  A        rule A alone
  in       A plus the way in between two moving fixes a and b of different groups: the on fixes
           from a to c, the first one placed in a station zone, may be slow when they meet the
           track stop conditions (in sight, on a's line and close to the track, the time from a
           to c plus the track stops since the last station at most 480 s, no zone touched
           before c, same direction on both sides); from c to b every step is a train step
  in+end   the same, and a leg whose last moving fix lies outside every zone is drawn out to
           the first on fix in a zone after it under the same conditions (the last arrival)
  out      in+end plus the mirror image on the way out: from the last on fix in a zone to b,
           and a leg's start drawn back to the last on fix in a zone before its first moving fix

Parts:
  entry    the H1 parts `entry` and `hold` under each variant: what comes back
  grid     the whole H1 grid under in+end against the model: rows that change
  attack   privacy: a car, a bike and a walk beside the track into a zone, a break of journey,
           a home within 40 m of the track near a zone, the combination with rule A
  leave    privacy of the way out: a train rider who walks out of the station along the track

Run from the repo root (entry about 60 s, grid about 90 s, attack and leave about 30 s each):
  flock /tmp/rm-heavy.lock tools/privacy_ref/.venv/bin/python docs/reviews/W04-round3-tests/h3_way_in.py [part ...]
"""
import multiprocessing
import sys

import h1_honest_rides as h1
import h2_fix_price as h2
import hr
import rt
from privacy_ref import legs, model
from privacy_ref.legs import station_at
from privacy_ref.properties import check_invariants
from rt import Path, Trace, kinematics

HOF, ATLIT, BIN, CAES, HAD, NET = 38821.0, 50138.0, 70688.0, 73967.0, 81678.0, 95438.0
Z0, Z1 = 70298.0, 71175.0  # the Binyamina zone
PLAT0 = 70598.0  # 300 m inside: where the platform starts
VARIANTS = ("now", "A", "in", "in+end", "out")
PHASES = range(5)


def _slow_ok(ks, open_ks, line, infos, bundle, p):
    """The track stop conditions for the on fixes ks (in order): in sight, every usable fix
    from the first to the last is an on fix on `line` close to the track, and the stretch of
    the line over the fixes open_ks (the ones outside the zone) touches no station zone."""
    if any(infos[y].t_ms - infos[x].t_ms > p["f4_max_fix_gap_s"] * 1000 for x, y in zip(ks, ks[1:])):
        return False
    for info in infos[ks[0]:ks[-1] + 1]:
        if info.f1_ok and (info.cls != "on" or info.pos[0] != line or info.d > legs._track_stop_d(info, p)):
            return False
    ms = [infos[k].pos[1] for k in open_ks]
    lo, hi = min(ms), max(ms)
    return not any(on["line"] == line and on["zone_m"][0] <= hi and lo <= on["zone_m"][1]
                   for st in bundle.stations for on in st.on)


def stretches(way_in, end, way_out):
    """legs.train_stretches with the way in (and out). The rest is a line by line copy."""
    def train_stretches(run, groups, infos, bundle, p, first, last, hits):
        moving = sorted({k for g in groups for k in g.fixes if first <= k <= last})
        fixes = [k for k in run.fixes if first <= k <= last]
        if not moving:
            return [legs._leg(run, groups, first, last, first, last, fixes, [])]
        member = {}
        for gi, g in enumerate(groups):
            for k in g.fixes:
                member.setdefault(k, set()).add(gi)
        cap = p["f5_track_stop_max_s"] * 1000
        pieces, cur = [], [moving[0]]
        stop_ms = 0
        ms_at = {moving[0]: 0}  # the track stop time used up when the leg reaches a moving fix
        for a, b in zip(moving, moving[1:]):
            between = [k for k in fixes if a <= k <= b]
            before = stop_ms
            zone = [i for i, k in enumerate(between) if station_at(bundle, infos[k].pos)]
            if zone:
                stop_ms = 0
            if not (member[a] & member[b]):
                pair_ms = infos[b].t_ms - infos[a].t_ms
                same_dir = groups[max(member[a])].direction == groups[min(member[b])].direction
                if all(legs._train_step(x, y, run, infos, bundle, p) for x, y in zip(between, between[1:])):
                    pass
                elif (stop_ms + pair_ms <= cap
                      and legs._track_stop(a, b, between, groups, member, infos, bundle, p)):
                    stop_ms += pair_ms
                elif way_in and zone and same_dir and (
                        out_ms := _pair(between, zone, before, run, infos, bundle, p, cap, way_out)) is not None:
                    stop_ms = out_ms  # a slow way out counts toward the next track stop
                else:
                    pieces.append(cur)
                    cur = []
                    stop_ms = 0
            cur.append(b)
            ms_at[b] = stop_ms
        pieces.append(cur)
        out = []
        for i, mv in enumerate(pieces):
            lo, hi = mv[0], mv[-1]
            if end and station_at(bundle, infos[hi].pos) is None:
                nxt = pieces[i + 1][0] if i + 1 < len(pieces) else last + 1
                tail = [k for k in fixes if hi <= k < nxt]
                c = next((n for n, k in enumerate(tail) if station_at(bundle, infos[k].pos)), None)
                if (c and ms_at[hi] + infos[tail[c]].t_ms - infos[hi].t_ms <= cap
                        and _slow_ok(tail[:c + 1], tail[:c], infos[hi].pos[0], infos, bundle, p)):
                    hi = tail[c]
            if way_out and station_at(bundle, infos[lo].pos) is None:
                prv = pieces[i - 1][-1] if i else first - 1
                head = [k for k in fixes if prv < k <= lo]
                c = next((n for n in range(len(head) - 1, -1, -1) if station_at(bundle, infos[head[n]].pos)), None)
                if (c is not None and c < len(head) - 1 and infos[lo].t_ms - infos[head[c]].t_ms <= cap
                        and _slow_ok(head[c:], head[c + 1:], infos[lo].pos[0], infos, bundle, p)):
                    lo = head[c]
            leg = legs._leg(run, groups, lo, hi, first, last, [k for k in fixes if lo <= k <= hi], mv)
            leg.outer_first, leg.outer_last = i == 0, i == len(pieces) - 1
            out.append(leg)
        return out
    return train_stretches


def _pair(between, zone, before, run, infos, bundle, p, cap, way_out):
    """a to c (the first on fix in a zone): train steps, or the way in. c to c2 (the last on
    fix in a zone): train steps. c2 to b: train steps, or the way out when that is allowed.
    Returns None when the pair is no train stretch, else the milliseconds of a slow way out."""
    i, j = zone[0], zone[-1]
    a, b = between[0], between[-1]

    def train(ks):
        return all(legs._train_step(x, y, run, infos, bundle, p) for x, y in zip(ks, ks[1:]))

    if not train(between[i:j + 1]):
        return None
    if not train(between[:i + 1]):
        if i == 0 or before + infos[between[i]].t_ms - infos[a].t_ms > cap:
            return None
        if not _slow_ok(between[:i + 1], between[:i], infos[a].pos[0], infos, bundle, p):
            return None
    if train(between[j:]):
        return 0
    out_ms = infos[b].t_ms - infos[between[j]].t_ms
    if not way_out or out_ms > cap or not _slow_ok(between[j:], between[j + 1:], infos[b].pos[0], infos, bundle, p):
        return None
    return out_ms


RULES = {"now": (None, None), "A": (h2.split_with(h2.stop_a), None),
         "in": (h2.split_with(h2.stop_a), stretches(True, False, False)),
         "in+end": (h2.split_with(h2.stop_a), stretches(True, True, False)),
         "out": (h2.split_with(h2.stop_a), stretches(True, True, True))}


def use(variant):
    split, st = RULES[variant or "now"]
    model.split_legs = split or h2.ORIG_SPLIT
    legs.train_stretches = st or h2.ORIG_STRETCHES


# ---- honest rides ----------------------------------------------------------------------------

def family(row):
    """Rows of the H1 parts gathered into the lines of the review."""
    if row.startswith(("station on the way", "one stretch")):
        return row.split(":")[0] + ", " + row.rsplit("then ", 1)[1]
    if row.startswith("slow way out"):
        return row.split(" until")[0]
    return row


def honest(variant, names):
    use(variant)
    parts = h1.all_parts()
    got = h1.run_parts(names, parts, show=False)
    use(None)
    return got


def part_entry():
    print("== entry: the H1 parts `entry` and `hold` under each variant (families of rows; all 5 tick phases)")
    res = {v: honest(v, ["entry", "hold"]) for v in VARIANTS}
    for name in ("entry", "hold"):
        fams = {}
        for row in res["now"][name]:
            fams.setdefault(family(row), []).append(row)
        for fam, rows in fams.items():
            tallies = {v: [r for row in rows for r in res[v][name][row]] for v in VARIANTS}
            if all([r[:5] for r in tallies[v]] == [r[:5] for r in tallies["now"]] for v in VARIANTS):
                continue
            print(f"-- {name}: {fam}")
            for v in VARIANTS:
                print(f"   {v:<7} {hr.tally(tallies[v])}")
    for v in VARIANTS:
        every = [r for name in ("entry", "hold") for rows in res[v][name].values() for r in rows]
        print(f"   all {len(every)} rides, {v:<7} {hr.tally(every)}")


def part_grid():
    print("== grid: the whole H1 grid under A and under in+end against the model, rows that differ")
    parts = h1.all_parts()
    names = list(parts)
    base = honest("now", names)
    for v in ("A", "in+end"):
        got = honest(v, names)
        better = worse = 0
        order = {"whole": 0, "split": 1, "shortened": 2, "lost": 3, "merged": 1}
        lines = []
        for name in names:
            for row in base[name]:
                if row.startswith("all routes"):
                    continue
                pairs = list(zip(got[name][row], base[name][row]))
                up = sum(1 for x, y in pairs if (order[x[0]], -x[2]) < (order[y[0]], -y[2]))
                down = sum(1 for x, y in pairs if (order[x[0]], -x[2]) > (order[y[0]], -y[2]))
                better += up
                worse += down
                if down:
                    lines.append(f"   worse, {name}: {row}\n      model  {hr.tally(base[name][row])}\n      {v:<6} {hr.tally(got[name][row])}")
        print(f"-- {v}: {better} rides better off than under the model, {worse} worse off")
        for ln in lines:
            print(ln)
        for name in names:
            a = [r for row, rs in base[name].items() if not row.startswith("all routes") for r in rs]
            b = [r for row, rs in got[name].items() if not row.startswith("all routes") for r in rs]
            if [r[:5] for r in a] != [r[:5] for r in b]:
                print(f"   {name:<9} model  {hr.tally(a)}\n   {'':<9} {v:<6} {hr.tally(b)}")


# ---- privacy ---------------------------------------------------------------------------------

def mover(tr, m_from, m_to, speed, label, lateral=20.0, acc=8.0, fix_speed=None):
    """Move along the coast line at a steady speed, one state per second."""
    n = max(1, int(abs(m_to - m_from) / speed))
    for k in range(1, n + 1):
        m = m_from + (m_to - m_from) * k / n
        tr.add(("coast", m, lateral, speed if fix_speed is None else fix_speed, acc), label)
    return n


def car(tr, m_from, m_to, label="car", lateral=20.0, stops=(), limits=(), slow_label="slow", v_end=0.0, v0=0.0):
    """A car beside the coast line; seconds below 8 m/s outside the stands get slow_label."""
    path = Path([("coast", m_from, m_to)])
    prof = kinematics(path.length, 17.0, stops=[(path.s_of("coast", m), t) for m, t, _ in stops],
                      limits=[(path.s_of("coast", a), path.s_of("coast", b), v) for a, b, v in limits],
                      accel=2.0, brake=2.5, v0=v0, v_end=v_end)
    at = {round(path.s_of("coast", m), 2): lab for m, _, lab in stops}
    for s, v in prof:
        line, m = path.pos(s)
        lab = at.get(round(s, 2)) if v == 0.0 else None
        tr.add((line, m, lateral, v, 8.0), lab or (label if v >= 8.0 else slow_label))


def train_on(tr, m_from, phase_stops=(CAES, HAD)):
    path = Path([("coast", m_from, NET)])
    stops = [(path.s_of("coast", m), 45) for m in phase_stops]
    tr.run(path, kinematics(path.length, 36.0, stops=stops), 4, "train")
    tr.stay("coast", NET, 6, 60, "platform9")


def t_car_slow(ph, d, v, inside=100.0):
    """A car from the Atlit zone to Hadera that is slower than 8 m/s from d metres before the
    Binyamina zone until `inside` metres into it."""
    tr = Trace(phase=ph)
    tr.stay("coast", ATLIT, 20, 30, "parked")
    car(tr, ATLIT, HAD, limits=((Z0 - d, Z0 + inside, v),))
    tr.stay("coast", HAD, 20, 60, "parked")
    return tr.recording()


def t_walk_in(ph, d, speed, wait, then, lateral=20.0, board=None):
    """A car from the Atlit zone drops the person d metres before the Binyamina zone; the
    person goes on along the track at `speed` to the boarding point, waits and goes on by
    train (from the platform start) or by car (from 30 m inside the zone)."""
    tr = Trace(phase=ph)
    tr.stay("coast", ATLIT, 20, 30, "parked")
    car(tr, ATLIT, Z0 - d)
    board = board if board is not None else (PLAT0 if then == "train" else Z0 + 30.0)
    mover(tr, Z0 - d, board, speed, "walk", lateral)
    tr.stay("coast", board, lateral if then == "car" else 8, wait, "wait")
    if then == "train":
        train_on(tr, board)
    else:
        car(tr, board, HAD)
        tr.stay("coast", HAD, 20, 60, "parked")
    return tr.recording()


def t_home_stop(ph, d, stay, lateral, leave):
    """A car from the Atlit zone stops at a home d metres before the Binyamina zone, `lateral`
    metres from the track, and goes on: by car at once fast, or on foot into the zone and by
    car from 30 m inside it."""
    tr = Trace(phase=ph)
    tr.stay("coast", ATLIT, 20, 30, "parked")
    if leave == "car":
        car(tr, ATLIT, HAD, lateral=lateral, stops=((Z0 - d, stay, "home"),))
    else:
        car(tr, ATLIT, Z0 - d, lateral=lateral)
        tr.stay("coast", Z0 - d, lateral, stay, "home")
        mover(tr, Z0 - d, Z0 + 30.0, 1.4, "walk", lateral)
        tr.stay("coast", Z0 + 30.0, lateral, 20, "wait")
        car(tr, Z0 + 30.0, HAD, lateral=lateral)
    tr.stay("coast", HAD, 20, 60, "parked")
    return tr.recording()


def t_home_end(ph, d, lateral, how, after=300):
    """A car from Hof HaCarmel (through the Atlit zone) comes home d metres before the
    Binyamina zone and stays. how: "stay" (every fix at the home), "drift" (one fix after
    `after` s lies 10 m inside the zone), "walk" (after `after` s the person walks into the
    zone and stays 40 m inside it)."""
    tr = Trace(phase=ph)
    tr.stay("coast", HOF, 20, 30, "parked")
    car(tr, HOF, Z0 - d, lateral=lateral)
    tr.stay("coast", Z0 - d, lateral, after, "home")
    if how == "drift":
        tr.stay("coast", Z0 + 10.0, lateral, 5, "home")
        tr.stay("coast", Z0 - d, lateral, 900, "home")
    elif how == "walk":
        mover(tr, Z0 - d, Z0 + 40.0, 1.4, "walk", lateral)
        tr.stay("coast", Z0 + 40.0, lateral, 900, "inside")
    else:
        tr.stay("coast", Z0 - d, lateral, 900, "home")
    return tr.recording()


def t_break(ph, d, stay, speed, wait=20):
    """A rider leaves the train at Atlit, takes a taxi along the track, stays at a place d
    metres before the Binyamina zone 25 m from the track, goes on into the zone at `speed`
    and takes the next train from the platform start."""
    tr = Trace(phase=ph)
    tr.stay("coast", HOF, 6, 60, "platform0")
    p1 = Path([("coast", HOF, ATLIT)])
    tr.run(p1, kinematics(p1.length, 36.0), 4, "train")
    tr.stay("coast", ATLIT, 8, 120, "platform")
    car(tr, ATLIT, Z0 - d, label="taxi", lateral=25.0)
    tr.stay("coast", Z0 - d, 25, stay, "stay")
    mover(tr, Z0 - d, PLAT0, speed, "walk", 25.0)
    tr.stay("coast", PLAT0, 8, wait, "wait")
    train_on(tr, PLAT0)
    return tr.recording()


def t_combo(ph, d, out_s, in_s, hop):
    """With rule A: a car from the Atlit zone stands out_s seconds d metres before the
    Binyamina zone, moves into the zone (on foot to 15 m inside it, or `hop`: by car with a
    fast stretch to 60 m inside it), stands in_s seconds there and drives on to Hadera."""
    tr = Trace(phase=ph)
    tr.stay("coast", ATLIT, 20, 30, "parked")
    if hop:
        car(tr, ATLIT, HAD, stops=((Z0 - d, out_s, "stay out"), (Z0 + 60.0, in_s, "stay in")))
    else:
        car(tr, ATLIT, Z0 - d)
        tr.stay("coast", Z0 - d, 20, out_s, "stay out")
        mover(tr, Z0 - d, Z0 + 15.0, 1.4, "walk")
        tr.stay("coast", Z0 + 15.0, 20, in_s, "stay in")
        car(tr, Z0 + 15.0, HAD)
    tr.stay("coast", HAD, 20, 60, "parked")
    return tr.recording()


def t_leave(ph, d, speed, wait, lateral=20.0, from_m=None):
    """The way out: a rider comes by train from Hof HaCarmel to Binyamina, goes out of the zone
    along the track at `speed` to d metres past it, waits and is picked up by a car that
    drives on beside the track to Hadera."""
    tr = Trace(phase=ph)
    tr.stay("coast", HOF, 6, 60, "platform0")
    end = from_m if from_m is not None else BIN
    p1 = Path([("coast", HOF, end)])
    tr.run(p1, kinematics(p1.length, 36.0, stops=[(p1.s_of("coast", ATLIT), 45)]), 4, "train")
    tr.stay("coast", end, 8, 20, "platform")
    mover(tr, end, Z1, speed, "walk in zone", lateral)
    mover(tr, Z1, Z1 + d, speed, "walk", lateral)
    tr.stay("coast", Z1 + d, lateral, wait, "wait")
    car(tr, Z1 + d, HAD)
    tr.stay("coast", HAD, 20, 60, "parked")
    return tr.recording()


OFF = ("slow", "walk", "wait", "home", "stay", "stay out", "stay in", "inside", "platform", "walk in zone")


def measure(job):
    variant, rec, labels = job
    use(variant)
    r = rt.run_filter(rec)
    use(None)
    secs = {}
    for ride in r["rides"]:
        for s in ride["samples"]:
            secs[labels[s["tick"]]] = secs.get(labels[s["tick"]], 0) + 5
    bad = check_invariants(rec, rt.RAW, rt.PARAMS, r)
    return variant, secs, tuple(rt.pairs(r)), bad


def table(rows, variants=VARIANTS):
    """Per row and variant, the phase that publishes the most seconds off the train (labels
    in OFF): the published seconds by label, and the rides."""
    jobs = [(v, rec, labels) for _, traces in rows for rec, labels in traces for v in variants]
    with multiprocessing.get_context("fork").Pool(4) as pool:
        res = pool.map(measure, jobs, chunksize=4)
    i, bad = 0, []
    for name, traces in rows:
        part = res[i:i + len(traces) * len(variants)]
        i += len(part)
        print(f"   {name}")
        last = None
        for v in variants:
            mine = [x for x in part if x[0] == v]
            bad += [(name, v, x[3]) for x in mine if x[3]]
            worst = max(mine, key=lambda x: sum(x[1].get(lab, 0) for lab in OFF))
            show = {k: s for k, s in worst[1].items() if k in OFF or k in ("car", "taxi", "train")}
            hit = sum(1 for x in mine if any(x[1].get(lab, 0) for lab in OFF))
            line = f"{show}, off-train seconds in {hit} of {len(mine)} phases, rides {list(worst[2])}"
            print(f"      {v:<7} " + ("the same" if line == last else line))
            last = line
    print(f"   invariants of SPEC.md section 5 (C7 included): {len(bad)} failures" + (f", first: {bad[0]}" if bad else ""))


def part_attack():
    print("== attack: what each variant publishes of a trip that is no train ride (seconds by label, worst phase)")
    print("-- a car beside the track that is slow from d metres before the Binyamina zone until 100 m into it")
    table([(f"d {d:>4} m at {v} m/s", [t_car_slow(ph, d, v) for ph in PHASES])
           for d, v in ((100, 2.0), (400, 2.0), (400, 5.0), (1000, 2.0), (1000, 5.0), (3000, 7.5), (4000, 7.5))])
    print("-- dropped by a car d metres before the zone, on along the track, a wait, then a train from the platform or a car")
    rows = []
    for d, speed, wait, then in ((100, 1.4, 20, "train"), (300, 1.4, 20, "train"), (600, 1.4, 20, "train"), (700, 1.4, 20, "train"),
                                 (300, 3.5, 20, "train"), (1500, 5.0, 20, "train"), (2300, 5.0, 60, "train"),
                                 (300, 1.4, 20, "car"), (600, 1.4, 120, "car"), (640, 1.4, 170, "car"), (700, 1.4, 20, "car")):
        rows.append((f"d {d:>4} m at {speed} m/s, wait {wait:>3} s, then {then}", [t_walk_in(ph, d, speed, wait, then) for ph in PHASES]))
    rows.append(("d  300 m at 1.4 m/s 35 m from the track (stated accuracy 8 m), then car",
                 [t_walk_in(ph, 300, 1.4, 20, "car", lateral=35.0) for ph in PHASES]))
    table(rows)
    print("-- a car stops at a home d metres before the zone and goes on")
    rows = []
    for d, stay, lat, leave in ((20, 300, 25.0, "car"), (60, 300, 25.0, "car"), (150, 300, 25.0, "car"), (20, 440, 25.0, "car"),
                                (20, 480, 25.0, "car"), (20, 300, 35.0, "car"), (100, 300, 25.0, "walk"), (100, 420, 25.0, "walk")):
        rows.append((f"home {d:>3} m before the zone, {lat:.0f} m from the track, {stay} s, on by {leave}",
                     [t_home_stop(ph, d, stay, lat, leave) for ph in PHASES]))
    table(rows)
    print("-- a car comes home d metres before the zone and stays there (the slow tail)")
    rows = []
    for d, lat, how, after in ((20, 25.0, "stay", 300), (20, 25.0, "drift", 60), (20, 25.0, "drift", 300), (20, 25.0, "drift", 460),
                               (20, 25.0, "drift", 600), (150, 25.0, "walk", 200), (150, 25.0, "walk", 420), (20, 35.0, "drift", 300)):
        rows.append((f"home {d:>3} m before the zone, {lat:.0f} m from the track, {how} after {after} s",
                     [t_home_end(ph, d, lat, how, after) for ph in PHASES]))
    table(rows)
    print("-- a break of journey: train to Atlit, a taxi along the track, a stay d metres before the Binyamina zone, the next train")
    rows = []
    for d, stay, speed in ((100, 200, 1.4), (50, 300, 3.5), (100, 300, 5.0), (300, 60, 5.0)):
        rows.append((f"stay {stay} s at {d} m before the zone, on at {speed} m/s", [t_break(ph, d, stay, speed) for ph in PHASES]))
    table(rows)
    print("-- with rule A: a stand just outside the zone, then a stand inside it")
    rows = []
    for d, out_s, in_s, hop in ((15, 400, 165, False), (15, 400, 600, False), (250, 400, 165, True), (250, 460, 165, True)):
        rows.append((f"{out_s} s at {d} m before the zone, {in_s} s inside it, " + ("a fast stretch between" if hop else "a slow walk between"),
                     [t_combo(ph, d, out_s, in_s, hop) for ph in PHASES]))
    table(rows)


def part_leave():
    print("== leave: the way out. A train rider leaves the Binyamina zone along the track and is picked up by a car")
    rows = []
    for d, speed, wait, frm in ((100, 1.4, 20, None), (300, 1.4, 60, None), (100, 5.0, 20, None), (600, 5.0, 60, None),
                                (100, 1.4, 20, Z1 - 150.0), (300, 1.4, 200, Z1 - 150.0)):
        where = "the platform" if frm is None else "a train that stops 150 m before the zone end"
        rows.append((f"from {where}, {d} m past the zone at {speed} m/s, wait {wait} s",
                     [t_leave(ph, d, speed, wait, from_m=frm) for ph in PHASES]))
    table(rows)


PARTS = {"entry": part_entry, "grid": part_grid, "attack": part_attack, "leave": part_leave}

if __name__ == "__main__":
    for name in sys.argv[1:] or PARTS:
        PARTS[name]()
