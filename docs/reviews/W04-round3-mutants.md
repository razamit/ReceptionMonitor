# W04 third round review, part 2: consistency check and mutants

Reviewer: Fable 5.2, high effort. Continues `docs/reviews/W04-round3-review.md` (S1, privacy
attacks). Scope: `git diff 2d49a0d..1089d3f` without the generated fixtures. The code under
review was not changed. The honest-ride measurement is another reviewer's part and is not here.

Status: **M1 (spec against model against port lists against params) done. M2 (mutants) is
running, see "M2" at the end.** Findings are numbered M1 to M9.

Scripts, all in `docs/reviews/W04-round3-tests/`, run from the repo root with the model's venv
python: `replay_fixtures.py` (all stored fixtures, judged as a platform port is judged),
`mutants.py` with `mutant_list.py` (the mutation run, in throwaway clones under `/tmp/r3b`),
`c7_crawl.py` (finding M1).

## What I ran

| Check | Command | Result |
|---|---|---|
| Fixtures against the model | in `tools/privacy_ref`: `flock /tmp/rm-heavy.lock .venv/bin/python -m gen.make_fixtures --check` | "fixtures match: 735 files", exit 0 |
| Unchanged tree in the mutation harness | `mutants.py run base` | fixtures 721 of 721 pass (74 s), Python tests without `test_fixtures.py` 644 passed (82 s) |
| Invariant 7 against the filter | `c7_crawl.py` | finding M1 |
| Bundle facts used below | read from `schema/geometry/2026-12-20.2/phone_bundle.json` with the model | junction table, path ties, zones |

"Fixtures" below always means the 721 stored cases replayed with the platform rules of
`schema/fixtures/privacy/README.md` ("Passing a case"): the debug fields `line` and `m` are not
compared. That is the only net the Kotlin and Swift ports have. "Python" means the model's own
tests (`tests/` without `test_fixtures.py`), which the ports do not have.

## Findings

### M1. Should-fix, consistency. A ride the filter keeps can fail the server's C7, so invariant 7 does not hold

SPEC.md section 5 says of C7: "An honest phone never sends one: the filter's own limit is
480 s". The two do not measure the same thing. The filter calls a fix slow by its **speed
field** (F4), and the 480 s sum counts only the time between two moving groups. C7 calls a step
slow by the **positions** of the samples. `c7_crawl.py`, Atlit to Binyamina, a crawl at
7.9 m/s by position between two fast parts:

| Speed field during the crawl | Crawl | Filter | Slow stretch as C7 measures it |
|---|---|---|---|
| 8.2 on every fix | 700 to 1,200 s | one ride, whole | 700 to 1,200 s, over the 600 s cap |
| 8.2, 8.2, 8.2, 7.9 repeating | 700 to 960 s | one ride, whole | 700 to 960 s |
| 7.9 on every fix (a plain track stop) | 600 s and more | cut, no ride | none |

The model's own `check_invariants` reports "slow stretch of 700 s outside the stations" on
these. In the second row the track stop rule passes 960 s of crawl, because each slow fix
adds only 10 s to the sum and the groups between add nothing: the 480 s is not a limit on the
slow time by position.

Why it matters: (1) both ports must hold invariant 7 as a property test, and a random trace
with a speed field a little above the position speed breaks it on a correct port; (2) the
server will refuse a ride the phone counted as sent. A speed field 4 % above the position
speed for 10 minutes is not usual, but a train held near 30 km/h over a works section sits
exactly on the 8 m/s line, and the chainage of a simplified centerline runs short of the real
track. It publishes nothing extra (the server refuses), so it is not a privacy blocker. Fix
idea, not done: the filter runs C7 on its own output and cuts or drops the ride, or the spec
limits the sentence and the invariant to traces where speed field and positions agree.

### M2. Should-fix, tie rule. Two shortest paths of equal length exist at two junctions of the real bundle, and the spec has no rule for them

SPEC.md, track graph: "Fixtures avoid ties between paths". On geometry 2026-12-20.2 they
cannot. Two pairs of lines are joined twice with an overlap: east 42398 / petah-tikva 0 and
east 42466 / petah-tikva 68; ayalon 54218 / negev-west 0 and ayalon 54222 / negev-west 4. A
step from east before 42398 to petah-tikva after 68 has two paths of exactly the same length,
in floating point too (2,000 of 2,000 random positions, the sums are the same numbers). Both
junction signs are +1, so P and the orientation do not depend on the choice. The interpolated
positions do: inside the overlap the two lines are up to 21.5 m apart (0.00023 degrees, the
tolerance is 0.00001), 4.9 m at ayalon / negev-west.

The model takes the path over the first junction on the way when going east to petah-tikva.
The other way round the choice hangs on whether `(m - 68) + 68` rounds below `m`. A port with
another Dijkstra order gives other sample positions for ticks without a fix in the overlap.
Older than this round, but the round rewrote the path code (`_visits`) and made the list of
lines feed P. Whether a stored fixture pins the model's choice: mutant G10, see M2 results.
The spec should state the rule (for example: of equal paths, the one that changes line at the
first junction met).

### M3. Note, spec text. What adds to the 480 s sum and when it starts again is fully stated only in the port list

Spec: "plus the same time of every earlier track stop of this leg since the leg's last on fix
placed in a station zone". Two readings the model does not take:
- A pair of moving fixes whose steps are all train steps and which also meets every track stop
  condition (a fix without a speed between two groups, on open track) is not a track stop in
  the model and adds nothing. A port that tests "track stop" first adds its time. Mutant S07.
- The sum starts again at an on fix in a zone also when that fix lies inside a moving group (a
  train passing a station without stopping). A port that only looks at pairs of two groups
  misses it. Mutant S04. Mutant S05: only a and b are looked at, not the fixes between.
The port list (third round, item 2) is right on both. The order "start again first, then
judge the pair" has no effect: a pair with a fix in a zone can never be a track stop (mutant
S08 checks this).

### M4. Note, spec text. Which distance the track stop compares

Spec: "an on fix placed on a's line, with F2 distance d". The model takes `d` to the nearest
track, also when F8a keeps the fix on a's line and another line is up to 15 m nearer. The port
list says so; the spec sentence alone can be read as the distance to a's line. Mutant L11.

### M5. Note, spec text. The turn-off on a step over three lines

The model tests each junction of the step by itself: `k0` is where the step enters line K
(the fix's place only on the first line), `l1` where it leaves line L, and the time is that of
the whole step. The spec's words allow this reading but "the two fixes" and "the two points"
suggest the fixes. The port list says "the positions on the lines, not the fixes", which is
about snapped against raw coordinates and does not settle the three line case. Mutants C05
(raw fixes), C06 (no exception on three lines), C07 (the fixes' places for every junction).

### M6. Note. Junction sign: details that have no effect on this bundle

- Spec: `kx`, `ky` at the latitude of "the point `a_m` on a" of the junction entry. The model
  takes the line the step comes from, which is b when the step runs from b to a. The sign is
  the same (smallest |cosine| 0.948). Mutant G02 drops `kx` and `ky` altogether.
- The 50 m window is a constant in `geo.py`, not in `params.json`; the author's report already
  says no fixture pins it.
- 21 of the 23 entries have a line end at the junction, so clamping decides the vector there.
  Mutants G03 and G04.

### M7. Note. Comparisons: which equal cases have a fixture

Model, spec and port list agree on every comparison of this round; all times are compared in
whole milliseconds except the turn-off speed (`50 * seconds` as a float).

| Comparison | Model | Exact fixture | Mutant |
|---|---|---|---|
| sum of track stops `<= 480 s` | inclusive, ms | `e-f5-track_stop_480s-at`, `track_stop_sum_480s-at` | S01 |
| step inside a track stop `<= 15 s` | inclusive, ms | `e-f5-track_stop_gap_15s-at` (L01 caught by it alone) | L01 |
| `d <= min(20 + acc, 40)` | inclusive | `track_stop_20m_plus_acc-at`, `track_stop_40m-at` | L08 |
| zone end touches the stretch | inclusive | `e-f5-track_stop_zone_end-at` | L13 |
| station stop `> 180 s` | strict, ms | to be confirmed by R01 | R01 |
| turn-off: more than 100 m from each line | strict | none, only 99.5 and 100.5 m | C02, C03 |
| turn-off: at most 50 m/s | inclusive | none, only 0.5 m each side | C04 |
| turn-off: side test, an end exactly at the junction never holds | sign 0 | to be confirmed by C08 | C08 |
| junction sign: dot product 0 is +1 | `>= 0` | `synthetic.1` (author's mutant) | - |
| rule 1 tie: earliest fix | `(P * dir, -k)` | to be confirmed by R10 | R10 |
| rule 2 tie: earliest tick | `(|2t - (ta + tb)|, k)` | to be confirmed by R05 | R05 |

The turn-off limits have no exact case because the real distance formula is not exact off the
equator bundles; a port with `>=` for `>` there passes every fixture and differs only for a
position at exactly 100 m.

### M8. Note. F5 rule 1, "the tick before it"

Spec, model and port list agree (tick index minus 1, any tick). The legs do not depend on
where exactly the split falls between G's last fix and H's fix, as long as no on fix changes
side; only F7's chain could see a difference. Mutants R07, R08, R09.

### M9. Note. Same place: two clauses no fixture can test on this bundle

`hamifratz-central` and `hamifratz-central-emek` are stations 24 and 25 of the bundle, next to
each other and neither underground. So "its place in bundle order is that of the group's
earliest station" and "underground when a member is" cannot change a result today. No zones
of two different stations meet on one line after the merge. Mutants G08, G09, M01.

## Checked and consistent (no finding)

- `schema/params.json` against SPEC.md brackets and the port list item 1: 480, 20, 40, 180,
  `f6_same_place`, `c7_max_slow_stretch_s` 600. `make_fixtures` keeps a margin on the three new
  track stop values.
- Track stop: time, direction, in sight, on the track (usable = F1 accepts; off or F2 "no fix"
  ends it; rejected fixes are skipped), no station (smallest to largest `m` of the on fixes
  from a to b, zones of a's line, ends included, carried zones too). The group "that ends at a"
  is unique whenever a and b share no group, so `max`/`min` in the model picks nothing (L05).
- F5 rule 2: strict 180 s, same station for every on fix from G's last to H's first, split tick
  among all ticks, earliest on a tie. Rule 1: earliest fix on a tie, minus one tick when the
  fix is H's alone.
- Progress P: P = 0 and o = +1 at the first fix; lines of 0 m counted; sign before the line is
  walked; same line steps never cross a junction. Turn-off: side test, both 100 m tests strict,
  50 m/s inclusive with the mean latitude.
- F7 heading `o(F) * direction`; F8 along the stretches. C7 reference `slow_stretch_s` against
  the spec text: strict `<` for slow, both samples outside every zone, `>` 600 fails.

## M2. Mutants

56 mutants of my own (`mutant_list.py`), none copied from the author's 17 or 23: 16 on the
track stop conditions, 8 on the sum and its reset, 10 on F5 rules 1 and 2, 10 on Progress P and
the turn-off, 8 in `geo.py`, 4 in `model.py` and `ends.py`. Kinds: `rule` breaks a rule, `edge`
moves a comparison by its equal case, `port` is a reading of the spec a port author could take.

**Not finished when this file was committed.** The run was started in seven locked batches
of eight; results land in `/tmp/r3b/results/<ID>.json` and `/tmp/r3b/run.log`. The replay ends
at the third failing fixture, so "1 fixture" below means exactly one of the 721 catches it.

First seven results:

| Mutant | What | Fixtures | Python tests |
|---|---|---|---|
| L01 | a step of exactly 15 s ends the track stop | caught, 1 fixture: `e-f5-track_stop_gap_15s-at` | caught |
| L02 | no limit on a step inside a track stop | caught, 3 or more (`e-trackwalk-*-dark-back-car*`) | caught |
| L04 | the two groups may differ in direction | caught, 1 fixture: `e-f5-track_stop_other_direction-over` | caught |
| L05 | direction of the first group holding a and the last holding b | **survives** | **survives** |
| L06 | a fix placed on another line does not end it | caught, 1 fixture: `e-trackstop-netivot-beer-sheva-crawl-over-junction-splits` | caught |
| L07a | an off fix does not end it | caught, 1 fixture: `e-f5-track_stop_off_fix-over` | caught |
| L07b | a usable fix that F2 classes no fix does not end it | caught, 1 fixture: `e-f5-track_stop_band_fix-over` | caught |

L05 is equal in effect: when a and b share no group, a is in one group only (see "Checked and
consistent"). The other 49 mutants, the survivors' meaning, and the list of mutants caught by
Python tests only are the next step.
