"""Question 2: the F7 profile against a profile derived from the physics alone.

mine() does not use SPEC.md's formula. It integrates a speed: the train goes at v until it must
brake at a to stand at the station at D, and on a run shorter than the braking distance it
stands at F and then brakes from sqrt(2 a dist). The model's ends.profile_s must agree with it on
a grid of profile runs (D = dist / v + v / (2a)) and fitted runs (D = T, v' the slower root),
and must be monotone, continuous at the change, at or below v between any two times, 0 at
tau = 0 and dist at tau = D.
"""
import math
import random

import kit
from privacy_ref.ends import profile_s

A = kit.P["f7_brake_mps2"]


def mine(tau, dist, v, a, D):
    brake_d = v * v / (2 * a)
    if brake_d <= dist:                       # room to brake from v
        t_c = (dist - brake_d) / v            # cruise time
        if tau <= t_c:
            return v * tau
        x = tau - t_c                          # seconds into the braking
        return v * t_c + v * x - a / 2 * x * x
    u = math.sqrt(2 * a * dist)               # the speed it can still brake from
    t_b = u / a                               # braking time
    t0 = D - t_b                              # stands at F until t0
    if tau <= t0:
        return 0.0
    x = tau - t0
    return u * x - a / 2 * x * x


def check(dist, v, D, label, worst):
    taus = sorted({0.0, D, max(0.0, D - v / A), *[D * i / 400 for i in range(401)],
                   *[max(0.0, D - v / A) + e for e in (-1e-9, 1e-9, -1e-3, 1e-3) if 0 <= D - v / A + e <= D]})
    prev = None
    for tau in taus:
        s = profile_s(tau, dist, v, A, D)
        m = mine(tau, dist, v, A, D)
        worst["diff"] = max(worst["diff"], abs(s - m))
        assert abs(s - m) <= 1e-6 * max(1.0, dist), (label, dist, v, D, tau, s, m)
        assert -1e-9 <= s <= dist + 1e-9 * max(1.0, dist), (label, "range", dist, v, D, tau, s)
        if prev is not None and tau > prev[0]:
            sp = (s - prev[1]) / (tau - prev[0])
            assert sp >= -1e-6, (label, "back", dist, v, D, tau)
            if tau - prev[0] > 1e-6:
                worst["over_v"] = max(worst["over_v"], sp - v)
                assert sp <= v + 1e-6, (label, "faster", dist, v, D, tau, sp)
        prev = (tau, s)
    assert profile_s(0.0, dist, v, A, D) == 0.0 or dist >= v * v / (2 * A), (label, "start")
    assert abs(profile_s(D, dist, v, A, D) - dist) <= 1e-9 * max(1.0, dist), (label, "end")
    worst["over_dist"] = max(worst["over_dist"], max(profile_s(t, dist, v, A, D) for t in taus) - dist)


def main():
    rng = random.Random(36)
    worst = {"diff": 0.0, "over_v": -1e9, "over_dist": -1e9}
    n_profile = n_fit = n_short = n_slow_fit = 0
    dists = [1e-6, 0.01, 1.0, 20.0, 63.9, 64.0, 64.1, 300.0, 1000.0, 2500.0, 17300.0, 20000.0]
    vs = [8.0, 8.000001, 12.5, 16.0, 25.0, 40.0, 50.0, 70.0]
    for _ in range(3000):
        dists.append(rng.uniform(0.0, 20000.0) if rng.random() < 0.7 else rng.uniform(0.0, 700.0))
        vs.append(rng.uniform(8.0, 60.0))
    for dist, v in zip(dists * 3, [x for x in vs for _ in range(1)] * 3 + vs):
        D = dist / v + v / (2 * A)
        check(dist, v, D, "profile", worst)
        n_profile += 1
        n_short += dist < v * v / (2 * A)
        # the fit: any T from the least possible to D
        t_min = math.sqrt(2 * dist / A)
        for T in (t_min, math.nextafter(t_min, math.inf), t_min + 1e-6, rng.uniform(t_min, D), D - 1e-9):
            if T >= D or T * T < 2 * dist / A:
                continue
            vf = A * (T - math.sqrt(T * T - 2 * dist / A))
            if not 0 < vf <= 50:
                continue
            assert vf * vf / (2 * A) <= dist * (1 + 1e-9) + 1e-12, ("fit room", dist, T, vf)
            assert abs(dist / vf + vf / (2 * A) - T) <= 1e-6 * T, ("fit D", dist, T, vf)
            check(dist, vf, T, "fit", worst)
            n_fit += 1
            n_slow_fit += vf < 8
    print(f"profile runs {n_profile} ({n_short} shorter than the braking distance), fitted runs {n_fit} "
          f"({n_slow_fit} with v' below 8 m/s)")
    print(f"largest difference to the derived profile: {worst['diff']:.3e} m")
    print(f"fastest step above v: {worst['over_v']:.3e} m/s; farthest past dist: {worst['over_dist']:.3e} m")

    # the ticks of a real run: 5 s ticks, also with an odd phase, steps between neighbours
    top = 0.0
    for _ in range(2000):
        dist, v = rng.uniform(1.0, 20000.0), rng.uniform(8.0, 60.0)
        D = dist / v + v / (2 * A)
        phase = rng.choice([5.0, 5.0, rng.uniform(0.001, 5.0)])
        taus = [0.0] + [phase + 5.0 * i for i in range(int(D // 5) + 2) if phase + 5.0 * i <= D]
        ss = [profile_s(t, dist, v, A, D) for t in taus]
        for (t1, s1), (t2, s2) in zip(zip(taus, ss), zip(taus[1:], ss[1:])):
            top = max(top, (s2 - s1) / (t2 - t1) - v)
            assert s2 >= s1
    print(f"5 s ticks, 2,000 runs: fastest step above v {top:.3e} m/s, none goes back")


if __name__ == "__main__":
    main()
