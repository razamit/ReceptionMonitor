"""Shared helpers of the W0025 model review: the privacy filter's rides, written as the apps
write them, through the model's finish (checks.recheck). Read only on product code.

Run with the Python of tools/ingest_ref/.venv (main checkout), -B, one process."""

import decimal
import json
import pathlib
import random
import sys
import time

ROOT = pathlib.Path(__file__).resolve().parents[3]
_R = ROOT / "tools" / "ingest_ref"
sys.path[:0] = [str(_R), str(_R / "tests"), str(ROOT / "tools" / "privacy_ref")]

from ingest_ref import checks  # noqa: E402
from ingest_ref.config import load_config  # noqa: E402
from ingest_ref.recheck_ends import EndLimits  # noqa: E402
from ingest_ref.recheck_track import Limits, RideTrack  # noqa: E402
from recheck_rides import refusals  # noqa: E402

from gen.codec import decode_case  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import load_params  # noqa: E402

CFG = load_config()
LIM = Limits.load(CFG)
ENDS = EndLimits.load(CFG)
PARAMS = load_params()
GEOM = "2026-12-20.3"
G = checks.bundle(GEOM)
SEEDS = pathlib.Path("/tmp/rm-seeds")


def _round(x, decimals):
    """WireRounding.kt: half even on the decimal text of the double."""
    q = decimal.Decimal(1).scaleb(-decimals)
    return float(decimal.Decimal(repr(float(x))).quantize(q, rounding=decimal.ROUND_HALF_EVEN))


def wire(samples):
    """The samples as the apps upload them: no tick, line or m; speed at 2 decimals,
    accuracy at 1."""
    out = []
    for s in samples:
        w = {k: s[k] for k in ("t_offset_s", "lat", "lon", "loc_source")}
        if "speed_mps" in s:
            w["speed_mps"] = _round(s["speed_mps"], 2)
        if "accuracy_m" in s:
            w["accuracy_m"] = _round(s["accuracy_m"], 1)
        out.append(w)
    return out


def finish(samples, g=G):
    """(check or None, pair, refusal names) of the model's finish, C2's offset rule first."""
    offs = [s["t_offset_s"] for s in samples]
    if any(b <= a for a, b in zip(offs, offs[1:])):
        return "C2", None, ["C2"]
    track = RideTrack.place(g, samples, LIM)
    check, pair = checks.recheck(track, ENDS)
    return check, pair, (refusals(track, ENDS) if check else [])


def rides_of(rec, g=G, debug=None):
    """The right filter's rides; none from a recording that fails closed (F11)."""
    return filter_recording(rec, g, PARAMS, None, debug)["rides"]


def judge(rec, g=G):
    """[(ride, check, pair, names)] for every ride the right filter makes of a recording."""
    out = []
    for ride in rides_of(rec, g):
        check, pair, names = finish(wire(ride["samples"]), g)
        out.append((ride, check, pair, names))
    return out


def seed_cases(limit=None, bases=None):
    """(name, recording) of the stored generated cases, in a fixed order."""
    n = 0
    for base in sorted(p for p in SEEDS.iterdir() if p.is_dir()):
        if bases and base.name not in bases:
            continue
        for path in sorted((base / "cases").glob("*.json")):
            case = decode_case(path.read_text())
            if case["case"]["geometry"] != GEOM:
                continue
            yield f"{base.name}/{path.stem}", case
            n += 1
            if limit and n >= limit:
                return


class Tally:
    def __init__(self, name):
        self.name, self.rides, self.runs, self.both, self.bad, self.start = name, 0, 0, 0, [], time.time()

    def add(self, label, ride, check, pair, names):
        self.rides += 1
        self.runs += any(s["loc_source"] == "extrapolated" for s in ride["samples"])
        self.both += ride["samples"][0]["loc_source"] == ride["samples"][-1]["loc_source"] == "extrapolated"
        want = (ride["from_station"], ride["to_station"])
        if check is not None or pair != want:
            self.bad.append((label, check, names, pair, want, ride["sample_count"]))

    def report(self):
        print(f"{self.name}: {self.rides} rides, {self.runs} with a run ({self.both} at both ends), {len(self.bad)} refused or "
              f"with another pair, {time.time() - self.start:.0f} s")
        for row in self.bad[:40]:
            print("   ", row)
        if "cover" in sys.modules:
            sys.modules["cover"].report()

if __import__("os").environ.get("RM_COVER"):
    import cover  # noqa: E402,F401  counts the branches the rides reach
