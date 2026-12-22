"""F4 moving groups and F5 legs (SPEC.md section 3), plus station zone lookups."""

from __future__ import annotations

from dataclasses import dataclass, field

from .geo import sign


def station_at(bundle, pos):
    """Station whose zone holds the position; at a clipped meeting point the station
    with the nearer m wins, then bundle order."""
    best = None
    for st in bundle.stations:
        for on in st.on:
            if on["line"] == pos[0] and on["zone_m"][0] <= pos[1] <= on["zone_m"][1]:
                key = (abs(pos[1] - on["m"]), st.index)
                if best is None or key < best[0]:
                    best = (key, st)
    return best[1].id if best else None


def zone_distance(bundle, pos, station_id):
    """Shortest step length from pos to the nearer end of any zone of the station."""
    st = next(s for s in bundle.stations if s.id == station_id)
    best = None
    for on in st.on:
        lo, hi = on["zone_m"]
        if on["line"] == pos[0] and lo <= pos[1] <= hi:
            return 0.0
        for end in (lo, hi):
            stp = bundle.step(pos, (on["line"], float(end)))
            if stp is not None and (best is None or stp[0] < best):
                best = stp[0]
    return best


@dataclass
class Group:
    fixes: list
    direction: int


@dataclass
class Leg:
    run: object
    first: int  # first tick of the core range
    last: int  # last tick of the core range
    groups: list = field(default_factory=list)
    outcome: str = "kept"
    fixes: list = field(default_factory=list)  # on fix ticks in the range
    moving: list = field(default_factory=list)  # moving fix ticks in the range
    ext_end: dict | None = None
    ext_start: dict | None = None


def moving_groups(run, infos, p, hits):
    """F4 over the on fixes of one run."""
    groups = []
    cur, cur_dir = [], 0

    def close():
        if len(cur) >= p["f4_min_fixes"] and abs(run.P[cur[-1]] - run.P[cur[0]]) >= p["f4_min_advance_m"]:
            groups.append(Group(list(cur), cur_dir))
            hits.add("F4+")
        elif cur:
            hits.add("F4-")

    off_between = _off_marks(run, infos)
    for idx in run.fixes:
        info = infos[idx]
        if info.speed < p["f4_min_speed_mps"]:
            close()
            cur, cur_dir = [], 0
            hits.add("F4-slow")
            continue
        if not cur:
            cur, cur_dir = [idx], 0
            continue
        last = cur[-1]
        if off_between(last, idx) or info.t_ms - infos[last].t_ms > p["f4_max_fix_gap_s"] * 1000:
            close()
            cur, cur_dir = [idx], 0
            continue
        s = sign(run.P[idx] - run.P[last])
        if s != 0 and cur_dir != 0 and s != cur_dir:
            close()
            cur, cur_dir = [last, idx], s
            continue
        if cur_dir == 0:
            cur_dir = s
        cur.append(idx)
    close()
    return groups


def _off_marks(run, infos):
    def off_between(a, b):
        return any(infos[k].cls == "off" for k in range(a + 1, b))
    return off_between


def split_legs(run, groups, infos, bundle, p, hits):
    """F5: split the run's core range into legs and check each leg."""
    splits = []
    for g, h in zip(groups, groups[1:]):
        if g.direction != h.direction:
            span = [k for k in run.fixes if g.fixes[0] <= k <= h.fixes[-1]]
            best = max(span, key=lambda k: (run.P[k] * g.direction, -k))
            splits.append(best)
            hits.add("F5-reversal")
            continue
        ta, tb = infos[g.fixes[-1]].t_ms, infos[h.fixes[0]].t_ms
        if tb - ta > p["f5_station_stop_split_s"] * 1000:
            stop_fixes = [k for k in run.fixes if g.fixes[-1] <= k <= h.fixes[0]]
            st = {station_at(bundle, infos[k].pos) for k in stop_fixes}
            if len(st) == 1 and None not in st:
                mean2 = ta + tb  # compare 2*t with ta+tb to stay in integers
                cands = range(g.fixes[-1], h.fixes[0] + 1)
                best = min(cands, key=lambda k: (abs(2 * infos[k].t_ms - mean2), k))
                splits.append(best)
                hits.add("F5-stop")
    bounds = [run.fixes[0]] + [s + 1 for s in splits]
    ends = splits + [run.fixes[-1]]
    legs = []
    for first, last in zip(bounds, ends):
        leg = Leg(run, first, last)
        leg.fixes = [k for k in run.fixes if first <= k <= last]
        leg.groups = [g for g in groups if any(first <= k <= last for k in g.fixes)]
        moving = sorted({k for g in groups for k in g.fixes if first <= k <= last})
        leg.moving = moving
        if not moving or abs(run.P[moving[-1]] - run.P[moving[0]]) < p["f5_min_progress_m"]:
            leg.outcome = "no_progress"
            hits.add("F5-")
        elif max(infos[k].speed for k in moving) < p["f5_min_peak_speed_mps"]:
            leg.outcome = "no_peak"
            hits.add("F5-")
        else:
            hits.add("F5+")
        legs.append(leg)
    return legs
