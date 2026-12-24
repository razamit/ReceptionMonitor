"""Review W11, S1: whole recordings around Ben Gurion Airport (the only underground station of
the real bundle that a leg can see with a fix and pass through), made by this file's own
generator, not the model's. A recording is a few train passes along one route (ayalon from
Savidor, a1, the modiin line to Paatei Modiin), with gaps without ticks between them, missed
ticks before a stop or after a start, dropped ticks after a zone, a fix that jumps back, and
walks off the train at the ends. Every tick carries a label and the true route position.

  python gen_s1.py <out dir> <count> <seed base> [family|free]

Writes case files in the fixture format with the model's result as `expected`, and
`truth/<case>.json` beside them."""
import json
import math
import pathlib
import random
import sys

TOOLS = next(p / "tools" / "privacy_ref" for p in pathlib.Path(__file__).resolve().parents if (p / "tools" / "privacy_ref").is_dir())
sys.path.insert(0, str(TOOLS))
from privacy_ref.geo import Bundle  # noqa: E402
from privacy_ref.model import filter_recording  # noqa: E402
from privacy_ref.paths import bundle_path, latest_geom_version, load_params  # noqa: E402
from gen.codec import encode_case  # noqa: E402

A1_END = 24391.0  # a1 joins the modiin line here
AP = (10554.0, 11413.0, 10942.0)  # the airport zone and its m on a1
ZONES = {  # route coordinate ranges of the stations on the route
    "tel-aviv-savidor": (-4195.0, -3185.0), "tel-aviv-hashalom": (-2703.0, -1823.0),
    "tel-aviv-hahagana": (-416.0, 476.0), "ben-gurion-airport": (10554.0, 11413.0),
    "paatei-modiin": (25834.0, 26906.0),
}
R_MIN, R_MAX = -4700.0, 27500.0


def pos_of(r):
    if r < 0:
        return ("ayalon", 5786.0 + r)
    if r <= A1_END:
        return ("a1", r)
    return ("modiin", r - A1_END)


class Rec:
    def __init__(self, bundle, rng):
        self.b, self.rng, self.ticks, self.truth, self.t = bundle, rng, [], [], 0

    def tick(self, label, r=None, fix=True, speed=None, off=None, acc=None):
        """One tick at the current time. off = metres away from the track (a walk)."""
        t = {"t_ms": self.t}
        if fix and r is not None:
            lat, lon = self.b.latlon(pos_of(r))
            n, e = self.rng.gauss(0, 2.0), self.rng.gauss(0, 2.0)
            if off:
                n += off
            lat += n / 111000.0
            lon += e / (111000.0 * math.cos(math.radians(lat)))
            fx = {"lat": round(lat, 7), "lon": round(lon, 7), "acc_m": acc or self.rng.choice([4.0, 8.0, 12.0, 20.0]),
                  "fix_t_ms": self.t - self.rng.choice([0, 0, 500, 1500]), "mock": False}
            if speed is not None:
                fx["speed_mps"] = speed
            t["fix"] = fx
        self.ticks.append(t)
        self.truth.append({"label": label, "r": r})

    def wait(self, s):
        self.t += int(s * 1000)

    def train(self, r0, r1, v, drop_after_zone=False, nofix=None, drops=None, missing_speed=False):
        """A pass from r0 to r1 at v, a tick every 5 s. drops: (from_r, to_r) ranges whose ticks
        are missing altogether; nofix: ranges whose ticks have no fix."""
        d = 1 if r1 > r0 else -1
        r, was_in = r0, None
        skip = 0
        while (r1 - r) * d >= 0:
            inside = next((s for s, (lo, hi) in ZONES.items() if lo <= r <= hi), None)
            if drop_after_zone and was_in and not inside:
                skip = self.rng.choice([3, 4, 5, 8])
                drop_after_zone = False
            was_in = inside
            dropped = skip > 0 or any(lo <= r <= hi for lo, hi in drops or [])
            skip = max(0, skip - 1)
            if not dropped:
                nf = any(lo <= r <= hi for lo, hi in nofix or [])
                sp = None if missing_speed else round(v + self.rng.uniform(-0.5, 0.5), 2)
                self.tick("train", r, fix=not nf, speed=sp)
            self.wait(5)
            r += d * v * 5
        return r - d * v * 5

    def missed(self, label="tunnel", near=None, far=125):
        """No fix: `near` ticks 5 s apart, then nothing, then one tick `far` s later."""
        for _ in range(near if near is not None else self.rng.choice([1, 1, 2, 3])):
            self.tick(label, None, fix=False)
            self.wait(5)
        self.wait(far - 5)
        self.tick(label, None, fix=False)
        self.wait(5)

    def walk(self, r, seconds, away=True):
        """Off the train: 1.3 m/s away from the track at r (or along it when not away)."""
        for i in range(int(seconds // 5)):
            off = 1.3 * 5 * (i + 1) if away else 0.0
            rr = r if away else r + 1.3 * 5 * (i + 1)
            self.tick("walk", rr, speed=1.3, off=off)
            self.wait(5)


def band_taus(dist, edge, v, a=0.5):
    """F7 step 6 for a run of `dist` m to the station whose zone starts `edge` m before it:
    D, and the tick times tau = 5k whose profile position lies 20 to 280 m short of the zone."""
    D = dist / v + v / (2 * a)
    taus = []
    for k in range(1, int(D // 5) + 1):
        tau, left = 5.0 * k, D - 5.0 * k
        s = v * tau if left > v / a else max(0.0, dist - (a / 2) * left * left)
        if 20 <= (dist - edge) - s <= 280:
            taus.append(tau)
    return D, taus


def f7_gap(rec, rng, r_f, v, arrival):
    """The ticks without a fix on the airport side of the fix at r_f: one whose profile
    position lies just short of the zone (when there is one), some nearer the fix, and one
    after the profile ends. Called after the last fix (arrival) or before the first (departure);
    the time is left where the next tick belongs."""
    dist = abs(r_f - AP[2])
    edge = AP[2] - AP[0] if r_f < AP[2] else AP[1] - AP[2]
    D, band = band_taus(dist, edge, v)
    mode = rng.random()
    if band and mode < 0.75:
        outer = rng.choice(band)
        taus = sorted({outer} | {t for t in (5.0 * k for k in range(1, int(outer // 5))) if rng.random() < 0.3})
    elif mode < 0.9:
        taus = [5.0 * k for k in range(1, int(D // 5) + 1)]  # every tick: some land in the zone
    else:
        taus = []
    far = D + rng.choice([10, 40, 120]) if rng.random() < 0.9 else max(5.0, D - rng.choice([5, 20]))
    far = 5.0 * math.ceil(far / 5)
    seq = [t for t in taus if t < far] + [far]
    if arrival:  # rec.t is 5 s after the fix
        t_f = rec.t - 5000
        for tau in seq:
            rec.t = t_f + int(tau * 1000)
            rec.tick("tunnel" if tau < far else "platform", None, fix=False)
        rec.wait(5)
    else:  # rec.t is where the outermost tick goes; the fix follows at rec.t + far
        t_f = rec.t + int(far * 1000)
        for tau in reversed(seq):
            rec.t = t_f - int(tau * 1000)
            rec.tick("tunnel" if tau < far else "platform", None, fix=False)
        rec.t = t_f


def near_ap(rng, side):
    """A route position 20 to 700 m outside the airport zone, west (-1) or east (+1) of it."""
    gap = rng.choice([80, 154, 250, 450, 700, 1000, 1400, 1900, 2400]) + rng.uniform(-15, 15)
    return AP[0] - gap if side < 0 else AP[1] + gap


def far_point(rng, side):
    """Where a pass can start or end away from the airport on that side of it."""
    if side < 0:
        return rng.choice([-4400.0, -3600.0, -2300.0, -100.0, 100.0, 300.0, 900.0, 3000.0, 5500.0, 8000.0, 9500.0])
    return rng.choice([12500.0, 14000.0, 17000.0, 21000.0, 24000.0, 25500.0, 26200.0, 26700.0, 27300.0])


def jump(rec, r_from, r_to, rng, slow=0.1):
    """No ticks while the train gets from r_from to r_to: mostly fast enough for a train step."""
    dist = abs(r_to - r_from)
    v = rng.uniform(2, 7) if rng.random() < slow else rng.uniform(9, 30)
    rec.wait(min(max(20.0, dist / v), rng.choice([1150, 1150, 1150, 1300])))


def family(rec, rng):
    """Passes all one way. The first leaves the airport and the last arrives at it, both with
    missed ticks; passes between them run through its zone."""
    d = rng.choice([1, -1])
    v = rng.choice([16.0, 20.0, 25.0, 30.0, 36.0])
    parts = [f"family d={d} v={v}"]
    # departure from the airport: missed ticks, then the first fix just past the zone
    start = near_ap(rng, d)
    if rng.random() < 0.9:
        f7_gap(rec, rng, start, v, arrival=False)
        parts.append("missed-start")
    if rng.random() < 0.2:  # a first fix that lies back in the zone or a fix that jumps
        rec.tick("train", start + d * rng.uniform(200, 420), speed=v)
        rec.wait(5)
        parts.append("jump-fix-start")
    last = rec.train(start, far_point(rng, d), v, drop_after_zone=rng.random() < 0.3)
    for i in range(rng.choice([0, 1, 1, 2])):  # passes through the zone
        a = far_point(rng, -d)
        jump(rec, last, a, rng)
        last = rec.train(a, far_point(rng, d), rng.choice([16.0, 25.0, 33.0]), drop_after_zone=rng.random() < 0.8,
                         nofix=[(AP[0] - 200, AP[1] + 200)] if rng.random() < 0.25 else None)
        parts.append("through")
    a = far_point(rng, -d)
    jump(rec, last, a, rng)
    v2 = rng.choice([16.0, 20.0, 25.0, 30.0])
    stop = near_ap(rng, -d)
    last = rec.train(a, stop, v2, drop_after_zone=rng.random() < 0.3)
    if rng.random() < 0.2:
        rec.tick("train", last - d * rng.uniform(200, 420), speed=v2)
        rec.wait(5)
        parts.append("jump-fix-end")
    if rng.random() < 0.9:
        f7_gap(rec, rng, last, v2, arrival=True)
        parts.append("missed-stop")
    if rng.random() < 0.4:
        rec.walk(AP[2], rng.choice([60, 300]))
    return parts


def free(rec, rng):
    """One to four passes either way with anything between them."""
    parts = ["free"]
    d = rng.choice([1, -1])
    last = None
    if rng.random() < 0.3:
        rec.walk(rng.choice([100.0, 10900.0, 26300.0]), rng.choice([30, 120]))
    for i in range(rng.choice([1, 2, 2, 3, 4])):
        if i and rng.random() < 0.35:
            d = -d
        v = rng.choice([12.0, 16.0, 20.0, 25.0, 30.0, 36.0])
        a = near_ap(rng, rng.choice([1, -1])) if rng.random() < 0.4 else rng.uniform(R_MIN, R_MAX)
        b = near_ap(rng, rng.choice([1, -1])) if rng.random() < 0.4 else rng.uniform(R_MIN, R_MAX)
        if (b - a) * d < 0:
            a, b = b, a
        if abs(b - a) < 500:
            continue
        if last is not None:
            kind = rng.random()
            if kind < 0.6:
                jump(rec, last, a, rng, slow=0.25)
            elif kind < 0.8:
                rec.walk(last, rng.choice([30, 90, 240]), away=rng.random() < 0.5)
            else:
                a = last + d * v * 5
                if (b - a) * d < 500:
                    b = a + d * 3000
        b = min(max(b, R_MIN), R_MAX)
        ap_start = 0 < (a - AP[2]) * d < 3400 and not AP[0] <= a <= AP[1]
        if ap_start and rng.random() < 0.7:
            f7_gap(rec, rng, a, v, arrival=False)
        elif rng.random() < 0.3:
            rec.tick("platform", None, fix=False)
            rec.wait(rng.choice([30, 60, 125]))
            for _ in range(rng.choice([0, 1, 2, 4])):
                rec.tick("tunnel", None, fix=False)
                rec.wait(5)
        if rng.random() < 0.15:
            rec.tick("train", a + d * rng.uniform(150, 450), speed=v)
            rec.wait(5)
        nofix = [(x, x + rng.uniform(100, 900)) for x in [rng.uniform(R_MIN, R_MAX)]] if rng.random() < 0.4 else None
        drops = [(x, x + rng.uniform(100, 700)) for x in [rng.uniform(R_MIN, R_MAX)]] if rng.random() < 0.4 else None
        last = rec.train(a, b, v, drop_after_zone=rng.random() < 0.5, nofix=nofix, drops=drops,
                         missing_speed=rng.random() < 0.1)
        if rng.random() < 0.15:
            rec.tick("train", last - d * rng.uniform(150, 450), speed=v)
            rec.wait(5)
        ap_end = 0 < (AP[2] - last) * d < 3400 and not AP[0] <= last <= AP[1]
        if ap_end and rng.random() < 0.7:
            f7_gap(rec, rng, last, v, arrival=True)
        elif rng.random() < 0.3:
            rec.missed(near=rng.choice([0, 1, 2, 4, 8]), far=rng.choice([30, 60, 125]))
        parts.append(f"pass {a:.0f}>{b:.0f} v={v}")
    if rng.random() < 0.4 and last is not None:
        rec.walk(last, rng.choice([60, 300, 900]), away=rng.random() < 0.6)
    return parts


def build(bundle, seed, kind):
    rng = random.Random(seed)
    rec = Rec(bundle, rng)
    parts = (family if kind == "family" else free)(rec, rng)
    return rec, parts


def main():
    out, count, base = pathlib.Path(sys.argv[1]), int(sys.argv[2]), int(sys.argv[3])
    kind = sys.argv[4] if len(sys.argv) > 4 else "family"
    geom = latest_geom_version()
    params = load_params()
    bundle = Bundle.load(bundle_path(geom))
    (out / "truth").mkdir(parents=True, exist_ok=True)
    for i in range(count):
        rec, parts = build(bundle, base + i, kind)
        if len(rec.ticks) < 10:
            continue
        recording = {"filter_version": 1, "geom_version": geom, "wall_ms_at_t0": 1797919200000, "ticks": rec.ticks}
        res = filter_recording(recording, bundle, params)
        cid = f"s{base + i}"
        case = {"case_id": cid, "kind": "review-s1", "seed": base + i, "parts": parts, "geometry": geom,
                "recording": recording, "expected": res}
        (out / f"{cid}.json").write_text(encode_case(case) + "\n")
        (out / "truth" / f"{cid}.json").write_text(json.dumps(rec.truth))


if __name__ == "__main__":
    main()
