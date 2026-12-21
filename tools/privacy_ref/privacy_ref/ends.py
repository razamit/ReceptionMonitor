"""F7 underground station, F8 positions and F6 station-to-station clipping."""

from __future__ import annotations

import math

from .geo import along, pieces_tunnel_length
from .legs import station_at, zone_distance


def f7(leg, infos, bundle, p, end, taken_until, n_ticks, hits):
    """Try F7 at one end of a kept leg. Returns a dict with the station, mode and the
    extension ticks {tick: position}, or None."""
    run = leg.run
    if end == "arrival":
        F = leg.fixes[-1]
        group_dir = leg.groups[-1].direction
        heading = run.orient.get(infos[F].pos[0], 0) * group_dir
        near = leg.fixes[-p["f7_mean_speed_fixes"]:]
    else:
        F = leg.fixes[0]
        group_dir = leg.groups[0].direction
        heading = -run.orient.get(infos[F].pos[0], 0) * group_dir
        near = leg.fixes[:p["f7_mean_speed_fixes"]]
    pos = infos[F].pos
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
        open_m = length - pieces_tunnel_length(bundle, pieces)
        if open_m <= p["f7_max_open_m"]:
            key = (length, targets[tgt].index)
            if best is None or key < best[0]:
                best = (key, targets[tgt], length, pieces)
    if best is None:
        hits.add("F7-reach")
        return None
    _, station, dist, pieces = best

    stretch = []
    step = 1 if end == "arrival" else -1
    k = F + step
    while 0 <= k < n_ticks and infos[k].cls == "none" and k > taken_until:
        stretch.append(k)
        k += step
    T = abs(infos[stretch[-1]].t_ms - infos[F].t_ms) / 1000.0 if stretch else 0.0
    v = sum(infos[i].speed for i in near) / len(near)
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
    ext = {}
    for k in stretch:
        tau = abs(infos[k].t_ms - infos[F].t_ms) / 1000.0
        if tau <= D:
            s = min(v * tau, dist - (a / 2) * (D - tau) ** 2)
            ext[k] = along(pieces, min(max(s, 0.0), dist), pos)
    if not ext:
        hits.add("F7-time")
        return None
    hits.add("F7+")
    return {"station": station.id, "mode": mode, "ticks": ext}


def positions(leg, infos, hits):
    """F8: {tick: (position, source)} for the ticks of a leg that can be placed."""
    out = {}
    run = leg.run
    fixes = leg.fixes
    for k in fixes:
        out[k] = (infos[k].pos, "gps")
    for a, b in zip(fixes, fixes[1:]):
        length, pieces = run.steps[b]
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


def clip(leg, placed, bundle, p, hits):
    """F6: keep the placed ticks strictly between the start and end stations.
    Returns (kept ticks, from station, to station) or None."""
    ticks = sorted(placed)
    st = {k: station_at(bundle, placed[k][0]) for k in ticks}
    limit = p["f6_max_overshoot_m"]

    a, s1, after = None, None, -1
    ext = leg.ext_start
    if ext and not any(st[k] == ext["station"] for k in ext["ticks"]):
        a, s1 = min(ext["ticks"]) - 1, ext["station"]
    while a is None:
        cand = [k for k in ticks if k > after and st[k]]
        if not cand:
            return None
        s1 = st[cand[0]]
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
        b, sn = max(ext["ticks"]) + 1, ext["station"]
    while b is None:
        cand = [k for k in ticks if a < k < before and st[k]]
        if not cand:
            return None
        sn = st[cand[-1]]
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
    return kept, s1, sn
