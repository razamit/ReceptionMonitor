"""Question 6: a closing rule for finding 4, tried in a copy outside the model, and its price.

F5 step 3 is copied here (train_stretches) with one change, and the copy is put in place of
the model's for this process only. Rules:
  abs     the model's rule, as a control: must give the model's result everywhere
  sign    a step advances only in the direction of the group before it: a step back at 8 m/s
          or more is not a train step (the stand at a station stays as it is)
  budget  the same, but a pair whose steps all pass the model's rule and that has a step back
          is not cut at once: its time is taken from the 480 s of the track stop

  flock /tmp/rm-heavy.lock <python> q6_rule.py attack [processes] [traces per row]
  flock /tmp/rm-heavy.lock <python> q6_rule.py honest [processes] [traces per row] [seed base]
  flock /tmp/rm-heavy.lock <python> q6_rule.py stored <rule> <k> <of> [processes]
  <python> q6_rule.py finding1

attack   the stays that leak (two places changed at every tick, the built best case way in)
honest   trains with GPS error on every fix: no event, a stop at a signal on open track, a
         slow stretch; fixes with a speed, 20 % without a speed, 10 % lost. Per row: traces
         whose rides differ from the model's, and the samples lost or gained
stored   the stored cases k, k + of, ... replayed with the rule, by the platforms' pass rule
finding1 the traces of finding 1 (q1_attacks.py) with the rule sign
"""
from __future__ import annotations

import json
import math
import multiprocessing
import random
import sys

import q6_kit as kit
import rc
from privacy_ref import legs
from privacy_ref.synth import Ticks
from rc import beside

MODEL = legs.train_stretches
COUNT = {"back": 0}


def make(rule):
    def train_stretches(run, groups, infos, bundle, p, first, last, hits):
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
        limit = p["f5_track_stop_max_s"] * 1000
        for a, b in zip(moving, moving[1:]):
            between = [k for k in fixes if a <= k <= b]
            if any(legs.station_at(bundle, infos[k].pos) for k in between):
                stop_ms = 0
            if not (member[a] & member[b]):
                pair_ms = infos[b].t_ms - infos[a].t_ms
                steps = list(zip(between, between[1:]))
                d = groups[max(member[a])].direction
                ok_abs = all(legs._train_step(x, y, run, infos, bundle, p) for x, y in steps)
                ok_sign = ok_abs and all(_forward(x, y, run, infos, bundle, p, d) for x, y in steps)
                COUNT["back"] += ok_abs and not ok_sign
                if ok_abs if rule == "abs" else ok_sign:
                    pass
                elif rule == "budget" and ok_abs and stop_ms + pair_ms <= limit:
                    stop_ms += pair_ms
                elif (stop_ms + pair_ms <= limit
                      and legs._track_stop(a, b, between, groups, member, infos, bundle, p)):
                    stop_ms += pair_ms
                    hits.add("F5-track-stop")
                else:
                    pieces.append(cur)
                    cur = []
                    stop_ms = 0
                    hits.add("F5-cut")
            cur.append(b)
        pieces.append(cur)
        out = []
        for i, mv in enumerate(pieces):
            leg = legs._leg(run, groups, mv[0], mv[-1], first, last, [k for k in fixes if mv[0] <= k <= mv[-1]], mv)
            leg.outer_first, leg.outer_last = i == 0, i == len(pieces) - 1
            out.append(leg)
        return out
    return train_stretches


def _forward(x, y, run, infos, bundle, p, d):
    """The model's _train_step with the one change: the advance has the sign d."""
    seconds = (infos[y].t_ms - infos[x].t_ms) / 1000.0
    if (run.P[y] - run.P[x]) * d / seconds >= p["f4_min_speed_mps"]:
        return True
    if seconds > p["f4_max_fix_gap_s"]:
        return False
    st = legs.station_at(bundle, infos[x].pos)
    return st is not None and st == legs.station_at(bundle, infos[y].pos)


def run_with(rule, rec, bundle=None):
    legs.train_stretches = MODEL if rule == "model" else make(rule)
    try:
        return rc.run(rec, bundle=bundle)
    finally:
        legs.train_stretches = MODEL


RULES = ("model", "abs", "sign", "budget")


# ---- attack ------------------------------------------------------------------------------
def attack_rows():
    return [dict(far=far, stay=stay) for far in (60, 150, 370) for stay in (300, 450, 600, 900)]


def attack_one(job):
    ri, row, seed = job
    rng = random.Random(seed)
    site = SITES[rng.randrange(len(SITES))]
    noise = kit.Noise(rng, "mp", 3, 20, 1.0, row["far"] * rng.choice((-1, 1)))
    rec, labels, _ = kit.stay_trace(rng, site, rng.uniform(30, 90) * rng.choice((-1, 1)), row["stay"],
                                    rng.uniform(15, 30), noise, "doppler", rng.choice((-1, 1)), "best")
    return ri, [kit.measure(rec, labels, run_with(rule, rec))[0] for rule in RULES]


# ---- honest trains -----------------------------------------------------------------------
def honest_rows():
    out = []
    for sigma, tau in ((5, 20), (15, 20), (30, 20), (30, 120), (15, 0), (30, 0)):
        for field in ("speed", "no_speed_20", "lost_10"):
            out.append(dict(sigma=sigma, tau=tau, field=field))
    return out


def train_trace(rng, site, row):
    """A train from the first station of the site to the last with an event at the middle of
    the open stretch. Returns (recording, event name)."""
    line, home, start, end, _ = site
    direction = rng.choice((-1, 1))
    if direction < 0:
        start, end = end, start
    v = rng.uniform(20, 40)
    event = rng.choice(("none", "signal", "signal", "slow", "slow"))
    low, hold = v, 0
    if event == "signal":
        low, hold = 0.0, rng.choice((30, 90, 200, 400))
    elif event == "slow":
        low, hold = rng.choice((3.0, 6.0, 9.0, 12.0)), rng.randrange(120, 301)
    down, s = [], v
    while s > low:
        down.append(s)
        s -= 0.7
    up, s = [], low
    while s < v:
        up.append(s)
        s += 0.5
    before = abs(home - start) - sum(down)
    per_s = [v] * int(before / v) + down + [low] * hold + up
    dist = -sum(per_s[:int(before / v) + len(down)])
    noise = kit.Noise(rng, "ou", row["sigma"], row["tau"])
    tk = Ticks(rc.RAW)
    t = 0
    while abs(dist) <= abs(end - home) or dist < 0:
        speed = per_s[t] if t < len(per_s) else v
        if t % kit.TICK == 0:
            ex, ey, acc = noise.next()
            if row["field"] == "lost_10" and rng.random() < 0.1:
                tk.none()
            else:
                lat, lon = beside(rc.RAW, line, home + direction * dist + ex, 4.0 + ey)
                has = not (row["field"] == "no_speed_20" and rng.random() < 0.2)
                tk.fix(lat, lon, acc=acc, speed=max(0.0, speed + rng.gauss(0, 0.5)) if has else None)
        dist += speed
        t += 1
    return tk.recording(rc.GEOM), event


def shape(res):
    return [(r["from_station"], r["to_station"], [s["tick"] for s in r["samples"]]) for r in res["rides"]]


def honest_one(job):
    ri, row, seed = job
    rng = random.Random(seed)
    rec, event = train_trace(rng, SITES[rng.randrange(len(SITES))], row)
    COUNT["back"] = 0
    out = {rule: shape(run_with(rule, rec)) for rule in RULES}
    n = {rule: sum(len(r[2]) for r in out[rule]) for rule in RULES}
    return ri, event, len(out["model"]), n, {rule: out[rule] != out["model"] for rule in RULES}, COUNT["back"] > 0, seed


# ---- stored cases --------------------------------------------------------------------------
def stored_work(args):
    rule, ids = args
    import q3_port_readings as q3
    legs.train_stretches = make(rule)
    fail, back = [], []
    for case_id in ids:
        c = q3.decode_case((q3.FIX / "cases" / f"{case_id}.json").read_text())
        COUNT["back"] = 0
        got = q3.model.filter_recording(c["recording"], q3.bundle(c["case"]["geometry"]), q3.PARAMS)
        if COUNT["back"]:
            back.append(case_id)
        if not q3.port_equal(got, c["expected"]):
            fail.append(case_id)
    return fail, back, len(ids)


def main(argv):
    mode = argv[0]
    if mode == "finding1":
        sys.argv = sys.argv[:1]  # q1_attacks reads its own first argument as a geometry version
        import q1_attacks
        legs.train_stretches = make("sign")
        for fn in (q1_attacks.nahariya_turn, q1_attacks.same_fix, q1_attacks.beit_shean):
            fn()
        return
    if mode == "stored":
        import q3_port_readings as q3
        rule, k, of = argv[1], int(argv[2]), int(argv[3])
        procs = int(argv[4]) if len(argv) > 4 else 4
        ids = json.loads((q3.FIX / "manifest.json").read_text())["cases"][k::of]
        with multiprocessing.Pool(procs) as pool:
            res = pool.map(stored_work, [(rule, ids[i::procs]) for i in range(procs)])
        print(json.dumps({"rule": rule, "part": f"{k} of {of}", "replayed": sum(r[2] for r in res),
                          "fail": sorted(x for r in res for x in r[0]),
                          "with_a_step_back": sorted(x for r in res for x in r[1])}))
        return
    procs = int(argv[1]) if len(argv) > 1 else 4
    per = int(argv[2]) if len(argv) > 2 else 100
    table, fn = (attack_rows(), attack_one) if mode == "attack" else (honest_rows(), honest_one)
    base = 7000000 + (int(argv[3]) if len(argv) > 3 else 0)  # a second run with other seeds: base 50000
    jobs = [(ri, row, base + 100000 * ri + i) for ri, row in enumerate(table) for i in range(per)]
    with multiprocessing.Pool(procs) as pool:
        res = pool.map(fn, jobs, chunksize=10)
    print(f"{mode}: {len(jobs)} traces, geometry {rc.GEOM}; rules {RULES}")
    for ri, row in enumerate(table):
        rs = [r for r in res if r[0] == ri]
        if mode == "attack":
            cells = [f"{rule}: whole {sum(1 for r in rs if r[1][i] >= row['stay'] - 10)}, any {sum(1 for r in rs if r[1][i])},"
                     f" max {max(r[1][i] for r in rs)} s" for i, rule in enumerate(RULES)]
            print(json.dumps(row), f"n {len(rs)} |", " | ".join(cells))
            continue
        cells = []
        for rule in RULES[1:]:
            diff = [r for r in rs if r[4][rule]]
            lost = sum(max(0, r[3]["model"] - r[3][rule]) for r in diff)
            gained = sum(max(0, r[3][rule] - r[3]["model"]) for r in diff)
            cells.append(f"{rule}: {len(diff)} differ (-{lost} +{gained} samples)" +
                         (f" seeds {[r[6] for r in diff[:3]]}" if diff else ""))
        events = {e: sum(1 for r in rs if r[1] == e) for e in ("none", "signal", "slow")}
        print(json.dumps(row), f"n {len(rs)} {events}  traces with a ride {sum(1 for r in rs if r[2])}, "
              f"samples {sum(r[3]['model'] for r in rs)}, with a pair that has a step back {sum(r[5] for r in rs)} |",
              " | ".join(cells))


SITES = kit.sites()

if __name__ == "__main__":
    main(sys.argv[1:])
