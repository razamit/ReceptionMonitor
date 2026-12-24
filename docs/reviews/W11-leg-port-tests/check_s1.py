"""Review W11, S1: check the rides of the port (out/<case>.json, written by ProbeTest) and of
the model (`expected` in the case file) on the recordings of gen_s1.py.

  python check_s1.py <case dir> [--show N]

Per ride, for both filters:
  T  every gps sample comes from a train tick, an interpolated or extrapolated one from a
     train tick or a tick without a fix beside one (nothing off the train);
  N  (no fault) an interpolated sample from a tick without a fix that the generator drew
     for a missed stop or start and that a later pass put between two train fixes;
  Z  no sample lies in a zone of the ride's own from or to station (F6: kept ticks lie
     strictly between the last tick in S1 and the first tick in Sn);
  I3 the first sample is at most 300 m past a zone of from_station, the last at most 300 m
     short of one of to_station, and the two stations differ;
  J  the train of the recording was in a zone of from_station at or before the first sample
     and reaches a zone of to_station at or after the last one (no wrong station pair);
  G  a gps sample lies within 40 m of where the train truly was at that tick.
And the port's own property failures (`props`), and how the two results differ."""
import collections
import json
import pathlib
import sys

sys.path.insert(0, str(next(p / "tools" / "privacy_ref" for p in pathlib.Path(__file__).resolve().parents if (p / "tools" / "privacy_ref").is_dir())))
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.legs import station_at, zone_distance  # noqa: E402
from privacy_ref.paths import bundle_path, load_params  # noqa: E402
from gen.codec import decode_case  # noqa: E402
from gen_s1 import A1_END, AP, ZONES  # noqa: E402

SAMPLE = ["tick", "t_offset_s", "lat", "lon", "loc_source", "line", "m", "accuracy_m", "speed_mps"]


def route_r(line, m):
    return {"ayalon": m - 5786.0, "a1": m, "modiin": m + A1_END}.get(line)


def true_visits(truth, ticks):
    """(station, first t_ms, last t_ms) of every stay of the train in a zone of the route, from
    the true positions; a train tick followed by ticks without a fix is taken on to the
    airport (the generator only misses ticks there)."""
    out = []
    for k, tr in enumerate(truth):
        if tr["label"] != "train" or tr["r"] is None:
            continue
        for st, (lo, hi) in ZONES.items():
            if lo <= tr["r"] <= hi:
                out.append((st, ticks[k]["t_ms"]))
    for k, tr in enumerate(truth):  # a stretch without a fix next to a train tick near the airport
        if tr["label"] in ("tunnel", "platform"):
            out.append(("ben-gurion-airport", ticks[k]["t_ms"]))
    return out


def check_ride(ride, rec, truth, bundle, visits):
    bad = []
    ticks = rec["ticks"]
    samples = ride["samples"]
    for s in samples:
        lab = truth[s["tick"]]["label"]
        if s["loc_source"] == "extrapolated":
            if lab not in ("train", "tunnel", "platform"):
                bad.append(f"T tick {s['tick']} extrapolated from {lab}")
        elif lab != "train":
            # A tick without a fix between two train fixes is interpolated along the track
            # (SPEC.md F5 step 3, "what is still published", 2): counted apart as N.
            kind = "N" if s["loc_source"] == "interpolated" and lab in ("tunnel", "platform") else "T"
            bad.append(f"{kind} tick {s['tick']} {s['loc_source']} from {lab}")
        st = station_at(bundle, (s["line"], s["m"]))
        if st in (ride["from_station"], ride["to_station"]):
            bad.append(f"Z tick {s['tick']} {s['loc_source']} at {s['line']} {s['m']:.0f} in the zone of {st}")
        if s["loc_source"] == "gps":
            r, tr = route_r(s["line"], s["m"]), truth[s["tick"]]["r"]
            if r is not None and tr is not None and abs(r - tr) > 40:
                bad.append(f"G tick {s['tick']} at {r:.0f}, the train at {tr:.0f}")
    f, t = ride["from_station"], ride["to_station"]
    if f == t:
        bad.append("I3 one station")
    first, last = samples[0], samples[-1]
    d1 = zone_distance(bundle, (first["line"], first["m"]), f)
    d2 = zone_distance(bundle, (last["line"], last["m"]), t)
    if d1 is None or d1 > 300:
        bad.append(f"I3 starts {d1} m from {f}")
    if d2 is None or d2 > 300:
        bad.append(f"I3 ends {d2} m from {t}")
    t1, t2 = ticks[first["tick"]]["t_ms"], ticks[last["tick"]]["t_ms"]
    if not any(st == f and tm <= t1 for st, tm in visits):
        bad.append(f"J the train was not at {f} before the ride")
    if not any(st == t and tm >= t2 for st, tm in visits):
        bad.append(f"J the train is not at {t} after the ride")
    return bad


def port_rides(out):
    return [dict(r, samples=[dict(zip(SAMPLE, s)) for s in r["samples"]]) for r in out["rides"]]


def key(ride):
    return (ride["from_station"], ride["to_station"], ride["samples"][0]["tick"], ride["samples"][-1]["tick"])


def main():
    d = pathlib.Path(sys.argv[1])
    show = int(sys.argv[sys.argv.index("--show") + 1]) if "--show" in sys.argv else 3
    params = load_params()
    bundle = Bundle.load(bundle_path()).same_place(params["filter"]["f6_same_place"])
    n = collections.Counter()
    ex = collections.defaultdict(list)
    for f in sorted(d.glob("*.json")):
        case = decode_case(f.read_text())
        rec, model = case["recording"], case["expected"]
        truth = json.loads((d / "truth" / f.name).read_text())
        visits = true_visits(truth, rec["ticks"])
        n["cases"] += 1
        for r in model["rides"]:
            n["model rides"] += 1
            for b in check_ride(r, rec, truth, bundle, visits):
                n["model " + b.split()[0]] += 1
                ex["model " + b.split()[0]].append(f"{f.stem} {key(r)}: {b}")
        po = d / "out" / f.name
        if not po.exists():
            continue
        out = json.loads(po.read_text())
        n["port cases"] += 1
        if out["props"]:
            n["port props"] += 1
            ex["port props"].append(f"{f.stem}: {out['props'][:3]}")
        rides = port_rides(out)
        for r in rides:
            n["port rides"] += 1
            for b in check_ride(r, rec, truth, bundle, visits):
                n["port " + b.split()[0]] += 1
                ex["port " + b.split()[0]].append(f"{f.stem} {key(r)}: {b}")
        pk, mk = [key(r) for r in rides], [key(r) for r in model["rides"]]
        pl = [(l["first_tick"], l["last_tick"], l["outcome"], l.get("f7_start", {}).get("station"), l.get("f7_end", {}).get("station")) for l in out["legs"]]
        ml = [(l["first_tick"], l["last_tick"], l["outcome"], l.get("f7_start", {}).get("station"), l.get("f7_end", {}).get("station")) for l in model["legs"]]
        if out["status"] != model["status"]:
            kind = "differ: status"
        elif pk == mk and pl == ml:
            kind = "same"
        elif [l[:2] for l in pl] != [l[:2] for l in ml] or [l[3:] for l in pl] != [l[3:] for l in ml]:
            kind = "differ: legs or f7"
        else:
            kinds = set()
            for a, b in zip(pl, ml):
                if a[2] == "kept" and b[2] != "kept":
                    kinds.add("port keeps, model " + b[2])
                elif a[2] != "kept" and b[2] == "kept":
                    kinds.add("model keeps, port " + a[2])
                elif a[2] != b[2]:
                    kinds.add("differ: outcome")
            if not kinds:
                kinds.add("both keep, other samples")
            kind = "; ".join(sorted(kinds))
        n[kind] += 1
        if kind != "same":
            ex[kind].append(f"{f.stem} {case['case']['parts']}\n      port  {pl} {pk}\n      model {ml} {mk}")
    for k in sorted(n):
        print(f"{n[k]:6d}  {k}")
    for k in sorted(ex):
        print(f"\n== {k} ({len(ex[k])})")
        for line in ex[k][:show]:
            print("   ", line)


if __name__ == "__main__":
    main()
