# W04: review of the F7 profile fix and the F5 rule 1 tie fix

Reviewer: fresh helper (Fable 5.2 High). Diff: `f9c498d..ea62b52`, read on branch
`review-w04-round3c` at 64dd834. Scripts: `docs/reviews/W04-f7-tie-tests/`. No product code, model,
SPEC.md or stored case was changed.

Status: **S2 reached, the review is complete.**

## Verdict: merge after fixes

The model and the rules are right and need no change. Neither change publishes anything that was
hidden (question 1), the profile is the right one (question 2), and a programmer can port both
changes from SPEC.md and the port list (question 3). One fix before the ports are judged by the
stored cases: finding 1, one stored case and one sentence.

## Findings

1. **Should-fix, tests and text. No stored case fails a port in which the latest fix wins every
   tie in F5 rule 1.** The likely way to get there: the loop of `LegSplitter.kt` and
   `LegBuilder.swift` has `>` (the earliest wins), and `>=` looks like the shortest way to "never
   before G's last fix". It is another function: a tied fix after G's last one (a fix of H, any
   on fix at the same P) then moves the split past G's last fix, and a moving fix of H lands in
   the way out. That wrong filter passes every stored case with two legs or more (290) and the 45 new ones,
   the eight `e-turntie-*` included, and all 600 random turns of `q1_tie.py`. On a trace I built
   (`q3_latest_tie.py`, the last one: out at 30 m/s past the line's end at Nahariya, home in Akko's zone for 1,800 s with
   no fix on the way there and back, two fast fixes past the end again, then south) the rule gives
   the legs (6, 140, too_short) and (679, 935, kept) and one ride; the port gives (6, 679, kept)
   and (680, 935, kept) and a second ride, Akko to Nahariya, 78 interpolated samples of the drive
   that had no fix. The stay itself is published in no trace I built (0 s). Fix: one stored
   case, and the sentence below. The simplest trace that tells the two apart is
   `e-turntie-nahariya` with two slow and then two fast fixes past the end before the way back:
   rule (6, 178), (181, 437), port (6, 181), (182, 437).
2. **Note, tests. `fix_t_ms` taken for the time of a fix in the F4 gap or in the chain of F7 step
   1 fails no stored case** (0 of 826 each). In F3 it fails one (`g0187`), in F5 step 3 one
   (`g0275`), in rule 2 the new pair, in F8 and in F7 step 6 dozens. The text (section 1, port
   item 10) is clear, so a note: a pair at exactly 15 s with the last fix 3 s old would close F4
   and the chain.
3. **Note, tests. No stored case and no test walks a profile over a junction.** On the real bundle
   no F7 path can cross one (Navon, Modiin Center and the airport are each reached along one line:
   from the Lod line the open length is 3,616 m, from the Ayalon line the path meets the HaHagana
   zone, from the Modiin line Navon is 29.5 km away). The model does it right on a bundle I built
   (`q2_model.py`, 12 runs, both ways along the first line, arriving and leaving, worst 0.005 m),
   but a port that places `s` on the first line only has nothing to fail on. One case on a
   synthetic bundle would close it. Low weight while the geometry has no such station.
4. **Note, text. One tick only in the stretch publishes no extrapolated sample**, and SPEC.md does
   not say so. After a gap in the ticks the one tick has `left = 0` and lies at the station, inside
   the zone, so F6 cuts it; the last tick before it is F, kilometres short, and the 300 m rule of
   F6 step 2 then ends the ride at the station before (`one_station` in `q2_model.py`). That is
   right by the rules, but the leg still reports `f7_end` with `fit`.
5. **Note, text. The upper clamp.** SPEC.md says "the only clamp needed is the 0". True in exact
   arithmetic. In doubles the cruise part stays below `dist` by `v^2 / (2a)`, which is 64 m or more
   with v from step 4, and with v' it can pass `dist` only when F lies within about 0.03 mm of the
   station's `m` (by reasoning, see question 2). The model's `along` returns the path's end for an
   `s` past it. A port whose path walk fails on `s > dist` is safe in practice.
6. **Note, tests. Seven of the 20 cases `g0300` to `g0319` have no long run in their output**
   (`g0300`, `g0303`, `g0304`, `g0309`, `g0312`, `g0313`, `g0316`: no ride, or F7 on a leg that is
   not kept). They pass under the old formula and under every F7 mistake I tried. The author's
   report says the same (13 of 20).

### Sentences for SPEC.md

For finding 1, F5 rule 1, at the end of its second paragraph (after "over a stay of any length in
a station zone."), and the same in port item 3:

> The tie is settled first, for the earliest fix, and only then is the split moved up to G's last
> fix. A tied fix after G's last one, a fix of H or any on fix at the same P, does not move the
> split: do not let the latest fix win a tie.

For finding 4, F7 step 6, at the end of the bullet "Stop pressed early":

> A stretch of one tick (a gap in the ticks, then Stop) gives one extension tick, at the station.
> F6 cuts it, so no extrapolated sample is published, and unless F lies at most 300 m from the
> zone the ride ends at the station before (F6 step 2). The leg still reports `f7_end`
> (departure: `f7_start`) with `fit`.

For finding 5, F7 step 6, at the end of the last bullet ("the only clamp needed is the 0 above."):

> An `s` past the end of the path is the station: in doubles `v * tau` can pass `dist` by
> rounding when F lies within a millimetre of the station's `m`.

## Question 3: can both changes be ported from the text, and do the stored cases catch a port's mistakes?

**The text.** Read as a programmer who has the two ports as they are (the old formula at
`UndergroundExtension.kt` line 173 and `UndergroundExtender.swift` line 100, the `>` loop of rule
1) and SPEC.md with port items 3, 10, 11 and 12. Step 6 gives the function as three lines of
code, says what `tau` and `t(F)` are, and names each case where a programmer could guess wrong:
the fit (v' in both parts, D = T), the departure (the same function of `tau`, s from F), the run
shorter than the braking distance (D stays, the 0 holds the train at F), Stop pressed early. I
checked the algebra of every sentence (the stand lasts `(a / 2v) * (v/a - sqrt(2 dist / a))^2`,
below `v / (2a)`; the fit never needs more than `dist`) and found no wrong or ambiguous one.
Rule 1 is one clause and port item 3 says "take the later of the two"; the order against the step
back from H does not matter (the author's T03, proof checked in S1). Missing: the sentence of
finding 1, and the two notes 4 and 5.

**The cases.** `q3_port_mistakes.py`: one wrong filter per mistake, the model with one piece of
source replaced, replayed over the stored cases by the platforms' pass rule. Every wrong filter runs the 45 new cases, and of the older ones those of its scope: `f7`, the
cases whose legs report F7 (132 with the 45), `legs2`, those with two legs or more (321 with the
45), or `all` 826. `base` fails none (826 of 826, 87 s).

| Mistake of the port | Stored cases that fail |
|---|---|
| tau in whole seconds (integer division); T too; tau rounded | 40, 41, 40 (generated cases only: the edge cases tick on whole seconds) |
| tau from the tick count times 5 s | 40 |
| tau = t - t(F), negative at a departure | 38 |
| t(F) from `fix_t_ms` in step 6; in T and step 6 | 40, 40 |
| a fit keeps the D of step 4 | 10 |
| a fit: v' in the cruise but the braking starts v / a before D; the other way round | 8, 10 |
| a fit: D computed again from v', not T | 0: the same but for rounding, see below |
| `left >= v / a`; cruise while `v * tau < dist - v^2 / (2a)` | 0, 0: the same function |
| short run: brakes at once and stands at the station; brakes harder from v; D shortened | 2, 3, 3 |
| rule 1: the latest fix wins every tie | **0 of 321, and not the same function: finding 1** |
| rule 1: only the fixes from G's last to H's last, the earliest on a tie | 0: the same function |
| the zone test with `m` clamped to the line (finding 7 of the re-check) | 1: `e-line-end-tick-before-the-junction` |
| no point for an `m` past the last vertex (the port fails) | 7 or more (stopped at 5 older ones), with `e-line-end-*` |
| the last segment extended past the vertex | 0 of 826: within the 0.00001 degrees, as the author says |
| `fix_t_ms` in rule 2; F3; F5 step 3; F8 | 1 (the new pair); 1; 1; 19 or more |
| `fix_t_ms` in the F4 gap; in the chain of F7 step 1 | **0 of 826 each: finding 2** |

A fit with D computed again: `dist / v' + v' / (2a)` is T but for the last bit, so the outermost
tick (tau = T) can fall out. It lies at the station and F6 cuts it, so nothing published changes;
on a stretch of one tick the leg would lose its `f7_end`. By reasoning, I did not count how often
the last bit falls that way. The text says "D = T", which is enough.

**Answer: yes for the text, with one sentence to add. The cases catch every mistake I tried in F7
step 6 and at a line's end; they miss the latest fix on a tie (finding 1) and `fix_t_ms` in two
gaps (finding 2).**

## Question 4: do the 45 new cases test their names?

The same script; every wrong filter replays the 45 first. A case tests its name when the wrong
filter of that name fails it.

| Cases | Wrong filter of the name | Fail |
|---|---|---|
| `e-f7run-navon-{arrive,leave}-{16,19,25,40}mps` (8) | the old formula (P02) | 8 of 8 |
| the four `leave` ones | s from the station (P08), tau from the stretch start (P09), signed tau | 4 of 4 each |
| `e-f7run-navon-arrive-stop-at-once`, `-leave-start-at-once` | a fit keeps v (P11), keeps D, v' in one part only | 2 of 2 each |
| `e-f7run-shorter-than-braking-{arrive,leave}` | no clamp at 0 (P10), and my three other short runs | 2 of 2 each; they pass under the old formula, which was the same there |
| `e-zone-end-herzliya-kiryat-arye-{28,33}mps` | `zone_m` in whole metres; geometry 2026-12-20.2 | 2 of 2 each |
| `e-turntie-*` with a tie (5) | rule 1 without the tie fix (T01); the earlier of the two (T04) | 5 of 5 each |
| `e-turntie-*-one-fix-past-the-end` (2), `-no-repeated-fix` | controls | fail under no tie mistake, as controls should; they pin the result without a tie |
| `e-line-end-tick-before-the-junction` | the zone test with `m` clamped; a port that fails there | 1 of 1 each |
| `e-f5-station_stay_180s_last_fix_3s_old-at`, `-over` | a split at exactly 180 s; `fix_t_ms` in rule 2 | `-at`; `-over` |
| `g0300` to `g0319` (20) | the old formula | 13 of 20, finding 6 |

**Answer: 35 of the 45 fail the mistake they are named for, 3 are controls, and 7 generated cases
carry no long run.** No case has a wrong name.

## What I checked and found right

- The profile, derived from the physics before reading the code: the formula, the fit, the short
  run, the departure, the clamps (question 2).
- That neither change publishes a wrong station, a stay, an extension tick beyond step 5 or a
  position off the path: by reasoning and on 1,298 seed cases with F7, 40 gap traces and 600
  random turns (question 1).
- The proof that mutant T03 is the same function, and that "the fixes from G's last fix on" is
  too.
- Every sentence of the new text of F7 step 5 and 6, F5 rule 1, section 1 and "Position to
  coordinates" against the model, and port items 3, 8, 10, 11 and 12 against SPEC.md.
- Invariant 8 as worded: a step of a profile is never faster than v, v is a mean of speeds of the
  recording, and v' is at most 50.

## What I did not check

- The author's own runs, by the brief: the 1,404 tests, `--check`, the 4,000 fresh cases, the 16
  mutants. I ran no Kotlin or Swift: the ports of this worktree are older than the third round.
- The old rule 1 against the 4,000 generated cases, a turn on a line other than the coast line,
  and a tie made by a bend (question 1, "Runs").
- Whether the port of finding 1 can publish a stay. In my traces it does not: F6 cuts at the
  first tick in the last station. I have no proof that it never does.
- `fix_t_ms` in the turn-off and in the track stop's time sum; `t_offset_s` of the output.
- `properties.py` (`f7_steps`, `f7_profile`) and the generator `gen/long_run.py` line by line; I
  read them for what they check, not for faults.
- The scopes `f7` and `legs2` are lower bounds: a wrong filter could also fail a case outside
  them. For a wrong filter that fails none I give the scope; only the tie ones matter there, and
  a tie mistake cannot change a recording with one leg.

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

Questions 1 and 2: all under `flock /tmp/rm-heavy.lock` but the two `q2` scripts (3 s and 2 s, one process).
Questions 3 and 4: one F7 batch with four processes under the lock, the rest as single processes, two at a time.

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
