# 0036: the F7 profile stands at the last fix and then covers the run at up to 130 m/s

Status: fixed in the spec, the model and the fixtures on branch `fix4-w04-f7-profile` (W04 report,
section "F7 profile fix"). Open: the ports, W11 and W19. Found by the plan for the server re-check
(`docs/plans/2026-12-23-server-recheck.md` on branch `w0025-server-recheck`, section 0).

## Symptom
A ride to or from Jerusalem Navon whose last fix is before the long tunnels gets positions in the
tunnel that no train can have: it stands at the last fix for minutes, then goes at up to 130 m/s.

## Cause
SPEC.md F7 step 6 said "cruise at v, then brake at a", but wrote it as
`min(v * tau, dist - (a/2) * (D - tau)^2)`. With `D = dist/v + v/(2a)` the difference of the two is
`(a/2) * (D - tau - v/a)^2`, never negative. So `min` always took the braking formula, also where the
train cruises. The model (`ends.py`) and both ports follow the text.

## Evidence
Airport to Navon and back, `gen/edge_f7_run.py`, C7 as `slow_stretch_s` measures it (cap 600 s):

| Speed, run without a fix | Slow stretch before, arriving / leaving | Fastest step before | After, both ways |
|---|---|---|---|
| 16 m/s, 17.3 km | 830 / 830 s | 129 m/s | 0 s, 16 m/s |
| 19 m/s, 17.3 km | 660 / 665 s | 130 m/s | 0 s, 19 m/s |
| 25 m/s, 17.3 km | 450 / 450 s | 130 m/s | 0 s, 25 m/s |
| 40 m/s, 15.8 km | 180 / 180 s | 123 m/s | 0 s, 40 m/s |

The server's C7 would refuse the slow rides, and C4 (60 m/s) quarantines all of them.

Why nobody saw it: no check looked at the speed along an F7 run, and every stored ride on the real
bundle had a run of under 1.8 km. The synthetic cases had runs of 10 to 20 km, but nothing asked how
the train covered them.

## Fix
Cruise while `D - tau > v / a`, brake after. D, the fit of step 5, the stations and which ticks are
extension ticks stay. SPEC.md F7 step 6 also says what happens on a run shorter than the braking
distance, on a fit and on a departure. Invariant 8 and `f7_profile` now check the shape of every run.

## Left
- Android `UndergroundExtension.kt` (W11) and iOS `UndergroundExtender.swift` (W19) still have the old
  formula. What to change: item 12 of the third round port list in `docs/reports/W04.md`.

Done since: the mutants (all of `profile_s` killed by stored cases), 20 stored cases with random journeys
to and from Navon, and every 10th case of `gen/platform_cases.py`; eight fresh seed bases, 4,000 cases with 270
long runs, no failure.
