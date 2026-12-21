"""Compact fixture file format (schema/fixtures/privacy/README.md): one tick or one
sample per line as a JSON array."""

from __future__ import annotations

import json

TICK_FIX = ["lat", "lon", "acc_m", "fix_t_ms", "speed_mps", "mock"]
SAMPLE = ["tick", "t_offset_s", "lat", "lon", "loc_source", "line", "m", "accuracy_m", "speed_mps"]


def _c(x):
    return json.dumps(x, separators=(",", ":"), sort_keys=True)


def encode_tick(t):
    fx = t.get("fix")
    if fx is None:
        return [t["t_ms"]]
    return [t["t_ms"]] + [fx.get(k) for k in TICK_FIX]


def decode_tick(a):
    t = {"t_ms": a[0]}
    if len(a) > 1:
        fx = {k: v for k, v in zip(TICK_FIX, a[1:]) if not (k == "speed_mps" and v is None)}
        t["fix"] = fx
    return t


def encode_case(c):
    rec = c["recording"]
    head = {k: v for k, v in c.items() if k not in ("recording", "expected")}
    rec_head = {k: v for k, v in rec.items() if k != "ticks"}
    exp = c["expected"]
    lines = ["{", f'"case":{_c(head)},', f'"recording":{_c(rec_head)[:-1]},"ticks":[']
    lines.append(",\n".join(_c(encode_tick(t)) for t in rec["ticks"]))
    lines.append("]},")
    exp_head = {k: v for k, v in exp.items() if k != "rides"}
    lines.append(f'"expected":{_c(exp_head)[:-1]},"rides":[')
    rides = []
    for r in exp["rides"]:
        rh = {k: v for k, v in r.items() if k != "samples"}
        body = ",\n".join(_c([s.get(k) for k in SAMPLE]) for s in r["samples"])
        rides.append(f'{_c(rh)[:-1]},"samples":[\n{body}\n]}}')
    lines.append(",\n".join(rides))
    lines.append("]}}")
    return "\n".join(lines)


def decode_case(text):
    raw = json.loads(text)
    c = {"case": dict(raw["case"])}
    rec = dict(raw["recording"])
    rec["ticks"] = [decode_tick(a) for a in rec["ticks"]]
    exp = dict(raw["expected"])
    rides = []
    for r in exp["rides"]:
        r = dict(r)
        r["samples"] = [{k: v for k, v in zip(SAMPLE, a) if v is not None or k not in ("accuracy_m", "speed_mps")}
                        for a in r["samples"]]
        rides.append(r)
    exp["rides"] = rides
    c["recording"], c["expected"] = rec, exp
    return c
