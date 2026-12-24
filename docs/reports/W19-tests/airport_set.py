"""A set rich in F7 ends for the platform property tests: the recordings of
tools/privacy_ref/gen/airport_passes.py in which F7 applied at an end of a leg, in the
fixture format that PropertyTests/generatedPropertyCases reads. Half of the kind "family",
half "free". For every third case with a ride also its NI-1 to NI-3 replacements. A case
whose expected result fails the model's own checks stops the run.

  cd tools/privacy_ref
  PYTHONPATH=. python ../../docs/reports/W19-tests/airport_set.py write OUT COUNT SEED_BASE

Which of them the model before a change answers otherwise, with PYTHONPATH at that model:

  PYTHONPATH=OLD/tools/privacy_ref python docs/reports/W19-tests/airport_set.py compare OUT"""
import json
import pathlib
import random
import sys

from gen.codec import decode_case, encode_case
from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version, load_params
from privacy_ref.properties import ni1, ni2, ni3


def dumps(x):
    return json.dumps(x, sort_keys=True)


def write(out, count, base):
    from gen.airport_passes import build, failures, recording
    geom, params = latest_geom_version(), load_params()
    bundle = Bundle.load(bundle_path(geom))
    (out / "cases").mkdir(parents=True)
    ids = []
    n = {"cases": 0, "f7_one_end": 0, "f7_both_ends": 0, "with_rides": 0, "rides_with_f7": 0, "ni": 0}

    def save(cid, seed, kind, rec, res, **ni):
        case = {"case_id": cid, "kind": "generated", "seed": seed, "parts": [kind], "geometry": geom, **ni,
                "recording": rec, "expected": res}
        (out / "cases" / f"{cid}.json").write_text(encode_case(case) + "\n")
        ids.append(cid)

    for kind, first in (("family", base), ("free", base + 1_000_000)):
        seed, made_of_kind = first, 0
        while made_of_kind < count // 2:
            made, _ = build(bundle, seed, kind)
            seed += 1
            if len(made.ticks) < 10:
                continue
            rec, debug = recording(made, geom), []
            res = filter_recording(rec, bundle, params, None, debug)
            ends = [("f7_start" in leg) + ("f7_end" in leg) for leg in res["legs"]]
            if not any(ends):
                continue
            made_of_kind += 1
            n["with_rides"] += bool(res["rides"])
            bad = failures(rec, res, debug, bundle, params, seed, False)
            if bad:
                raise SystemExit(f"{kind} seed {seed - 1}: {bad[:3]}")
            cid = f"{kind}{made_of_kind:04d}"
            save(cid, seed - 1, kind, rec, res)
            n["cases"] += 1
            n["f7_one_end"] += ends.count(1)
            n["f7_both_ends"] += ends.count(2)
            n["rides_with_f7"] += sum(e > 0 and leg["outcome"] == "kept" for e, leg in zip(ends, res["legs"]))
            if not res["rides"] or n["with_rides"] % 3:
                continue
            rng = random.Random(seed)
            for rule, var in (("NI-1", ni1(rec, bundle, params, res, rng)), ("NI-2", ni2(rec, bundle, params, rng)),
                              ("NI-3", ni3(rec, bundle, params, rng))):
                got = filter_recording(var, bundle, params)
                if dumps(got["rides"]) != dumps(res["rides"]) or (rule != "NI-1" and dumps(got) != dumps(res)):
                    raise SystemExit(f"{cid}: {rule} changed the model's result")
                save(f"{cid}-{rule.lower().replace('-', '')}", seed - 1, kind, var, got, ni=rule, of=cid)
                n["ni"] += 1
    (out / "manifest.json").write_text(json.dumps({"geom_version": geom, "filter_version": 1, "seed_base": base,
                                                   **n, "cases": ids}, indent=1) + "\n")
    print(json.dumps(n))


def compare(out):
    params = load_params()
    bundles, cases, other = {}, 0, []
    for path in sorted((out / "cases").glob("*.json")):
        c = decode_case(path.read_text())
        if "ni" in c["case"]:
            continue
        geom = c["case"]["geometry"]
        bundle = bundles.setdefault(geom, None) or Bundle.load(bundle_path(geom))
        bundles[geom] = bundle
        cases += 1
        if dumps(filter_recording(c["recording"], bundle, params)) != dumps(c["expected"]):
            other.append(path.stem)
    print(json.dumps({"cases": cases, "model_differs": len(other), "first": other[:10]}))


if __name__ == "__main__":
    if sys.argv[1] == "write":
        write(pathlib.Path(sys.argv[2]), int(sys.argv[3]), int(sys.argv[4]))
    else:
        compare(pathlib.Path(sys.argv[2]))
