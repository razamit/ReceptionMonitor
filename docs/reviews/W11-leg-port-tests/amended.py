"""Review W11, S1: F6 as SPEC.md reads with the sentence the port's author proposes, written
from the text for this review (not from the Kotlin), as a replacement of the model's `clip`.
`use()` puts it into the reference model, so `filter_recording` gives what the amended text asks."""
import pathlib
import sys

sys.path.insert(0, str(next(p / "tools" / "privacy_ref" for p in pathlib.Path(__file__).resolve().parents if (p / "tools" / "privacy_ref").is_dir())))
from privacy_ref import model as M  # noqa: E402
from privacy_ref.legs import station_at, zone_distance  # noqa: E402


def clip_amended(leg, placed, bundle, p, hits):
    ticks = sorted(placed)
    st = {k: station_at(bundle, placed[k][0]) for k in ticks}
    touch = {k: st[k] if placed[k][1] != "interpolated" else None for k in ticks}
    limit = p["f6_max_overshoot_m"]

    def near(k, station):
        dz = zone_distance(bundle, placed[k][0], station)
        return dz is not None and dz <= limit

    def f7_touch(ext, outermost):
        """F7, last paragraph: the station counts as touched when no extension tick lands in
        its zone and the outermost one is at most 300 m from it."""
        if not ext or any(st[k] == ext["station"] for k in ext["ticks"]):
            return None
        return ext["station"] if near(outermost(ext["ticks"]), ext["station"]) else None

    # Step 1. F7's touch at the start comes before every tick's.
    s1, after = f7_touch(leg.ext_start, min), ticks[0] - 1
    while True:
        if s1 is None:
            s1 = next((touch[k] for k in ticks if k > after and touch[k]), None)
            if s1 is None:
                return None
        a = max((k for k in ticks if st[k] == s1), default=ticks[0] - 1)  # the last tick in S1
        first = next((k for k in ticks if k > a), None)
        if first is None:
            return None
        if near(first, s1):
            break
        s1, after = None, a  # S1 becomes the station of the first touching tick after a

    # Step 2. F7's touch at the end comes after every tick's.
    sn, before = f7_touch(leg.ext_end, max), ticks[-1] + 1
    while True:
        if sn is None:
            sn = next((touch[k] for k in reversed(ticks) if a < k < before and touch[k]), None)
            if sn is None:
                return None
        b = min((k for k in ticks if k > a and st[k] == sn), default=ticks[-1] + 1)  # the first tick in Sn
        last = next((k for k in reversed(ticks) if a < k < b), None)
        if last is None:
            return None
        if near(last, sn):
            break
        sn, before = None, b

    kept = [k for k in ticks if a < k < b]
    if s1 == sn or not kept:
        return None
    return kept, s1, sn, a, b


def use():
    M.clip = clip_amended
