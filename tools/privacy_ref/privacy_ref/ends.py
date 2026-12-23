"""F7 underground station, F8 positions and F6 station-to-station clipping."""

from __future__ import annotations

import math

from .geo import along, pieces_tunnel_length
from .legs import station_at, zone_distance


def profile_s(tau, dist, v, a, D):
    """F7 step 6: metres from F along the path at tau seconds from F: cruise at v, then from
    v / a seconds before D brake at a to a stop. On a run shorter than the braking distance
    v^2 / (2a) the train stands at F first (the 0.0). Until ticket 0036 this was the lesser of
    the two formulas, which is always the second one."""
    left = D - tau
    if left > v / a:
        return v * tau
    return max(0.0, dist - (a / 2) * left ** 2)


def f7(leg, infos, bundle, p, end, taken_until, n_ticks, hits):
    """Try F7 at one end of a kept leg. Returns a dict with the station, mode and the
    extension ticks {tick: position}, or None. When it applies, the leg's range grows
    to F (the outward chain is on the train too)."""
    run = leg.run
    n = p["f7_mean_speed_fixes"]
    if end == "arrival":
        if not leg.outer_last:
            hits.add("F7-moving")  # a later train stretch of the same split range follows
            return None
        G = leg.moving[-1]  # the leg's last moving fix
        group = next((g for g in reversed(leg.groups) if G in g.fixes and g.fixes[0] != G), None)
        chain = [G] + [k for k in run.fixes if G < k <= leg.split_last]
        near = leg.moving[-n:]
    else:
        if not leg.outer_first:
            hits.add("F7-moving")
            return None
        G = leg.moving[0]
        group = next((g for g in leg.groups if G in g.fixes and g.fixes[-1] != G), None)
        chain = [G] + [k for k in reversed(run.fixes) if leg.split_first <= k < G]
        near = leg.moving[:n]
    F = chain[-1]
    if group is None or not _still_moving(chain, run, infos, p):
        hits.add("F7-moving")  # the train may have stopped: the rider may have left it
        return None
    pos = infos[F].pos
    heading = run.orient[F] * group.direction
    if end == "departure":
        heading = -heading
    if heading == 0:
        hits.add("F7-reach")
        return None
    targets = {}
    for st in bundle.stations:
        if st.underground:
            for on in st.on:
                targets.setdefault((on["line"], float(on["m"])), st)
    reached = bundle.shortest(pos, list(targets), first_dir=heading, max_len=p["f7_max_track_m"])
    best = None
    for tgt, (length, pieces) in reached.items():
        if _in_reach(bundle, length, pieces, p) and not _touches_other_zone(bundle, pos, pieces, targets[tgt]):
            key = (length, targets[tgt].index)
            if best is None or key < best[0]:
                best = (key, targets[tgt], length, pieces)
    if best is None:
        hits.add("F7-reach")
        return None
    _, station, dist, pieces = best
    near_ids = near_stations(bundle, station, p)
    if any(station_at(bundle, infos[k].pos) in near_ids for k in leg.fixes + chain):
        hits.add("F7-near")  # it stopped at a station within reach: a bus can follow
        return None

    stretch = []
    step = 1 if end == "arrival" else -1
    k = F + step
    while 0 <= k < n_ticks and not infos[k].f1_ok and k > taken_until:
        stretch.append(k)  # no usable fix: any usable fix means the rider is seen again
        k += step
    T = abs(infos[stretch[-1]].t_ms - infos[F].t_ms) / 1000.0 if stretch else 0.0
    v = sum(infos[i].speed for i in near) / len(near)  # moving fixes: speeds all known
    a = p["f7_brake_mps2"]
    D = dist / v + v / (2 * a) if v > 0 else math.inf
    mode = None
    if D <= p["f7_max_extension_s"] and T >= D:
        mode = "profile"
    elif T < D and T * T >= 2 * dist / a:
        v_fit = a * (T - math.sqrt(T * T - 2 * dist / a))
        if 0 < v_fit <= p["f7_max_fit_speed_mps"] and T <= p["f7_max_extension_s"]:
            mode, v, D = "fit", v_fit, T
    if mode is None:
        hits.add("F7-time")
        return None
    ext, points = {}, []
    for k in stretch:
        tau = abs(infos[k].t_ms - infos[F].t_ms) / 1000.0
        if tau <= D:
            s = profile_s(tau, dist, v, a, D)
            ext[k] = along(pieces, s, pos)
            points.append((tau, s))
    if not ext:
        hits.add("F7-time")
        return None
    hits.add("F7+")
    if end == "arrival":
        leg.last = F
    else:
        leg.first = F
    leg.fixes = sorted(set(leg.fixes) | set(chain))
    span = (min(stretch), max(stretch))
    return {"station": station.id, "mode": mode, "ticks": ext, "stretch": span,
            "profile": {"v": v, "a": a, "D": D, "dist": dist, "points": points}}


def _in_reach(bundle, length, pieces, p):
    return length <= p["f7_max_track_m"] and \
        length - pieces_tunnel_length(bundle, pieces) <= p["f7_max_open_m"]


def near_stations(bundle, target, p):
    """Stations other than the target with a zone end from which the shortest graph
    path to the target is within F7's reach (length and open length). Cached."""
    cache = bundle.__dict__.setdefault("_f7_near", {})
    key = (target.id, p["f7_max_track_m"], p["f7_max_open_m"])
    if key not in cache:
        goals = [(on["line"], float(on["m"])) for on in target.on]
        out = set()
        for st in bundle.stations:
            if st.id == target.id:
                continue
            for on in st.on:
                for end in on["zone_m"]:
                    reached = bundle.shortest((on["line"], float(end)), goals, max_len=p["f7_max_track_m"])
                    if any(_in_reach(bundle, ln, pc, p) for ln, pc in reached.values()):
                        out.add(st.id)
        cache[key] = out
    return cache[key]


def _still_moving(chain, run, infos, p):
    """Every on fix after the last moving fix (chain[1:], outward) comes at most
    f4_max_fix_gap_s after the one before it in the chain with no off fix between, and
    moves at f4_min_speed_mps or more: its reported speed, or when that is missing, the
    P change from the fix before it in the chain divided by the time between them."""
    for a, k in zip(chain, chain[1:]):
        seconds = abs(infos[k].t_ms - infos[a].t_ms) / 1000.0
        if seconds > p["f4_max_fix_gap_s"]:
            return False
        if any(infos[j].cls == "off" for j in range(min(a, k) + 1, max(a, k))):
            return False
        sp = infos[k].fix.get("speed_mps")
        if sp is None or sp < 0:
            sp = abs(run.P[k] - run.P[a]) / seconds
        if sp < p["f4_min_speed_mps"]:
            return False
    return True


def _touches_other_zone(bundle, pos, pieces, target):
    """True when F's position or the path from it lies in a zone of a station other
    than the target (a train stops there, so the rider may have left)."""
    for st in bundle.stations:
        if st.id == target.id:
            continue
        for on in st.on:
            lo, hi = on["zone_m"]
            if on["line"] == pos[0] and lo <= pos[1] <= hi:
                return True
            for line, m1, m2 in pieces:
                if line == on["line"] and min(m1, m2) <= hi and max(m1, m2) >= lo:
                    return True
    return False


def positions(leg, infos, hits):
    """F8: {tick: (position, source)} for the ticks of a leg that can be placed."""
    out = {}
    run = leg.run
    fixes = leg.fixes
    for k in fixes:
        out[k] = (infos[k].pos, "gps")
    for a, b in zip(fixes, fixes[1:]):
        length, pieces, _ = run.steps[b]
        ta, tb = infos[a].t_ms, infos[b].t_ms
        for k in range(a + 1, b):
            frac = (infos[k].t_ms - ta) / (tb - ta)
            out[k] = (along(pieces, length * frac, infos[a].pos), "interpolated")
            hits.add("F8-interp")
    for ext in (leg.ext_start, leg.ext_end):
        if ext:
            for k, pos in ext["ticks"].items():
                out[k] = (pos, "extrapolated")
    edges = [leg.fixes[0] - 1, leg.fixes[-1] + 1]
    if any(k not in out for k in range(leg.first, leg.last + 1)) or any(
            0 <= k < len(infos) and infos[k].cls == "none" and k not in out for k in edges):
        hits.add("F8-drop")
    return out


def _within(bundle, pos, station_id, limit):
    dz = zone_distance(bundle, pos, station_id)
    return dz is not None and dz <= limit


def clip(leg, placed, bundle, p, hits):
    """F6: keep the placed ticks strictly between the start and end stations.
    Returns (kept ticks, from station, to station, a, b) or None."""
    ticks = sorted(placed)
    st = {k: station_at(bundle, placed[k][0]) for k in ticks}
    # only a real fix or an F7 tick touches a station; an interpolated tick never does
    touch = {k: st[k] if placed[k][1] != "interpolated" else None for k in ticks}
    limit = p["f6_max_overshoot_m"]

    a, s1, after = None, None, -1
    ext = leg.ext_start
    if ext and not any(st[k] == ext["station"] for k in ext["ticks"]):
        # F7 sets S1 only when its first extension tick is at most 300 m past the zone
        if _within(bundle, placed[min(ext["ticks"])][0], ext["station"], limit):
            a, s1 = min(ext["ticks"]) - 1, ext["station"]
        else:
            hits.add("F6-f7far")
    while a is None:
        cand = [k for k in ticks if k > after and touch[k]]
        if not cand:
            return None
        s1 = touch[cand[0]]
        a = max(k for k in ticks if st[k] == s1)
        first = next((k for k in ticks if k > a), None)
        if first is None:
            return None
        dz = zone_distance(bundle, placed[first][0], s1)
        if dz is None or dz > limit:
            hits.add("F6-overshoot")
            after, a = a, None

    b, sn, before = None, None, math.inf
    ext = leg.ext_end
    if ext and not any(st[k] == ext["station"] for k in ext["ticks"]):
        if _within(bundle, placed[max(ext["ticks"])][0], ext["station"], limit):
            b, sn = max(ext["ticks"]) + 1, ext["station"]
        else:
            hits.add("F6-f7far")
    while b is None:
        cand = [k for k in ticks if a < k < before and touch[k]]
        if not cand:
            return None
        sn = touch[cand[-1]]
        b = min(k for k in ticks if k > a and st[k] == sn)
        last = next((k for k in reversed(ticks) if a < k < b), None)
        if last is None:
            return None
        dz = zone_distance(bundle, placed[last][0], sn)
        if dz is None or dz > limit:
            hits.add("F6-overshoot")
            before, b = b, None

    kept = [k for k in ticks if a < k < b]
    if s1 == sn or not kept:
        return None
    return kept, s1, sn, a, b
