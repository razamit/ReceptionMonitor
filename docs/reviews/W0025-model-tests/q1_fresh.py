"""Q1, family 2: fresh journeys of the privacy generator (gen.scenarios), with a tick loop of
my own in place of the generator's even one. The phone is where the journey puts it at the
time of each tick, so late and bunched ticks are real ones.

usage: q1_fresh.py <scenario> <style> <first seed> <count>
scenario: plain, special, signal, long_run
style: late (a quarter of the ticks up to 9 s late, some 16 to 65 s), bunched (late, then two
ticks 1 to 2 s apart), coarse (accuracy 20 to 50 m with that much error along and across),
lag (the speed field is the speed of 4 s before), under1 (some ticks under a second apart)."""
import math
import random
import sys

from kit import G, GEOM, Tally, judge  # first: sets the path

from gen import timeline  # noqa: E402
from gen.scenarios import World, build_trace  # noqa: E402

STYLE = "late"


def ticks(self, faults, max_ticks=3600):
    rng, out, t = self.rng, [], 400
    while t < len(self.sec) * 1000 and len(out) < max_ticks:
        sec = t // 1000
        st, tick = self.sec[sec], {"t_ms": t, "label": self.lab[sec]}
        if st is not None:
            lat, lon, v = st
            acc = round(rng.uniform(3, 18), 1)
            if STYLE == "coarse" and rng.random() < 0.8:
                acc = round(rng.uniform(20, 50), 1)
                r, a = abs(rng.gauss(0, acc / 2.5)), rng.uniform(0, 2 * math.pi)
                lat += r * math.sin(a) / 111320
                lon += r * math.cos(a) / (111320 * math.cos(math.radians(lat)))
            if STYLE == "lag" and self.sec[max(0, sec - 4)] is not None:
                v = self.sec[max(0, sec - 4)][2]
            fx = {"lat": lat, "lon": lon, "acc_m": acc, "fix_t_ms": t - int(rng.uniform(0, 1500)), "mock": False}
            mode, share = faults.get("speed", (None, 0.0))
            if mode is None or rng.random() >= share:
                fx["speed_mps"] = round(max(0.0, v + rng.gauss(0, 0.4)), 2)
            elif mode == "minus_one":
                fx["speed_mps"] = -1
            tick["fix"] = fx
        out.append(tick)
        r, dt = rng.random(), 5000 + rng.uniform(-300, 300)
        if STYLE == "late":
            dt += rng.uniform(0, 9000) if r < 0.25 else rng.uniform(11000, 60000) if r < 0.265 else 0
        elif STYLE == "bunched":
            dt = rng.uniform(1000, 2000) if r < 0.3 else rng.uniform(8000, 9500) if r < 0.6 else dt
        elif STYLE == "under1":
            dt = rng.uniform(150, 950) if r < 0.03 else dt
        t += int(dt)
    self._faults(out, faults)
    return out


timeline.Timeline.ticks = ticks
scenario, STYLE, first, count = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4])
world = World(G, GEOM)
tally = Tally(f"{scenario} {STYLE} {first}+{count}")
flags = {"plain": {}, "special": {"special": True}, "signal": {"signal": True}, "long_run": {"long_run": True}}[scenario]
for seed in range(first, first + count):
    rec, parts = build_trace(world, seed, **flags)
    for ride, check, pair, names in judge(rec):
        tally.add(f"{seed} {'|'.join(p for p in parts if not p.startswith('fault'))}", ride, check, pair, names)
tally.report()
