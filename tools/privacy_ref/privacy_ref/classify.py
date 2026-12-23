"""F11 input checks, F1 usable fix, F2 corridor, F8a on-fix position, F3 runs and the
progress value P (SPEC.md section 3)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from .geo import point_distance, sign


class FilterError(Exception):
    """Any failure: the result is error and nothing is uploaded (F11)."""


@dataclass
class TickInfo:
    index: int
    t_ms: int
    cls: str  # "on", "off" or "none"
    f1_ok: bool = False
    d: float = 0.0  # F2 distance to the nearest track
    pos: tuple | None = None  # F8a position of an on fix
    speed: float = 0.0  # missing or negative speed counts as 0
    fix: dict | None = None


@dataclass
class Run:
    fixes: list = field(default_factory=list)  # tick indices of on fixes
    P: dict = field(default_factory=dict)  # tick index -> progress
    orient: dict = field(default_factory=dict)  # tick index -> +1 or -1: is rising m forward there
    steps: dict = field(default_factory=dict)  # tick index -> step from previous on fix
    groups: list = field(default_factory=list)  # F4 moving groups (set by the model)


def _is_int(x):
    return isinstance(x, int) and not isinstance(x, bool)


def _is_num(x):
    return isinstance(x, (int, float)) and not isinstance(x, bool) and math.isfinite(x)


def validate(rec, bundle, params, max_recording_s):
    if bundle is None:
        raise FilterError("no_geometry")
    if rec.get("geom_version") != bundle.geom_version:
        raise FilterError("geom_version")
    if rec.get("filter_version") != params["filter_version"]:
        raise FilterError("filter_version")
    if not _is_int(rec.get("wall_ms_at_t0")):
        raise FilterError("bad_wall_clock")
    ticks = rec.get("ticks")
    if not isinstance(ticks, list):
        raise FilterError("bad_ticks")
    last = None
    for t in ticks:
        if not isinstance(t, dict) or not _is_int(t.get("t_ms")):
            raise FilterError("bad_tick")
        if last is not None and t["t_ms"] <= last:
            raise FilterError("tick_order")
        last = t["t_ms"]
        fx = t.get("fix")
        if fx is not None:
            ok = (isinstance(fx, dict) and all(_is_num(fx.get(k)) for k in ("lat", "lon", "acc_m"))
                  and _is_int(fx.get("fix_t_ms")) and isinstance(fx.get("mock"), bool)
                  and ("speed_mps" not in fx or _is_num(fx["speed_mps"])))
            if not ok:
                raise FilterError("bad_fix")
    if ticks and ticks[-1]["t_ms"] - ticks[0]["t_ms"] > max_recording_s * 1000:
        raise FilterError("too_long_recording")


def classify(rec, bundle, p, hits):
    """F1 and F2 for every tick. Positions of on fixes are set later (F8a, per run)."""
    out = []
    last_ok_fix_t = None
    for i, t in enumerate(rec["ticks"]):
        info = TickInfo(i, t["t_ms"], "none")
        fx = t.get("fix")
        out.append(info)
        if fx is None:
            hits.add("F1-")
            continue
        age = t["t_ms"] - fx["fix_t_ms"]
        ok = (fx["acc_m"] <= p["f1_max_accuracy_m"]
              and 0 <= age <= p["f1_max_fix_age_s"] * 1000
              and not (p["f1_reject_mock"] and fx["mock"])
              and (last_ok_fix_t is None or fx["fix_t_ms"] > last_ok_fix_t))
        hits.add("F1+" if ok else "F1-")
        if not ok:
            continue
        last_ok_fix_t = fx["fix_t_ms"]
        info.f1_ok = True
        info.fix = fx
        sp = fx.get("speed_mps")
        info.speed = sp if sp is not None and sp >= 0 else 0.0
        d, line_id, m = bundle.nearest(fx["lat"], fx["lon"])
        info.d = d
        if d > p["f2_corridor_m"] + fx["acc_m"]:
            info.cls = "off"  # far from every track, even above a tunnel (F2 rule 1)
            hits.add("F2-")
        elif bundle.by_id[line_id].tunnel_interior(m, p["f2_tunnel_portal_m"]):
            info.cls = "none"
            hits.add("F2-tunnel")
        elif d <= p["f2_corridor_m"]:
            info.cls = "on"
            hits.add("F2+")
        else:
            info.cls = "none"
            hits.add("F2-band")
    return out


def place(info, bundle, prev_line, p):
    """F8a: nearest track, unless the previous line is less than 15 m farther."""
    lat, lon = info.fix["lat"], info.fix["lon"]
    d, line_id, m = bundle.nearest(lat, lon)
    if prev_line is not None and prev_line != line_id:
        dp, mp = bundle.by_id[prev_line].distance(lat, lon)
        if dp - d < p["f8_line_switch_m"]:
            return (prev_line, mp)
    return (line_id, m)


def make_runs(infos, bundle, p, hits):
    """F3: split on fixes into runs and give each fix its P and orientation."""
    runs = []
    cur = None
    off_since = 0
    for info in infos:
        if info.cls == "off":
            off_since += 1
            continue
        if info.cls != "on":
            continue
        new = cur is None
        step = None
        if cur is not None:
            last = infos[cur.fixes[-1]]
            info.pos = place(info, bundle, last.pos[0], p)
            if off_since >= p["f3_off_fixes_to_end_run"]:
                new = True
                hits.add("F3-off")
            elif info.t_ms - last.t_ms > p["f3_max_on_gap_s"] * 1000:
                new = True
                hits.add("F3-gap")
            else:
                step = bundle.step(last.pos, info.pos)
                if step is None:
                    new = True
                    hits.add("F3-nopath")
                else:
                    hits.add("F3+")
        if new:
            info.pos = place(info, bundle, None, p)
            cur = Run()
            runs.append(cur)
            cur.fixes.append(info.index)
            cur.P[info.index] = 0.0
            cur.orient[info.index] = 1
        else:
            _advance(cur, info.index, step, (info.t_ms - last.t_ms) / 1000.0, bundle, p)
        off_since = 0
    return runs


def _advance(run, idx, step, seconds, bundle, p):
    """Progress P (SPEC.md): the orientation of the last fix, carried over every
    junction of the step by the way the two lines run there."""
    prev = run.fixes[-1]
    P, o = run.P[prev], run.orient[prev]
    before = None
    for visit in step[2]:
        if before is not None:
            o *= crossing_sign(bundle, before, visit, seconds, p)
        P += o * (visit[2] - visit[1])
        before = visit
    run.fixes.append(idx)
    run.P[idx] = P
    run.orient[idx] = o
    run.steps[idx] = step


def crossing_sign(bundle, a, b, seconds, p):
    """What the orientation is multiplied by on the way from visit a over the junction to
    visit b: the junction's sign, or its opposite when the train turned off there over a
    track the bundle does not have (SPEC.md, "Turn-off without a track")."""
    s = bundle.junction_sign(a[0], a[2], b[0], b[1])
    if sign(a[1] - a[2]) * sign(b[2] - b[1]) != s:
        return s  # the lines do not run side by side there: the train went on over it
    start, end = bundle.latlon((a[0], a[1])), bundle.latlon((b[0], b[2]))
    if (bundle.by_id[b[0]].distance(*start)[0] > p["f2_corridor_m"]
            and bundle.by_id[a[0]].distance(*end)[0] > p["f2_corridor_m"]
            and point_distance(start, end) <= p["f7_max_fit_speed_mps"] * seconds):
        return -s
    return s
