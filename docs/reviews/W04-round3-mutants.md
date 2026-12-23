# W04 third round review, part 2: consistency check and mutants

Reviewer: Fable 5.2, high effort. Continues `docs/reviews/W04-round3-review.md` (S1, privacy
attacks). Scope: `git diff 2d49a0d..1089d3f` without the generated fixtures. The code under
review was not changed. The honest-ride measurement is another reviewer's part and is not here.

Status: **M1 (spec against model against port lists against params) and M2 (mutants, with the
killing traces of M2b) done.** Findings are numbered M1 to M13. No blocker; M1, M2, M11, M12 and
M13 are should-fix. M10 was wrong as first written and is now a note. The list for the fix
round is at the end.

Scripts, all in `docs/reviews/W04-round3-tests/`, run from the repo root with the model's venv
python: `replay_fixtures.py` (all stored fixtures, judged as a platform port is judged),
`mutants.py` with `mutant_list.py` (the mutation run, in throwaway clones under `/tmp/r3b`),
`c7_crawl.py` (finding M1), `kill_traces.py` (M2b: the traces that kill the survivors, each
proven against its mutant in a throwaway clone).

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
lines feed P. No stored fixture pins the model's choice: mutant G10 (the other path on a tie) passes all
721 fixtures and every Python test, so two ports can differ here without anyone seeing it.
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
| station stop `> 180 s` | strict, ms | `e-f5-station_stop_180s-under` (R01 caught by it alone) | R01 |
| turn-off: more than 100 m from each line | strict | none, only 99.5 and 100.5 m | C02, C03 |
| turn-off: at most 50 m/s | inclusive | none, only 0.5 m each side | C04 |
| turn-off: side test, an end exactly at the junction never holds | sign 0 | none (C08 survives) | C08 |
| junction sign: dot product 0 is +1 | `>= 0` | `synthetic.1` (author's mutant) | - |
| rule 1 tie: earliest fix | `(P * dir, -k)` | yes (R10 caught by 3 or more) | R10 |
| rule 2 tie: earliest tick | `(|2t - (ta + tb)|, k)` | none (R05 survives; it changes only the F7 note in `legs`, trace `K-R05-airport-tie`) | R05 |

The turn-off limits have no exact case because the real distance formula is not exact off the
equator bundles; a port with `>=` for `>` there passes every fixture and differs only for a
position at exactly 100 m.

### M8. Note. F5 rule 1, "the tick before it"

Spec, model and port list agree (tick index minus 1, any tick). The legs do not depend on
where exactly the split falls between G's last fix and H's fix, as long as no on fix changes
side; only F7's chain could see a difference. Mutants R07, R08, R09. R09 (the on fix before H's
fix) leaves every on fix on its side and is equal in effect. R08 (G's last fix) is not: finding
M12.

### M9. Note. Same place: two clauses no fixture can test on this bundle

`hamifratz-central` and `hamifratz-central-emek` are stations 24 and 25 of the bundle, next to
each other and neither underground. So "its place in bundle order is that of the group's
earliest station" and "underground when a member is" cannot change a result today. No zones
of two different stations meet on one line after the merge. Mutants G08, G09, M01.

### M10. Note (was should-fix; the first reading was wrong). G03 changes no junction sign

As first written this finding said that mutant G03 (the vector runs from m to m + 50) flips the
sign of harishonim 2769 / rehovot 5201 and that no fixture sees it. Checked by computing all 23
signs under the mutant: **none changes.** The harishonim line ends at 2769.2 and the junction is
at 2769.0, so the vector is 0.2 m long and still points the right way. The Python test
`test_lines_meet_along_each_other` fails under G03 for another reason: at coast 120612 the line
ends at 120611.9, the vector is zero and the cosine it asks for is 0. G03 and G02 are equal in
effect on this bundle (trace `K-harishonim-sign`: the same ride under both).

What is left of it: the sign of that junction hangs on 0.2 m of line under a port that takes the
vector forward only, and whether a stored fixture pins the harishonim sign by itself is answered
in M2b ("The harishonim sign alone"). `K-harishonim-sign` is a ride over that junction the way
trains go, Kfar Chabad to Rishon HaRishonim.

### M11. Should-fix, fixtures. Nothing pins which fixes F5 rule 2 asks to be in the station

Mutant R04 leaves G's last and H's first fix out of the station test of rule 2. It passes all
721 fixtures and all 644 Python tests. This is the condition behind the blocker of part 1
(finding 1 there: a stay in a station zone has no time limit when one of those two fixes lies
outside the zone). So today a port that is wrong here is not seen, and the fix of that blocker
has no test to turn red first. R02 (the fixes may lie in several stations) survives too. The
fix round for part 1's finding 1 should add stored cases with G's last or H's first fix
outside the zone, and one with a stop over 180 s whose fixes lie in two stations. Traces:
`K-R04-last-fix-outside-zone` (the blocker's own trace: the model publishes Hof HaCarmel to
Netanya with 240 s on the Binyamina platform in it, R04 splits), `K-R04-airport-no-fix`,
`K-R02-two-stations` (no fix for 190 s from the Netanya zone to the Netanya Sapir zone: the
model keeps Binyamina to Herzliya whole, R02 splits it and loses the part between).

### M12. Should-fix, fixtures. A port that splits a reversal at G's last fix loses both Navon rides on a phone without speeds

M2a called R08 equal in effect. It is not. Trace `K-R08-navon-no-speed`: airport to Navon and
back, and on the way in the last fixes before the tunnel carry no speed (iOS gives -1). Those
fixes are on fixes after G's last moving fix. The model splits at the tick before H's fix, so
they belong to the way in, F7 runs from the last of them, and both rides are published (214 and
215 samples). R08 splits at G's last fix: the fixes fall into the way back, F7 fails at the
arrival (a usable fix follows F) and at the departure (they are minutes before H's fix), and
**no ride is left**. One of the three tick phases tried shows it (the first fix of the way back must lie
deeper than the last fix of the way in). All 721 fixtures pass under R08, because every stored
Navon case has speeds on all fixes. One stored case with fixes without speed before the tunnel
closes it.

### M13. Should-fix, fixtures. The orientation F7 takes its heading from is pinned by one case, and not against G's

M2a called E01 (heading from the orientation of G, the last moving fix, not of F) equal on this
bundle. It is not. A chain from G to F can cross a turn-off within F7's reach of the airport: the
lod line at km 0.98 and a1 at km 7.94 are 517 m apart in a straight line, both more than 100 m
from the other line, so a train over a curve there passes the turn-off rule in one 15 s step.
Trace `K-E01-turn-off-before-airport`: Ramla, Lod, the curve, then fixes without speed on a1 and
no fix after. The model publishes Ramla to the airport (109 samples); E01 heads away from the
airport, F7 fails and the ride ends at Kfar Chabad (74 samples). It needs a curve the bundle
lacks and fixes without speed, so it is rare, but the stored case that catches E03
(`e-junction-turnoff-modiin-a1-no-fix`) is the only one where the orientation matters to F7, and
it does not tell F from G.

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

56 mutants of my own (`mutant_list.py`), none copied from the author's 17 or 23. Kinds: `rule`
breaks a rule, `edge` moves a comparison by its equal case, `port` is a reading of the spec a
port author could take. Each ran in a throwaway clone under `/tmp/r3b` (deleted), against two
nets: the 721 stored fixtures by the platform rules, and the Python tests without
`test_fixtures.py`. The replay ends at the third failing fixture.

**Result: 31 caught by the fixtures (all of them by the Python tests too), 1 caught by the
Python tests only (G03, finding M10), 24 survive both.** (The first commit of this section said
32 and 23; the lists were right, the sums were not. Recounted from the 56 result files.) The deep net (`mutants.py run --deep`,
the generator with its grids) was not run on the survivors.

Caught by the fixtures, with how many catch it:
- by exactly one fixture: L01 (`e-f5-track_stop_gap_15s-at`), L04
  (`track_stop_other_direction-over`), L06 (`e-trackstop-netivot-beer-sheva-crawl-over-junction-splits`),
  L07a (`track_stop_off_fix-over`), L07b (`track_stop_band_fix-over`), L09 (`track_stop_40m-over`),
  L13 and L15 (`track_stop_zone_end-at`), L14 (`track_stop_zone_between_fixes-over`), R01
  (`station_stop_180s-under`), S03 and S04 (`track_stop_sum_starts_again_at_a_station-over`), S06
  (`track_stop_sum_starts_again_after_a_cut-over`), E03 (`e-junction-turnoff-modiin-a1-no-fix`);
- by two: L08, L10, S01, S02, G06;
- by three or more: L02, L16, L17, R03, R07, R10, C01, C05, C10, G04, G08, M01.
That is 14 + 5 + 12 = 31. Fourteen rules hang on one stored case each. That is enough for the ports, but each of those
files must not be dropped or regenerated away.

Survivors, 24 (verdicts as corrected by the traces of M2b, below):

| Mutant | What a port would do | Verdict |
|---|---|---|
| R04 | rule 2: G's last and H's first fix not in the station test | matters, finding M11; killed by `K-R04-*` |
| R02 | rule 2: fixes in several stations count as one stop | matters: splits an honest ride with no fix between two station zones (M11); killed by `K-R02-two-stations` |
| G10 | the other of two equal shortest paths | matters, finding M2; killed by `K-G10-path-tie` (one sample 0.00022 degrees off) |
| L11 | track stop: d to the F8a line, not the nearest track | matters: stricter beside a second line, the two ports could differ; no case has a track stop fix held by line memory (M4); killed by `K-L11-stop-beside-second-line` (the port loses Ofakim to Beer Sheva North) |
| S05 | sum starts again only when a or b is in a zone | matters a little: cuts an honest ride with a stop before and after a station when the fixes inside the zone are slow or carry no speed (M3); killed by `K-S05-slow-fix-in-zone` |
| S07 | a pair of train steps that meets the track stop conditions adds to the sum | matters: every fix without speed on open track eats into the 480 s (M3); killed by `K-S07-train-step-pair` (no ride left) |
| C06, C07 | turn-off on a step over three lines: none, or by the fixes' places | C06 differs and is killed by `K-C06-turn-off-over-three-lines` (a curve the bundle lacks and no fix over two junctions: rare; the port splits). C07 gave the model's signs on every step over three lines I scanned (more than 3,900: both ends every 150 m up to 3 km from the two junctions, middle line up to 12 km, at 25 m/s) and on the trace: no killing trace found (M5) |
| E01 | F7 heading from the orientation of G, not F | **not equal**: finding M13, killed by `K-E01-turn-off-before-airport` |
| C02, C03, C04, C08 | turn-off: equal cases of 100 m, 50 m/s and an end at the junction | C02, C03, C04: equal in effect except at the exact value (M7); no exact case built (it needs a new equator bundle with a junction). C08: equal in effect on this bundle, an end at the junction is at most 35.0 m from the other line (all 23 entries), so the 100 m test fails anyway |
| R05, R06 | where the split tick of rule 2 falls | differ, harmless: at an underground through station (the airport) the F7 note moves from one leg to the other in `legs`; rides and samples are the same, because rule 2 has both groups' end fixes inside the zone. Killed by `K-R05-airport-tie`, `K-R06-airport-late-fix` |
| R08 | rule 1: split at G's last fix | **not equal, matters**: finding M12, killed by `K-R08-navon-no-speed` |
| R09 | rule 1: split at the on fix before H's fix | equal in effect: no on fix changes side (same result on the 15 Navon traces tried and on `K-R08-navon-no-speed`) |
| G02, G07 | junction sign without kx and ky; distance scaled at the first point | equal in effect on this bundle (M6) |
| G09 | same place: underground from the first member only | equal in effect on this bundle (M9) |
| L05, S08, C09, E02 | group choice for a; order of start again and judge; first orientation -1; F8 along visits | equal in effect, as reasoned in M1 |

What the shared fixtures miss, in one list: the harishonim / rehovot sign (M10), which fixes
rule 2 tests and that they lie in one station (M11), the path tie (M2), the track stop distance
when F8a holds a line (L11), the start again at a slow fix in a zone (S05), the sum on a train
step pair (S07), the turn-off over three lines (C06, C07) and its equal cases.

## M2b. Killing traces

`docs/reviews/W04-round3-tests/kill_traces.py`, 13 recordings on the real phone bundle built
with the trace kit `rt.py`. `kill_traces.py prove` builds them, runs the unchanged model in a
throwaway clone (all 13 pass), applies each named mutant in that clone and compares as a port
is compared. Result of the last run: **15 kills and 19 "equal" checks, all as stated** (30 s).
`kill_traces.py build OUT.json` writes every recording with the model's result, for the fix
round to turn into fixtures.

| Trace | Kills | Model | Mutant port |
|---|---|---|---|
| `K-R02-two-stations` | R02 | Binyamina to Herzliya, 343 samples | two rides, Netanya to Netanya Sapir lost |
| `K-R04-last-fix-outside-zone` | R04 | Hof HaCarmel to Netanya with 240 s of platform in it (part 1's blocker) | two rides, the stay cut out |
| `K-R04-airport-no-fix` | R04 | two rides, F7 noted on both legs | same rides, no F7 note |
| `K-R05-airport-tie` | R05, R06 | two rides, F7 note at the arrival | same rides, F7 note at the departure |
| `K-R06-airport-late-fix` | R06 | as above | as above |
| `K-R08-navon-no-speed` | R08 | airport to Navon and Navon to airport | **no ride** |
| `K-S05-slow-fix-in-zone` | S05 | Hof HaCarmel to Caesarea, 326 samples | Hof HaCarmel to Atlit only |
| `K-S07-train-step-pair` | S07 | Hof HaCarmel to Caesarea, 334 samples | **no ride** |
| `K-L11-stop-beside-second-line` | L11 | Netivot to Beer Sheva North, 265 samples | Netivot to Ofakim only |
| `K-G10-path-tie` | G10 | 260 samples | one interpolated sample 0.00022 degrees off |
| `K-E01-turn-off-before-airport` | E01, E03 | Ramla to the airport, 109 samples | Ramla to Kfar Chabad, 74 samples |
| `K-C06-turn-off-over-three-lines` | C06 | Mazkeret Batya to Rishon HaRishonim, 154 samples | Mazkeret Batya to Ramla only |
| `K-harishonim-sign` | G04 | Kfar Chabad to Rishon HaRishonim, 139 samples | Kfar Chabad to Beer Yaakov only |

No surviving mutant publishes a sample the model does not: every one that differs cuts, drops
or moves. The one trace where the model itself publishes too much is `K-R04-last-fix-outside-zone`,
which is part 1's blocker, not a port error.

Equal on its trace, as stated in the script: R04, R05, R06 on each other's rule 2 traces; R09 and
R07 on the Navon trace; S04 and S08 on the S05 trace; C07 and C08 on the C06 trace; G03 and G02
on the harishonim ride.

Not killed, and why:
- **C07**: no step over three lines found on which the fixes' places give another sign than the
  model's (more than 3,900 steps scanned, see the survivors table).
- **G03**: changes no sign on this bundle (M10).
- **C02, C03, C04**: differ only at exactly 100 m or 50 m/s. An exact case needs a new equator
  bundle with a junction and two arms; not built, it is not cheap.
- **C08**: cannot differ while both points of a junction are within 100 m of the other line
  (largest: 35.0 m).
- **L05, S08, C09, E02, G02, G07, G09**: equal in effect as reasoned in M2a; not traced again,
  except S08 and G02 above.

### The harishonim sign alone

Since G03 does not flip it, I flipped the sign of harishonim 2769 / rehovot 5201 alone (the
unchanged model with `junction_sign` patched in memory, nothing written) and replayed all 721
stored fixtures under the shared lock: **one fails, the generated case `g0067`.** So the sign is
pinned today, but by one random trace that a new seed base would replace. `K-harishonim-sign`
makes it a named edge case (fix round item 8).

## For the fix round

Must do (before the ports, with the fix of part 1's blocker):
1. Rule 2, which fixes are tested (M11): store `K-R04-last-fix-outside-zone` with whatever
   result the blocker's fix gives it, and `K-R02-two-stations`.
2. Rule 1 with fixes without speed before an underground terminus (M12): store
   `K-R08-navon-no-speed`. A wrong port loses both rides.

Should do (each is one stored case from `kill_traces.py`):
3. Track stop sum: `K-S07-train-step-pair` and `K-S05-slow-fix-in-zone` (M3). Both readings are
   ones the spec text allows; say in SPEC.md what the port list says.
4. Track stop distance: `K-L11-stop-beside-second-line`, and the sentence of M4 in SPEC.md.
5. Path tie: the tie rule in SPEC.md and `K-G10-path-tie` (M2).
6. F7 heading: `K-E01-turn-off-before-airport` (M13).
7. Turn-off over three lines: `K-C06-turn-off-over-three-lines` and the wording of M5.
8. A ride over harishonim / rehovot the way trains go: `K-harishonim-sign` (M10).
9. `K-R05-airport-tie`, `K-R06-airport-late-fix`, `K-R04-airport-no-fix`: cheap, they pin the split
   tick of rule 2 through the F7 note. Only the summary screen sees the difference.
10. M1 (C7 against the filter) as written there.

Leave:
- Exact cases for the turn-off limits (C02, C03, C04) and C08: no effect off the exact value.
- G02, G07, G09, C09, E02, L05, S08, R09, C07, G03: equal in effect on this bundle. G09 and the
  bundle order clause of "same place" (M9) come back if a future geometry puts an underground
  station into a same place group.
