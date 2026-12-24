"""Review W11, S1 b: two recordings on which the reference model publishes samples inside a
zone of the ride's own end station. Line a1, fixes exactly on the centerline, 25 m/s.

  python hand_s1.py <out dir>

h1-back-fix    Tel Aviv HaHagana to the airport; fixes at 10,600 and 10,725 m lie in the airport
               zone (10,554 to 11,413), the last fix is back at 10,400 m, then one tick without
               a fix and a gap in the ticks (the port author's case, built again here).
h2-stand       HaHagana to the airport, 160 s at the platform (10,942 m) with a fix every 5 s,
               on to 14,000 m; 600 s without a tick; from 3,000 m to 10,400 m, one tick without
               a fix, a gap in the ticks.
h3-stand-full  h2 with a tick every 5 s up to the stop (no gap in the ticks)."""
import pathlib
import sys

sys.path.insert(0, str(next(p / "tools" / "privacy_ref" for p in pathlib.Path(__file__).resolve().parents if (p / "tools" / "privacy_ref").is_dir())))
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.legs import station_at  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import bundle_path, latest_geom_version, load_params  # noqa: E402
from gen.codec import encode_case  # noqa: E402

geom = latest_geom_version()
bundle = Bundle.load(bundle_path(geom))
params = load_params()


class R:
    def __init__(self):
        self.ticks, self.t = [], 0

    def fix(self, m, speed=25.0):
        lat, lon = bundle.latlon(("a1", m))
        self.ticks.append({"t_ms": self.t, "fix": {"lat": lat, "lon": lon, "acc_m": 8.0, "fix_t_ms": self.t,
                                                    "speed_mps": speed, "mock": False}})
        self.t += 5000

    def none(self):
        self.ticks.append({"t_ms": self.t})
        self.t += 5000

    def run(self, m0, m1, step=125.0):
        m = m0
        while m <= m1:
            self.fix(m)
            m += step


def h1():
    r = R()
    r.run(100.0, 10725.0)
    r.fix(10400.0)
    r.none()
    r.t += 120000
    r.none()
    return r


def h2(full=False):
    r = R()
    r.run(100.0, 10850.0)
    for _ in range(32):
        r.fix(10942.0, speed=0.0)
    r.run(11000.0, 14000.0)
    r.t += 600000
    r.run(3000.0, 10400.0)
    if full:
        for _ in range(26):
            r.none()
    else:
        r.none()
        r.t += 120000
        r.none()
    return r


out = pathlib.Path(sys.argv[1])
out.mkdir(parents=True, exist_ok=True)
for name, r in (("h1-back-fix", h1()), ("h2-stand", h2()), ("h3-stand-full", h2(True))):
    rec = {"filter_version": 1, "geom_version": geom, "wall_ms_at_t0": 1797919200000, "ticks": r.ticks}
    res = filter_recording(rec, bundle, params)
    case = {"case_id": name, "kind": "review-s1", "geometry": geom, "recording": rec, "expected": res}
    (out / f"{name}.json").write_text(encode_case(case) + "\n")
    print(name, len(r.ticks), "ticks; model legs", res["legs"])
    for ride in res["rides"]:
        s = ride["samples"]
        inz = [x for x in s if station_at(bundle, (x["line"], x["m"])) in (ride["from_station"], ride["to_station"])]
        slow = [x for x in inz if x.get("speed_mps") == 0.0]
        print(f"   model ride {ride['from_station']} > {ride['to_station']} ticks {s[0]['tick']}..{s[-1]['tick']}, {len(s)} samples;"
              f" {len(inz)} in a zone of its own end station (ticks {[x['tick'] for x in inz][:4]}...), {len(slow)} of them at 0 m/s")
