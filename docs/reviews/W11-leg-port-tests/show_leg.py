"""Review W11, S1: print the F6 view of one case: the placed ticks of each kept leg as runs of
(station or -, source), with the tick ranges, from the model's positions. python show_leg.py <case file>"""
import pathlib
import sys

sys.path.insert(0, str(next(p / "tools" / "privacy_ref" for p in pathlib.Path(__file__).resolve().parents if (p / "tools" / "privacy_ref").is_dir())))
from privacy_ref import model as M  # noqa: E402
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.legs import station_at, zone_distance  # noqa: E402
from privacy_ref.paths import bundle_path, load_params  # noqa: E402
from gen.codec import decode_case  # noqa: E402

case = decode_case(pathlib.Path(sys.argv[1]).read_text())
params = load_params()
bundle = Bundle.load(bundle_path(case["case"]["geometry"]) if not case["case"]["geometry"].startswith("synthetic") else
                     pathlib.Path(bundle_path()).parents[2] / "fixtures/privacy/geometry" / (case["case"]["geometry"] + ".json"))
seen = []
orig = M.clip


def spy(leg, placed, b, p, hits):
    ticks = sorted(placed)
    runs = []
    for k in ticks:
        st = station_at(b, placed[k][0])
        tag = (st or "-", placed[k][1][:3])
        if runs and runs[-1][0] == tag and runs[-1][2] == k - 1:
            runs[-1][2] = k
        else:
            runs.append([tag, k, k])
    res = orig(leg, placed, b, p, hits)
    print(f"leg {leg.first}-{leg.last} f7_start={leg.ext_start and (leg.ext_start['station'], leg.ext_start['mode'], sorted(leg.ext_start['ticks']))}"
          f" f7_end={leg.ext_end and (leg.ext_end['station'], leg.ext_end['mode'], sorted(leg.ext_end['ticks']))}")
    for (st, src), k1, k2 in runs:
        pos = placed[k1][0]
        print(f"   {k1:4d}-{k2:4d} {src} {st:22s} from {pos[0]} {pos[1]:.0f}  t={infos_t[k1] / 1000:.0f}s")
    print("   model:", res and (res[1], res[2], res[0][0], res[0][-1], "a", res[3], "b", res[4]))
    return res


infos_t = [t["t_ms"] for t in case["recording"]["ticks"]]
M.clip = spy
res = M.filter_recording(case["recording"], bundle, params)
print(case["case"].get("parts"))
print("legs", res["legs"])
