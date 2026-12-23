"""A per-second timeline of where the phone is, and how it becomes 5 s ticks with fixes
and faults. Kept apart from the scenario choice in scenarios.py."""

from __future__ import annotations

from privacy_ref.synth import beside

from .motion import gauss_lateral, train_profile, walk


class Timeline:
    def __init__(self, bundle, rng):
        self.bundle = bundle
        self.rng = rng
        self.sec = []  # per second: None (no fix) or (lat, lon, speed)
        self.lab = []  # per second: ground truth (train, tunnel, platform, walk, home,
        # indoors, vehicle); it never enters the recording

    def _add(self, entry, label):
        self.sec.append(entry)
        self.lab.append(label)

    def pop(self):
        self.lab.pop()
        return self.sec.pop()

    def cut(self, n):
        del self.sec[n:]
        del self.lab[n:]

    # ---- motion parts ----------------------------------------------------------
    def train(self, path, stop_at, cruise, sigma, bias, crawl_m=0.0, dead_reckon=False,
              fix_in_tunnel_m=0.0, dark=None):
        """fix_in_tunnel_m: the fix lasts this far into a tunnel; dark: a function of the distance,
        true where the phone has no fix at all."""
        rng = self.rng
        for s, v in train_profile(rng, path.length, stop_at, cruise, crawl_m):
            line, m = path.pos(s)
            in_tunnel = path.tunnel_at(s, -fix_in_tunnel_m)
            if (dark and dark(s)) or in_tunnel and not (dead_reckon and not path.tunnel_at(s, -100.0)):
                self._add(None, "tunnel")
                continue
            lat, lon = beside(self.bundle, line, m, gauss_lateral(rng, sigma, bias))
            self._add((lat, lon, v), "train")

    def dwell(self, line, m, lateral, seconds, speed=0.0, wobble=3.0, label="home"):
        for _ in range(int(seconds)):
            lat, lon = beside(self.bundle, line, m, lateral + self.rng.gauss(0, wobble))
            self._add((lat, lon, speed), label)

    def walk(self, line, m, lat_from, lat_to):
        for d in walk(self.rng, lat_from, lat_to):
            lat, lon = beside(self.bundle, line, m, d)
            self._add((lat, lon, 1.4), "walk")

    def walk_along(self, path, lateral, speed=1.4):
        """A walk along the track (inside the corridor when lateral is small)."""
        s = 0.0
        while s <= path.length:
            line, m = path.pos(s)
            lat, lon = beside(self.bundle, line, m, lateral + self.rng.gauss(0, 3.0))
            self._add((lat, lon, speed), "walk")
            s += speed

    def vehicle(self, path, speed, lateral, wobble=2.0):
        """A car or bus beside the track at a fixed sideways distance."""
        s = 0.0
        while s <= path.length:
            line, m = path.pos(s)
            lat, lon = beside(self.bundle, line, m, lateral + self.rng.gauss(0, wobble))
            self._add((lat, lon, max(0.0, speed + self.rng.gauss(0, 0.5))), "vehicle")
            s += speed

    def nothing(self, seconds, label="indoors"):
        for _ in range(int(seconds)):
            self._add(None, label)

    # ---- ticks ---------------------------------------------------------------
    def ticks(self, faults, max_ticks=3600):
        rng = self.rng
        n = min(max_ticks, max(1, len(self.sec) // 5))
        ticks, last_fix_t = [], None
        for k in range(n):
            t = 5000 * k + 400 + int(rng.uniform(-300, 300))
            sec = min(len(self.sec) - 1, t // 1000)
            st = self.sec[sec]
            if st is None:
                ticks.append({"t_ms": t, "label": self.lab[sec]})
                continue
            lat, lon, v = st
            age = int(rng.uniform(0, 1500))
            fx = {"lat": lat, "lon": lon, "acc_m": round(rng.uniform(3, 18), 1),
                  "fix_t_ms": t - age, "mock": False}
            mode, share = faults.get("speed", (None, 0.0))
            if mode is None or rng.random() >= share:
                fx["speed_mps"] = round(max(0.0, v + rng.gauss(0, 0.4)), 2)
            elif mode == "minus_one":
                fx["speed_mps"] = -1
            ticks.append({"t_ms": t, "fix": fx, "label": self.lab[sec]})
            last_fix_t = fx["fix_t_ms"]
        self._faults(ticks, faults)
        return ticks

    def _faults(self, ticks, f):
        rng = self.rng
        fix_ids = [i for i, t in enumerate(ticks) if "fix" in t]
        if not fix_ids:
            return
        for _ in range(f.get("stale", 0)):
            i = rng.choice(fix_ids)
            ticks[i]["fix"]["fix_t_ms"] = ticks[i]["t_ms"] - int(rng.uniform(6000, 30000))
        for _ in range(f.get("duplicate", 0)):
            i = rng.choice(fix_ids)
            prev = [j for j in fix_ids if j < i]
            if prev:
                ticks[i]["fix"] = dict(ticks[prev[-1]]["fix"])
        for _ in range(f.get("out_of_order", 0)):
            i = rng.choice(fix_ids)
            prev = [j for j in fix_ids if j < i]
            if prev:
                ticks[i]["fix"]["fix_t_ms"] = ticks[prev[-1]]["fix"]["fix_t_ms"] - 700
        for _ in range(f.get("mock", 0)):
            ticks[rng.choice(fix_ids)]["fix"]["mock"] = True
        for _ in range(f.get("poor_accuracy", 0)):
            ticks[rng.choice(fix_ids)]["fix"]["acc_m"] = round(rng.uniform(35, 80), 1)
        for _ in range(f.get("outliers", 0)):
            run = rng.choice([1, 2, 3])
            i = rng.choice(fix_ids)
            along_track = rng.random() < 0.5
            jump_m = rng.uniform(300, 3000) * rng.choice([-1, 1])
            side = rng.uniform(200, 2000) * rng.choice([-1, 1])
            for j in range(i, min(len(ticks), i + run)):
                fx = ticks[j].get("fix")
                if fx is None:
                    continue
                d, line, m = self.bundle.nearest(fx["lat"], fx["lon"])
                ln = self.bundle.by_id[line]
                if along_track:
                    m2 = min(max(m + jump_m, 0.0), ln.length_m)
                    fx["lat"], fx["lon"] = beside(self.bundle, line, m2, rng.uniform(-20, 20))
                else:
                    fx["lat"], fx["lon"] = beside(self.bundle, line, m, side)
                fx["acc_m"] = round(rng.uniform(4, 10), 1)
        for _ in range(f.get("tick_gaps", 0)):
            if len(ticks) < 40:
                break
            i = rng.randrange(5, len(ticks) - 20)
            del ticks[i:i + rng.randint(1, 12)]
