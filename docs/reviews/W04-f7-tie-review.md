# W04: review of the F7 profile fix and the F5 rule 1 tie fix

Reviewer: fresh helper (Fable 5.2 High). Diff: `f9c498d..ea62b52`, read on branch
`review-w04-round3c` at 64dd834. Scripts: `docs/reviews/W04-f7-tie-tests/`. No product code, model,
SPEC.md or stored case was changed.

Status: **S1 reached** (questions 1 and 2). Questions 3 and 4 and the verdict are not done, see
"Left for S2" at the end.

## Findings so far

None that blocks. Three notes, all for the text or the tests:

1. **Note, tests. No stored case and no test walks a profile over a junction.** On the real bundle
   no F7 path can cross one (Navon, Modiin Center and the airport are each reached along one line:
   from the Lod line the open length is 3,616 m, from the Ayalon line the path meets the HaHagana
   zone, from the Modiin line Navon is 29.5 km away). The model does it right on a bundle I built
   (`q2_model.py`, 12 runs, both ways along the first line, arriving and leaving, worst 0.005 m),
   but a port that places `s` on the first line only has nothing to fail on. One case on a
   synthetic bundle would close it. Low weight while the geometry has no such station.
2. **Note, text. One tick only in the stretch publishes no extrapolated sample**, and SPEC.md does
   not say so. The tick has `left = 0` and lies at the station, inside the zone, so F6 cuts it; the
   last tick before it is F, kilometres short, and the 300 m rule of F6 step 2 then ends the ride at
   the station before (`one_station` in `q2_model.py`). That is right by the rules, but the leg
   still reports `f7_end` with `fit`. Worth one sentence under "Stop pressed early".
3. **Note, text. The upper clamp.** SPEC.md says "the only clamp needed is the 0". True in exact
   arithmetic. In doubles the cruise part stays below `dist` by `v^2 / (2a)`, which is 64 m or more
   with v from step 4, and with v' it can pass `dist` only when F lies within about 0.03 mm of the
   station's `m` (by reasoning, see question 2). The model's `along` returns the path's end for an
   `s` past it. A port whose path walk fails on `s > dist` is safe in practice; a sentence "an `s`
   past the path's end is the station" costs nothing.

## Question 2: is the profile right?

**Derived before reading the code.** A train at v must stand at the station `dist` metres on. It
needs `v^2 / (2a)` metres and `v / a` seconds to brake. With room to brake it cruises for
`t_c = dist / v - v / (2a)` seconds, so the whole run lasts `D = t_c + v / a = dist / v + v / (2a)`,
which is step 4's D. At `tau <= t_c`: `s = v * tau`. After: with `left = D - tau` the train is
`(a/2) * left^2` short of the station (a body that stops in `left` seconds at a), so
`s = dist - (a/2) * left^2`. `tau <= t_c` is `left >= v / a`. At `left = v / a` both give
`dist - v^2 / (2a)` and both have speed v, so position and speed are continuous. This is SPEC.md's
formula; `>` or `>=` at the change is the same function.

- **Fit.** `v' = a * (T - r)` with `r = sqrt(T^2 - 2 dist / a)`. Then `dist / a = (T - r)(T + r) / 2`,
  so `dist / v' = (T + r) / 2` and `v' / (2a) = (T - r) / 2`: their sum is T, so D = T is the D of
  v', and the same formula holds with v'. `v'^2 / (2a) = a (T - r)^2 / 2 <= a (T - r)(T + r) / 2 = dist`:
  the fitted run always has room to brake. At `T^2 = 2 dist / a`, `v' / a = T` and the whole run is
  the brake part, starting at s = 0. SPEC.md says all of this and it is right.
- **Shorter than the braking distance** (`dist < v^2 / (2a)`, v from step 4 only). `D < v / a`, so
  there is no cruise part. `D >= sqrt(2 dist / a)` always (the two terms of D have that geometric
  mean), so `dist - (a/2) D^2 <= 0` at `tau = 0`: the 0 holds the train at F for
  `D - sqrt(2 dist / a)` seconds, then it moves at `sqrt(2 a dist) < v` and brakes. A departure
  mirrors it: the train reaches F early and stands there until `t(F)`. Not what a train does, but
  bounded (under `v / (2a)` seconds, 50 s at 50 m/s), on a fix the train really had, and the same as
  before the diff.
- **Distance 0** cannot occur: `Bundle._paths` drops a target equal to the start when a heading is
  forced, so F exactly at the station's `m` has no path and F7 does not apply. For a tiny `dist`
  the formula gives 0 until the last instant; nothing odd.
- **Departure.** `tau = |t - t(F)|`, s from F, so it is the same function. In `q2_model.py` every
  arriving trace run backwards in time gives the mirrored positions.
- **Monotone, never faster than v.** Cruise has speed v, brake has speed `a * left <= v`, the stand
  has 0.

**Measured** (`q2_profile.py`, about 3 s): `profile_s` against a profile that integrates the speed
and does not use SPEC.md's formula. 9,036 profile runs (2,619 shorter than the braking distance)
and 24,521 fitted runs (2,788 with v' below 8 m/s), `dist` from 1 micrometre to 20 km, v from 8 to
70 m/s, 400 times per run plus the change point and both sides of it. Largest difference
3.5e-10 m. Fastest step above v: 5.4e-9 m/s (rounding). Never past `dist`, never back, 0 at
`tau = 0` when the run has room to brake, `dist` at `tau = D`. On 5 s ticks with an odd first
tick, 2,000 runs: no step above v by more than 7e-13 m/s.

**In the whole model** (`q2_model.py`): a station V on a second line, 4 km past a junction, the
train on the first line from either side. Profile, fit and ticks of 4.7 s, arriving and leaving:
12 runs, each sample at most 0.005 m (the rounding of the stored `m`) from the derived profile laid
along the two lines; invariants 1 to 8 and `f7_profile` hold. One tick only: note 2.

**The clamps.** At 0: needed, and only on a run shorter than the braking distance; `along` does not
clamp a negative `s` (it would walk back behind F), so leaving the 0 out is caught, as the author's
mutant P10 shows. At `dist`: note 3. The margin with v': a pass needs `v'^2 / (2a)` below the
rounding of `v' * tau`, about `1e-16 * a * T^2 / dist` relative to `dist`. With `v' = dist / T`
nearly, that is `dist < 7e-9 * T^2`, and a fit needs `T < D`, under about 60 s for any real speed,
so `dist` below 0.03 mm.

**Answer: yes, the profile is right in every case I could build.**

## Question 1: can either change publish something that was hidden?

### The profile (F7 step 6)

By reasoning, checked against the code:

- Which ticks are extension ticks is `tau <= D`, untouched: no extension tick more than step 5
  allows. Step 5, v, D, the station and the stretch do not read the profile.
- `s` stays in `[0, dist]` on the path of step 2, and that path meets no zone of another station.
  So no position off the track, none past the station, no touch of a wrong station.
- The new `s` is never below the old one (the old was the lesser of the two formulas), so every
  extension tick is as near the station as before or nearer. Two effects follow, both named in
  SPEC.md's change list: more extension ticks fall inside the station's zone and F6 cuts them (less
  is published), and after a gap in the ticks the outermost extension tick can be within 300 m of
  the zone where it was not, so F7 sets the station and the ride goes to the underground station
  where it ended one station before. The second publishes more, but only extrapolated points in
  the tunnel, under the same conditions as any F7 ride without the gap (no usable fix until after
  D). The window is small: the old rule needed the gap to start at most 51.6 s before D, the new
  one at most `666 / v + v` s, 91 s at 8 m/s and 58 s at 16 m/s.

Measured: see "Runs" below.

### F5 rule 1 (the tie)

By reasoning:

- Inside a group `P * direction` never falls (F4 closes the group at the first step back), and
  every on fix between a group's first and last fix is in the group. So the fix with the largest
  value can lie before G's last fix only on a tie, and the new clause moves the split along that
  tie to G's last fix. No other split moves. (The author's test and report say the same.)
- The split is now always from G's last fix to H's first: G's last fix when the farthest fix is
  G's, a fix between them when that is farther, the tick before H's first fix when that one is
  farthest. So the earlier range holds all of G and the later range none of it, and the first
  moving fix of the later range is H's. Whatever lies between G's last and H's first fix, a stay
  of any length, slow fixes, fixes without a speed, off or rejected fixes, is after the last
  moving fix of one range or before the first of the other: in no leg, unless F7 takes it into
  its chain, and a chain takes only fixes at 8 m/s or more, 15 s apart.
- What the tied fixes do in the earlier range: they lengthen its last leg by the fixes at the
  farthest place. F6 keeps nothing from the first tick in the last station on, and these are the
  leg's last ticks, so they are published only before that station, as part of the way out. They
  were published before too (in the way back, when it was joined).
- F7 changes with it: with a tie the old rule put G's last fix right after the split, so the
  arrival had an empty stretch and the departure was not at the start of its range. Now a turn in
  the tunnel with a repeated last fix gets F7 at both ends, as it does without the repeat. This is
  what the author's 18 "keeps more" rides are.
- Several turns in a row: each pair is settled alone and the splits of G, H and H, I lie at or
  before H's first and at or after H's last fix, so they cannot cross.

Measured: see "Runs" below.

## Runs

All under `flock /tmp/rm-heavy.lock` but the two `q2` scripts (3 s and 2 s, one process).

**Profile, the 4,000 generated cases of `/tmp/rm-seeds`** (`q1_profile.py seeds`, 5,710 files with
the NI variants, made by the new model; the 1,298 whose legs report F7 run again with the old
profile):

| | |
|---|---|
| legs or station pairs differ | 0 |
| a `gps` or `interpolated` sample differs, or a tick changes its `loc_source` | 0 |
| the new profile publishes a tick that the old one did not | 0 |
| it publishes fewer | 2 cases, one extrapolated tick each |
| extrapolated ticks at another place | 64,361 of 70,363, in 1,121 cases |
| of those, farther from the F7 station than before | 0 |

**Profile, a gap in the ticks** (`q1_profile.py gap`): airport to Navon, last fix at km 36.66, ticks
every 5 s up to `gap` seconds before D, the next one 30 s after D. 40 traces, v of 9 to 40 m/s, gap
of 0 to 150 s. One differs: 16 m/s with a gap of 55 s gives no ride under the old profile and
airport to Navon with 208 extrapolated samples under the new one. At 45 s both give the ride, at
70 s neither. That is the window computed above (51.6 s old, 57.6 s new at 16 m/s). At 25 and
40 m/s the brake part is longer than the window and nothing differs. At 9 and 12 m/s D is over
1,200 s and F7 does not apply.

**Tie, turns drawn at random** (`q1_tie.py 1 600`, the header lists what is drawn): 600 traces on
the coast line, 431 give another result under the old rule 1 than under the new one.

| Turn | Traces | Old and new differ | Stay published, old rule | New rule | New rule publishes a tick more |
|---|---|---|---|---|---|
| past the line's end | 217 | 186 | 21 traces, 20,400 s | 0 | 0 |
| last fast fix repeated | 197 | 154 | 5 traces, 3,000 s | 0 | 0 |
| at the exact end of a zone | 102 | 75 | 6 traces, 5,400 s | 0 | 0 |
| no tie at the first turn | 84 | 16 | 0 | 0 | 0 |

No trace publishes a second of the stay under the new rule, and in no trace does the new rule
publish a tick that the old one did not. Weakness of this run: only 124 of the 600 traces give a
ride under the new rule (112 with samples after the stay), so most draws could not have shown a
leak; the 32 leaks of the old rule show that the draws do reach the fault.

**Answer to question 1: no.** Neither change publishes a wrong station, a stay, an extension tick
beyond step 5, or a position off the path. The profile publishes more in one known case (the gap
window above), with extrapolated points only.

Not run for question 1: the old rule 1 against the 4,000 generated cases (the author found no tie
at a turn in 500 of them), a turn on a line other than the coast line, and a tie made by a bend
(every fix in the wedge outside a sharp vertex is placed at the vertex, a third way to get one P;
the rule covers it like the other two, but I built no trace).

## Left for S2

- Question 3: port the two changes from SPEC.md and the port list alone; my own port mistakes
  against the stored cases (whole seconds for `tau`, `tau` from the tick count, `fix_t_ms` for
  `t(F)`, D recomputed from v' in a fit, the latest fix on any tie, a stand at the station on a
  short run). The proof for mutant T03 I checked by hand and it holds: with b the farthest fix and
  L G's last, a fix of H that is not G's has an index above L, so when the step back applies both
  orders give b - 1, and when it does not both give max(b, L).
- Question 4: the 45 new stored cases against their names.
- The verdict.
