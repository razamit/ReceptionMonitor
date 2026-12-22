"""Ride loss and F7 extension when a share of fixes has no speed (iOS -1), on a plain
Airport to Navon ride at 44 m/s (W04 review should-fix 2 and 3).

  python -m gen.missing_speed"""

from __future__ import annotations

import copy
import random
import statistics

from privacy_ref.geo import Bundle
from privacy_ref.model import filter_recording
from privacy_ref.paths import bundle_path, latest_geom_version, load_params

from .edge_real import Rider, _navon


def main():
    geom = latest_geom_version()
    b, params = Bundle.load(bundle_path(geom)), load_params()
    path, _ = _navon(b)
    rd = Rider(b)
    rd.dwell("a1", 10942.0, 8, 60, "platform")
    rd.train(path, cruise=44.0)
    rd.add(None, "platform", 300)
    rd.dwell("a1", 53899.0, 900, 120, "home")
    base, _ = rd.recording(geom)
    for share in (0.0, 0.2, 0.4, 0.6, 0.8, 0.9):
        found, ext = 0, []
        for seed in range(20):
            rec, rng = copy.deepcopy(base), random.Random(seed)
            for t in rec["ticks"]:
                if "fix" in t and rng.random() < share:
                    t["fix"]["speed_mps"] = -1
            r = filter_recording(rec, b, params)
            found += bool(r["rides"])
            nav = [x for x in r["rides"] if x["to_station"] == "jerusalem-navon"]
            if nav:
                ext.append(5 * sum(s["loc_source"] == "extrapolated" for s in nav[0]["samples"]))
        span = f"median {statistics.median(ext)} s, max {max(ext)} s" if ext else "none"
        print(f"missing {round(share * 100)}%: rides {found}/20, F7 extension {span}")


if __name__ == "__main__":
    main()
