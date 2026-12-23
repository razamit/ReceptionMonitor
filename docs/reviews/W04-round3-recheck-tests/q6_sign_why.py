"""Question 6, the price of the `sign` rule: why one trace changes under it.

  <python> q6_sign_why.py case <stored case id> [...]
  <python> q6_sign_why.py honest <seed> [seed base of the run, 0 or 50000]

Runs the trace with the model and with `sign` (q6_rule.make) and prints every pair of moving
fixes whose steps all pass the model's train step and that has a step back: the pair, its
seconds, its first step back (ticks, metres along the track, seconds, the station of both fixes),
what `sign` did with the pair (track stop or cut), and the rides of both. One trace, one
process, a few seconds.
"""
from __future__ import annotations

import random
import sys

import q6_rule as R
import q3_port_readings as q3  # also puts replay_fixtures on the path
from replay_fixtures import LEG_KEYS  # noqa: E402
from privacy_ref import legs

LOG = {"steps": [], "stops": []}
_forward, _track_stop = R._forward, legs._track_stop


def forward(x, y, run, infos, bundle, p, d):
    ok = _forward(x, y, run, infos, bundle, p, d)
    if not ok:
        LOG["steps"].append(dict(
            x=x, y=y, metres=round((run.P[y] - run.P[x]) * d, 1), s=(infos[y].t_ms - infos[x].t_ms) / 1000.0,
            st=(legs.station_at(bundle, infos[x].pos), legs.station_at(bundle, infos[y].pos)),
            line=(infos[x].pos[0], infos[y].pos[0]), m=(round(infos[x].pos[1]), round(infos[y].pos[1])),
            speed=(infos[x].fix.get("speed_mps"), infos[y].fix.get("speed_mps"))))
    return ok


def track_stop(a, b, between, groups, member, infos, bundle, p):
    ok = _track_stop(a, b, between, groups, member, infos, bundle, p)
    LOG["stops"].append(dict(a=a, b=b, fixes=len(between), s=(infos[b].t_ms - infos[a].t_ms) / 1000.0, track_stop=ok,
                             d=[round(infos[k].d) for k in between][:12],
                             m=[round(infos[k].pos[1]) for k in between][:12],
                             speed=[infos[k].fix.get("speed_mps") and round(infos[k].fix["speed_mps"]) for k in between][:12]))
    return ok


def leg_list(res):
    return [tuple(leg.get(k) for k in LEG_KEYS) for leg in res.get("legs", [])]


def rides(res):
    return [(r["from_station"], r["to_station"], len(r["samples"]), r["samples"][0]["tick"], r["samples"][-1]["tick"])
            for r in res.get("rides", [])]


def show(name, run_model, run_sign):
    model = run_model()
    R._forward, legs._track_stop = forward, track_stop
    LOG["steps"].clear(), LOG["stops"].clear()
    try:
        sign = run_sign()
    finally:
        R._forward, legs._track_stop = _forward, _track_stop
    print(name)
    print("  model:", model.get("status"), rides(model), "legs", len(model.get("legs", [])))
    print("  sign: ", sign.get("status"), rides(sign), "legs", len(sign.get("legs", [])))
    if leg_list(model) != leg_list(sign):
        print("  legs of the model:", LEG_KEYS, leg_list(model))
        print("  legs under sign:  ", leg_list(sign))
    for s in LOG["steps"]:
        print("  first step back of a pair:", s)
    for s in LOG["stops"]:
        print("  track stop asked:", s)


def main(argv):
    if argv[0] == "case":
        for case_id in argv[1:]:
            c = q3.decode_case((q3.FIX / "cases" / f"{case_id}.json").read_text())
            b = q3.bundle(c["case"]["geometry"])

            def model(c=c, b=b):
                legs.train_stretches = R.MODEL
                return q3.model.filter_recording(c["recording"], b, q3.PARAMS)

            def sign(c=c, b=b):
                legs.train_stretches = R.make("sign")
                try:
                    return q3.model.filter_recording(c["recording"], b, q3.PARAMS)
                finally:
                    legs.train_stretches = R.MODEL
            info = {k: c["case"].get(k) for k in ("geometry", "rule", "source", "name", "seed") if c["case"].get(k) is not None}
            show(f"{case_id} {info}  expected rides {rides(c['expected'])}", model, sign)
        return
    seed, base = int(argv[1]), 7000000 + (int(argv[2]) if len(argv) > 2 else 0)
    row = R.honest_rows()[(seed - base) // 100000]
    rng = random.Random(seed)
    rec, event = R.train_trace(rng, R.SITES[rng.randrange(len(R.SITES))], row)
    show(f"honest seed {seed} {row} event {event}, {len(rec['ticks'])} ticks",
         lambda: R.run_with("model", rec), lambda: R.run_with("sign", rec))


if __name__ == "__main__":
    main(sys.argv[1:])
