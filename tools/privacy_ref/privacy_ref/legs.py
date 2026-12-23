"""F4 moving groups and F5 legs and train stretches (SPEC.md section 3), plus station
zone lookups."""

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
    # the F5 split range the leg was cut from (F5 step 3); F7's outward chain stays in it
    split_first: int = 0
    split_last: int = 0
    outer_first: bool = True  # first train stretch of its split range (F7 departure)
    outer_last: bool = True  # last train stretch of its split range (F7 arrival)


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
            if best in h.fixes and best not in g.fixes:
                best -= 1  # the turn lies before H's fix (a terminus without a fix: Navon)
            # On a tie of G's last fixes (past a line's end, a repeated fix) the last one, or G's
            # last fix starts the way back and step 3 can join it to H over a stay.
            best = max(best, g.fixes[-1])
            splits.append(best)
            hits.add("F5-reversal")
            continue
        stop = _station_stop(run, g, h, infos, bundle, p)
        if stop is not None:
            splits.append(stop)
            hits.add("F5-stop")
    bounds = [run.fixes[0]] + [s + 1 for s in splits]
    ends = splits + [run.fixes[-1]]
    legs = []
    for first, last in zip(bounds, ends):
        for leg in train_stretches(run, groups, infos, bundle, p, first, last, hits):
            _check_progress(leg, run, infos, p, hits)
            legs.append(leg)
    return legs


def _station_stop(run, g, h, infos, bundle, p):
    """F5 rule 2: the split tick when the on fixes from g's last to h's first (both
    included) that are placed in one station span more than f5_station_stop_split_s, else
    None. Where g's last and h's first lie does not matter, nor what lies between: a train
    without a speed in its fixes, or without a fix, has its moving fixes outside the zone.
    The station met first wins when more than one qualifies."""
    spans = {}  # station id: [first, last] on fix placed in it, in the order they are met
    for k in run.fixes:
        if g.fixes[-1] <= k <= h.fixes[0]:
            st = station_at(bundle, infos[k].pos)
            if st is not None:
                spans.setdefault(st, [k, k])[1] = k
    for s1, s2 in spans.values():
        t1, t2 = infos[s1].t_ms, infos[s2].t_ms
        if t2 - t1 > p["f5_station_stop_split_s"] * 1000:
            # compare 2 * t with t1 + t2 to stay in integers; any tick, the earliest on a tie
            return min(range(s1, s2 + 1), key=lambda k: (abs(2 * infos[k].t_ms - (t1 + t2)), k))
    return None


def train_stretches(run, groups, infos, bundle, p, first, last, hits):
    """F5 step 3: cut the split range [first, last] into train stretches. Each stretch
    runs from a moving fix to a moving fix; two consecutive moving fixes of different
    groups stay in one stretch only when every step between consecutive on fixes from
    one to the other is a train step. A split range without moving fixes stays whole."""
    moving = sorted({k for g in groups for k in g.fixes if first <= k <= last})
    fixes = [k for k in run.fixes if first <= k <= last]
    if not moving:
        return [_leg(run, groups, first, last, first, last, fixes, [])]
    member = {}
    for gi, g in enumerate(groups):
        for k in g.fixes:
            member.setdefault(k, set()).add(gi)
    pieces, cur = [], [moving[0]]
    stop_ms = 0  # track stops of this leg since its last on fix in a station zone
    for a, b in zip(moving, moving[1:]):
        between = [k for k in fixes if a <= k <= b]
        if any(station_at(bundle, infos[k].pos) for k in between):
            stop_ms = 0
        if not (member[a] & member[b]):
            pair_ms = infos[b].t_ms - infos[a].t_ms
            if all(_train_step(x, y, run, infos, bundle, p) for x, y in zip(between, between[1:])):
                pass
            elif (stop_ms + pair_ms <= p["f5_track_stop_max_s"] * 1000
                  and _track_stop(a, b, between, groups, member, infos, bundle, p)):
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
        leg = _leg(run, groups, mv[0], mv[-1], first, last, [k for k in fixes if mv[0] <= k <= mv[-1]], mv)
        leg.outer_first, leg.outer_last = i == 0, i == len(pieces) - 1
        out.append(leg)
    return out


def _train_step(x, y, run, infos, bundle, p):
    """A step between two consecutive on fixes that a train makes: it advances at
    f4_min_speed_mps or more on average, or it is the train standing at a station: both
    fixes placed in one station and at most f4_max_fix_gap_s apart."""
    seconds = (infos[y].t_ms - infos[x].t_ms) / 1000.0
    if abs(run.P[y] - run.P[x]) / seconds >= p["f4_min_speed_mps"]:
        return True
    if seconds > p["f4_max_fix_gap_s"]:
        return False
    st = station_at(bundle, infos[x].pos)
    return st is not None and st == station_at(bundle, infos[y].pos)


def _track_stop(a, b, between, groups, member, infos, bundle, p):
    """F5 step 3, track stop (decision 24): the train stopped or crawled on open track
    between moving fixes a and b of two groups (the caller checks the time). Both groups
    have one direction; the rider stays in sight, consecutive on fixes at most
    f4_max_fix_gap_s apart; every usable fix from a to b is an on fix on a's line, close
    to the track; and the stretch of that line from the smallest to the largest m of
    those fixes touches no station zone. A rider can leave a train only at a station, so
    a rider who was on the train at a is on it at b."""
    if any(infos[y].t_ms - infos[x].t_ms > p["f4_max_fix_gap_s"] * 1000 for x, y in zip(between, between[1:])):
        return False
    if groups[max(member[a])].direction != groups[min(member[b])].direction:
        return False
    line = infos[a].pos[0]
    for info in infos[a:b + 1]:
        if info.f1_ok and (info.cls != "on" or info.pos[0] != line or info.d > _track_stop_d(info, p)):
            return False
    ms = [infos[k].pos[1] for k in between]
    lo, hi = min(ms), max(ms)
    return not any(on["line"] == line and on["zone_m"][0] <= hi and lo <= on["zone_m"][1]
                   for st in bundle.stations for on in st.on)


def _track_stop_d(info, p):
    """How far from the track a fix of a track stop may be: its accuracy plus a margin
    for the track's own offset, never more than the ceiling."""
    return min(p["f5_track_stop_d_m"] + info.fix["acc_m"], p["f5_track_stop_max_d_m"])


def _leg(run, groups, first, last, split_first, split_last, fixes, moving):
    leg = Leg(run, first, last, split_first=split_first, split_last=split_last)
    leg.fixes = fixes
    leg.moving = moving
    leg.groups = [g for g in groups if any(first <= k <= last for k in g.fixes)]
    return leg


def _check_progress(leg, run, infos, p, hits):
    moving = leg.moving
    if not moving or abs(run.P[moving[-1]] - run.P[moving[0]]) < p["f5_min_progress_m"]:
        leg.outcome = "no_progress"
        hits.add("F5-")
    elif max(infos[k].speed for k in moving) < p["f5_min_peak_speed_mps"]:
        leg.outcome = "no_peak"
        hits.add("F5-")
    else:
        hits.add("F5+")
