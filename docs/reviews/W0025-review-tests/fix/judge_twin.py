"""Does tools/ingest_ref/ingest_gen/twin.py refuse a twin that is wrong in one way?

  python -B judge_twin.py <worktree> <database url> <cases.jsonl> <case id> ...

The database is not used. For each named ride of a kept `broken` file (one that passes with the reason
"another recording") the twin recording is built the way `twin_of` builds it. The comparison of the
module (`_compare`) is then asked about that same recording against an upload that differs from the
ride in one way. `twin_of` itself is asked with a wrong station too."""

from __future__ import annotations

import copy
import json
import sys

from judges_common import RC

from ingest_gen import twin as T
from ingest_gen.recordings import params, world


def built(samples, pair):
    p = params()["filter"]
    g = world().bundle.same_place(p["f6_same_place"])
    chain = T._anchors(samples, pair, g, p)
    return T._recording(samples, chain, T._times(samples, chain, p), g)


def changed(samples, i, **values):
    out = copy.deepcopy(samples)
    for k, v in values.items():
        out[i][k] = v(out[i][k]) if callable(v) else v
    return out


def main():
    wanted = sys.argv[4:]
    with open(sys.argv[3]) as lines:
        next(lines)
        cases = [c for c in map(json.loads, lines) if c["case_id"] in wanted]
    stations = sorted(st.id for st in world().bundle.stations)
    for case in cases:
        samples = RC.uploaded(case)
        ride = next(iter(case["final"]["rides"].values()))
        pair = (ride["from_station"], ride["to_station"])
        rec, first = built(samples, pair)
        gps = [i for i, s in enumerate(samples) if s["loc_source"] == "gps" and s.get("speed_mps") is not None]
        inter = [i for i, s in enumerate(samples) if s["loc_source"] == "interpolated"]
        a, b = gps[len(gps) // 2], (inter or gps)[len(inter or gps) // 2]
        other = next(s for s in stations if s not in pair)
        tries = [
            ("the ride as uploaded", samples, pair),
            ("another end station", samples, (pair[0], other)),
            ("another start station", samples, (other, pair[1])),
            ("the two stations swapped", samples, pair[::-1]),
            ("one speed 0.01 m/s higher", changed(samples, a, speed_mps=lambda v: round(v + 0.01, 2)), pair),
            ("one speed left out", [dict((k, v) for k, v in s.items() if i != a or k != "speed_mps") for i, s in enumerate(samples)], pair),
            ("one gps place 1.1 m north", changed(samples, a, lat=lambda v: round(v + 1e-5, 5)), pair),
            ("one gps place 2.2 m north", changed(samples, a, lat=lambda v: round(v + 2e-5, 5)), pair),
            ("one gps place 3.3 m north", changed(samples, a, lat=lambda v: round(v + 3e-5, 5)), pair),
            (f"one {samples[b]['loc_source']} place 3.3 m north", changed(samples, b, lat=lambda v: round(v + 3e-5, 5)), pair),
            ("one accuracy 0.1 m higher", changed(samples, a, accuracy_m=lambda v: round(v + 0.1, 1)), pair),
            ("one offset a second later", changed(samples, a, t_offset_s=lambda v: v + 1), pair),
            ("one gps sample called interpolated", changed(samples, a, loc_source="interpolated"), pair),
            ("the last sample left out", samples[:-1], pair),
        ]
        print(f"\n{case['case_id']} {case['facts']['switch']}, {len(samples)} samples, {pair[0]} > {pair[1]}, {case['facts']['off_s']} s off the train")
        for name, upload, stations_given in tries:
            twin = T._compare(rec, first, upload, stations_given)
            print(f"  {name:36s} {'THE SAME RIDE' if twin.same else 'refused'}: "
                  f"{twin.why or f'gps within {twin.gps_m:.2f} m, interpolated within {twin.other_m:.2f} m'}"[:200])
        for name, stations_given in (("twin_of, the right stations", pair), ("twin_of, another end station", (pair[0], other)),
                                     ("twin_of, the two stations swapped", pair[::-1])):
            twin = T.twin_of(samples, stations_given)
            print(f"  {name:36s} {'THE SAME RIDE' if twin.same else 'refused'}: {twin.why}"[:200])


if __name__ == "__main__":
    main()
