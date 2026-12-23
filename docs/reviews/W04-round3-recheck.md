# W04 round 3 re-check: the review fix round and geometry 2026-12-20.3

Re-checker: a fresh reader (Fable 5.2, high effort). Diff: `97a1f78..f9c498d` on branch
`review-w04-round3c`. Scripts: `docs/reviews/W04-round3-recheck-tests/`.

**Status: done. All six questions are answered; the verdict is below.** Four runs (the
context guard stopped the first after R1, the second after question 4, the third after
question 6; the fourth did question 5 and the verdict). F7 step 6 is left out on the
conductor's word (fixed on `fix4-w04-f7-profile`).

## Verdict

**Merge after fixes.** No blocker in `97a1f78..f9c498d`.

- **The fixes are findings 1, 6 and 7**, three should-fix that should land before the ports
  are written. The conductor decided finding 1 (fix before the ports). All three are fixed on
  `fix4-w04-f7-profile` (7881c32); that diff gets its own fresh review and is not reviewed
  here. This verdict stands on that review passing.
- **The blocker of the review is closed** for a pair of one direction (question 1: 0 of 7,282
  pairs differ from a rule written from SPEC.md alone; 0 of 6,000 random traces publish more
  than 185 s of a stay in a zone, but for the one trace of finding 3). Rule A cuts no new kind
  of honest ride (question 2). Text, model and port list agree on what the diff changed, but
  for findings 6 and 7 (question 3). Geometry .3 holds its end rule on all 16 lines
  (question 4).
- **The new stored cases hold** (question 5): 56 of the 60 fail under the wrong filter of the
  mistake they name, and every one of the 19 named mistakes is failed by a stored case. Four
  station-stay cases pass with rule 2 taken out (finding 8, a note).
- **Notes, no change asked for this merge:** findings 2 (wording of the W04 report), 3, 4, 5
  and 8. Finding 4 stays a note (question 6); the `sign` rule is not adopted, by the
  conductor's decision, and ticket 0038 asks to look for phones that jump at every tick in
  real recordings. The price of `sign` is in "Question 6" for that ticket.

## Findings (R1)

### 1. Should-fix, privacy. A stay in a station zone is published without limit after a turn-around whose farthest point is shared by two of G's fast fixes; geometry 2026-12-20.3 opens this at Beit Shean

Rule 2 (rule A) is asked only for a pair G, H with one direction. For a pair with a turn,
rule 1 splits at the on fix with the largest `P * direction(G)`, and "the earliest wins a
tie". When G's last two fast fixes have the same P, the split falls on the earlier one, and
G's last fix becomes the first moving fix of the later split range. F5 step 3 then joins it
to H when every step between is a train step, and "standing at a station" has no time limit
of its own. The stay is published whole when G's last fix lies in another station than the
stay (F6 then starts the ride there). Read from the code and not run: the same when a
fix of another station lies between the turn and the stay.

Two fast fixes with one P happen (a) past the end of a line, where every fix is placed at
the line's end, and (b) when a phone delivers the same coordinates twice with a new time.
Also needed: no moving group between the turn and the stay (fixes without a speed, or no
fix), and a fast stretch in the new direction after the stay.

Traces (`q1_attacks.py`, rows `nahariya_turn`, `same_fix`, `beit_shean`; 5 s ticks):

| Trace | Result |
|---|---|
| A car north on the coast line at 14 m/s, two fixes 42 m and 95 m past the line's end at Nahariya, back south 8 km with fixes that carry no speed, 1,800 s at a home 60 m from the track in the Akko zone, on south at 20 m/s | one ride Nahariya to HaMifratz with **1,800 s of the stay as gps samples** |
| the same with 3,600 s | **3,600 s published** |
| the same, the way back without a fix | 1,800 s published |
| the same with one fast fix past the end (no tie), control | ride Akko to HaMifratz, 0 s |
| A car north into the Kiryat Motzkin zone at 15 m/s, its last fast fix delivered twice, 20 s without a fix, 1,800 s at a home in the Kiryat Haim zone, south to Haifa | one ride Kiryat Motzkin to Bat Galim with **1,800 s of the stay** |
| the same without the repeated fix, control | ride Kiryat Haim to Bat Galim, 0 s |
| A car east past the end of the Emek line at Beit Shean (two fast fixes past the end), back 23 km without a fix or without a speed, 1,800 s in the Afula zone, on to Migdal HaEmek | geometry .3: one ride Beit Shean to Migdal HaEmek with **1,800 s**. Geometry .2, same model: ride Afula to Migdal HaEmek, 0 s |

- **Older than the fix round.** The Nahariya rows give the same on an export of commit
  `97a1f78` with geometry .2 (`RC_REPO=/tmp/rc_base`, see the script's header). The fix
  round did not make it and its 35 mutants and 16 seed bases could not see it.
- **Geometry .3 widens it.** Up to .2 the end of the line at Beit Shean, Bet Shemesh, Rosh
  HaAyin North, Navon and Modiin Center lay 0.1 to 0.5 m outside the zone, so a fix placed
  at the line's end was in no station and the turn was cut. Now it is in the station.
  Measured at Beit Shean only. Navon and Modiin Center end in a tunnel (no on fix there).
  This is the one place where question 4's "now counts as inside" matters; it is for R2.
- **Why not a blocker.** I found no trace of a train rider that makes the tie: a train is
  slower than 8 m/s at a terminus, and at a junction at most one fix is held on the old
  line. It needs a road vehicle past a line's end, or a repeated fix. The planner may weigh
  that differently: by the brief's own test ("every stay longer than 180 s is cut") the
  answer is no.
- **Fix idea, tried outside the model** (`q1_fix_idea.py`, a copy of `split_legs` with one
  line: `best = max(best, g.fixes[-1])`, rule 1 never splits before G's last fix): all the
  rows above give 0 s. Not run against the stored cases or the model's tests. It changes
  SPEC.md F5 rule 1 (the tie sentence) and needs a stored case, so it should land before
  the ports. A second guard worth a thought: let rule 2 also look at a pair with a turn.

### 2. Note, honest rides. The price of rule A is wider than "20 rides with a stand of 240 s"

`q2_honest.py`: a train that stands at S, every station with a neighbour 6 km away on both
sides (35 stations, both directions, 2 tick phases, 3,220 traces), the model against F5
rule 2 of commit `97a1f78`.

| Row | Stand | Traces whose rides differ, of 140 |
|---|---|---|
| every fix with its speed; also a crawl at 6 m/s for the last or the first 250 m | 60 to 240 s | 0 in all 15 rows (2,100 traces) |
| the last 400 m before the platform without a speed | 90, 120 s | 0, 0 |
| the same | 150 s | **83** |
| the same | 240 s | 83 |
| the last 400 m with an accuracy of 60 m (F1 rejects) | 90, 120, 150 s | 0, 0, 1 |
| the same | 240 s | 73 |

So rule A cuts nothing new for a phone whose fixes carry a speed, at any station, and a
plain stand of up to 120 s is one ride under both rules in all 420 such traces. The rides that
differ are the family the review's H2 measured (no speed or no fix on the way in or out).
But the W04 report's sentence "20 rides differ, all with a stand of 240 s" is a property
of that grid: without a speed on the way in the difference starts at about 150 s (H2 said
130 s), and the ride is not split but loses the stretch before the station, or all of a
short ride (Ben Gurion Airport from HaHagana: no ride at all). The report should say so.
No change to the rule asked: the owner settled 180 s.

### 3. Note, privacy. A stand whose every fix carries a speed of 8 m/s or more lies inside one moving group, and nothing limits it

`q1_random.py`, seed 6840: 300 s at one place in the Kiryat Malakhi zone, every fix with a
speed field of 8 to 12 m/s: 295 s published. A P change of zero does not close a group
(F4), so the stand joins the arriving group and no pair G, H exists. One fix with a speed
below 8 m/s ends it (then rule A cuts, as in every other such trace). Older than the round,
not in the diff. I know no phone that does this.

### 4. Note, privacy, outside the diff. A stay on open track whose fixes jump 40 m or more at every tick is published without limit

Seed 3717: 900 s at a place 30 m outside the Mazkeret Batya zone, the fixes changing
between it and a place 370 m away at every tick: 895 s published. Every step "advances at
8 m/s", so it is a train step and the 480 s of the track stop is never asked. Rule A closes
the same thing inside a zone (rows of the round); outside a zone it stays. F5 step 3 is not
in this diff.

Question 6 measured it with GPS error as phones have it and it **stays a note**: a random
walk with a pull back publishes no second of such a stay at any sigma (0 of 5,100 traces, and
about 10^-35 by the step count at sigma 30 m), and two places that the phone changes between
publish the stay only when it changes at every single tick, 8 minutes long. See "Question 6".
The conductor decided not to adopt the closing rule `sign`; ticket 0038 on main asks to look
for such phones in real recordings.

### 5. Note, geometry. Four small places inside a zone are placed in no station

`q1_holes.py`: 116,146 points in the zones' corridors, 20 are placed (F8a) on another line
where no zone lies: beside HaHagana (ayalon m 6,210 to 6,240 placed on a1 m 478 to 503, and
a1 m 440 to 450 placed on ayalon m 6,263 to 6,278) and beside Tel Aviv University (4
points). All are 60 m or more to the side of the zone's own line. A stay there counts as open track
(480 s). No place is in two stations. 3,093 points have their nearest line inside a tunnel
(Navon, Modiin Center, Raanana South): no on fix, so rule A never sees a stay there, and
only what the tunnel hides is published (120 s above Raanana South: 0 gps samples, 600 s:
no ride).

## Findings (R2)

### 6. Should-fix, ports, text. SPEC.md never says which time a fix has, and a port that takes the fix time in F5 rule 2 passes every stored case

A tick has `t_ms` and its fix has `fix_t_ms`, up to 5 s older (F1). F3 says "`t_ms`
difference". F4 ("the time between them"), F5 rule 2 (`t(s2) - t(s1)`), F5 step 3 ("the
seconds between the two fixes", `t(b) - t(a)`), the turn-off rule and F8 do not say. The model
uses the tick's `t_ms` everywhere (`TickInfo.t_ms`); `fix_t_ms` is read by F1 only.

`q3_port_readings.py`, the model patched in the process and replayed over the stored cases by
the platforms' pass rule:

| Reading | Cases replayed | A port would fail |
|---|---|---|
| the model as it is | 781 | 0 |
| every time between fixes from `fix_t_ms` | the first 8 of 310 with an aged fix | 3 (`g0000`, `g0003`, `g0007`), so it is caught |
| only F5 rule 2 takes `t(s1)`, `t(s2)` from `fix_t_ms` | all 310 with an aged fix | **0** |

The other 471 cases have no fix with `fix_t_ms` different from `t_ms`, so they cannot tell.
Weight: a stay of up to 185 s where the model allows 180 s, and a split where the model has
none; the port and the model then differ on real recordings and no test says so. Fix: one
sentence in SPEC.md section 1 ("the time of a fix, in every rule but F1, is the `t_ms` of its
tick") and one stored pair, a station stay of exactly 180 s and of 180 s and 1 ms by `t_ms`
whose last fix is 3 s old.

### 7. Should-fix, ports, text, and a change of geometry 2026-12-20.3. A tick can be placed past a line's end; no rule covers it, and since .3 it is in no station

Four junction ends of the bundle lie past their line's end, because `junctions.json` rounds to
whole metres: coast 120612.0 (line 120611.9), ayalon 54222.0 (54221.9), lod 9443.0 (9442.8),
rehovot 20312.0 (20311.6). A step over such a junction walks the line up to the junction's m
(the junction is a node 0.1 to 0.4 m past the line's end node). An on fix is never there (it
is clamped to the line), but a tick that F8 places along the step, or an F7 tick, can be.

- **SPEC.md has no rule for it.** "Position to coordinates" asks for the segment with
  `m_k <= m <= m_(k+1)`; none exists. The model clamps (`Line.point_at`). `no_clamp` (a port
  that fails there, so F11 and the recording is lost) and `junction_clamp` (a port that moves
  the junction end to the line's end at load) both pass every one of the 65 stored cases with
  a fix within 2 km of such an end. So no stored case places a tick there.
- **Geometry .3 changed its station.** Up to .2 the zones of Tel Aviv University (coast),
  Ashkelon (ayalon) and Lod (lod) ended at the junction's whole metre and held the position.
  In .3 they end at the line's length, the carried zone starts beyond the junction, and the
  0.1 to 0.2 m between is in no station (`q4_line_ends.py` prints `station None` for these
  three junction ends).
- **Trace** (`q4_gap.py`): a train south on the coast line through Tel Aviv University, a fix
  in the zone, one tick without a fix, then 35 s without a tick and a fix at ayalon 700.

| Geometry | The tick without a fix is placed at | Ride | Samples |
|---|---|---|---|
| .2, and .3 with the tick 3 m before the line's end | coast 120611.95 / 120609.28, in Tel Aviv University | Savidor to Bat Yam Yoseftal | 73 |
| .3 | coast 120611.95, **no station** | **Tel Aviv University** to Bat Yam Yoseftal | **90** |

  On .3 the tick is the last one near the station, F6 keeps it (0.05 m past the zone) and the
  300 m rule no longer moves the start to Savidor. Its published point is the end of the coast
  line, 104 m from the platform.
- **Weight.** No privacy harm that I can build: only a tick without a fix can lie there, the
  samples it adds are the train's own, and on fixes, rule A and the track stop never see such
  a position. It needs a step of more than 300 m in one tick right after it to change a ride,
  so it is rare. The server takes the ride (the point is at a zone end, not more than 10 m
  inside). But Android and iOS are written from SPEC.md, and here three careful ports give
  three results (the model's ride, another start station, or `error`).
- **Smallest fix:** two sentences in SPEC.md ("a junction's m can lie up to 0.4 m past the
  line's end; the stretch is walked to that m; such a position is in a zone only when
  `zone_m` holds it, and its point is the line's end") and the two rows of `q4_gap.py` as a
  stored case. Cleaner, with the next geometry version: write junction chainage with the same
  end rule as the zones (W02 lists it as "left alone"), then no position lies past a line.

### 8. Note, tests. Four of the 36 `e-stationstay-*` cases pass with rule 2 taken out

`jump-out-past-the-zone-every-30s`, `two-groups-900s-rejected-between`,
`walk-out-20m-before-wait-120s` and `walk-out-20m-past-wait-120s`. Each stay has a slow step
outside a station (30 s at a place 30 m past the zone; a walk at 1.4 m/s to 20 m outside it
and 120 s there) or a hole of 890 s without an on fix, where 15 s is the most. F5 step 3 cuts
such a pair by itself, at the same two fixes where rule 2 ends the legs, so the expected
result does not need rule 2.

- **The mistake they let through:** a filter with no rule 2 at all, and the rule before the
  review (the review's blocker). Neither fails any of the four; nor does any other of the 21
  single wrong filters of question 5. They fail only under two mistakes at once (no rule 2,
  and a step 3 that never cuts).
- **Weight:** none for the ports. 40 of the 60 cases fail without rule 2 and 36 under the old
  rule. Only the count is smaller than it reads: 32 of the 36 guard rule 2. The generator
  knows it (`row`: "one that failed before this round where there is one").
- **Smallest change:** no change to the trace makes one of them a test of rule 2 and keeps
  its name. With a block of 5 s the first is the stored `jump-out-past-the-zone`; a hole of
  fixes and a walk outside the zone are cut by step 3 whatever rule 2 does. So either
  `store=None` for the four rows, as their sister rows have (`two-groups-300s`, the other six
  `walk-out-*`; the model's tests still run them in five tick phases), or keep them and say
  in port item 8 that four of the 36 hold a result that step 3 gives alone. Not changed by
  me: stored cases are out of my scope.

Smaller, text: the W04 report says "46 new (37 `e-stationstay-*`, 9 `e-f5-station_stay_*`)";
the manifest has 36 and 10. The sum is right.

## Question 5: do the 60 new stored cases test what their names say?

**Answer: 56 of 60 do: 14 of 14 `e-mutant-*`, 10 of 10 `e-f5-station_stay_*`, 32 of 36
`e-stationstay-*`. The other four are finding 8.**

**Method** (`q5_cases.py`). A wrong filter is the model with one piece of source text replaced
in the process: one per named mistake, 19 at first (the docstrings of `gen/edge_mutants.py`, the
rule before the review, the threshold), then four more and two with two mistakes at once, for
the cases that none of the 19 failed. The 60 cases are replayed by the platforms' pass rule
(`port_equal`: status, legs, rides, samples). A case tests its name when the wrong filter of the
mistake it names fails it. The model itself fails 0 of 60. The replacements took hold: the
script asserts that a replaced text occurs once, and 22 of the 23 single wrong filters fail a
case.

| Wrong filter | Fails, of 60 | Which |
|---|---|---|
| `old_rule`: rule 2 only when G's last and H's first fix lie in the station | 36 | 28 `e-stationstay-*`, `e-mutant-stay-240s-last-fix-outside-zone`, `e-mutant-two-long-stays-split-in-the-first`, 6 `e-f5-*-over` |
| `no_rule_2`: rule 2 never splits | 40 | the 36, `e-stationstay-break-900s-clean`, the three `e-mutant-airport-*` |
| `limit_ge`: `>=` 180 s | 3 | the three `e-f5-*_180s_*-at` |
| `limit_plus_1ms`: more than 180 s and 1 ms | 3 | the three `e-f5-*_180s_*-over` |
| `limit_100s` | 7 | `break-120s-no-speed-leaving`, `zones-165s-and-900s`, the two `residual-*`, the three `-at` |
| `limit_240s` | 9 | `break-170s-no-speed-both`, `airport-200s-no-fix`, `airport-stop-split-tick-tie`, `two-long-stays-*`, the three `_180s_*-over`, `only_the_second_station-over`, `two_stations_200s_each-over` |
| `two_stations_one_stop`: fixes in two stations count as one stop | 3 | `e-mutant-no-fix-between-two-stations`, `two-long-stays-*`, `two_stations_100s_each-under` |
| `first_station_only`: only the station met first is looked at | 1 | `only_the_second_station-over` |
| `station_met_last`; `longest_stay` | 1; 1 | `two-long-stays-split-in-the-first`, alone |
| `runs_only`: a fix placed elsewhere starts the span again | 5 | `fixes_jump_out_of_the_zone-over`, four `e-stationstay-jump-*` |
| `ends_left_out`: G's last and H's first fix are left out | 5 | the three `e-mutant-airport-*`, `_180s_no_speed_arrive-over`, `_leave-over` |
| `tie_later_tick` | 1 | `airport-stop-split-tick-tie` |
| `split_on_a_fix`: the split tick among ticks with a fix | 2 | `airport-stop-split-tick-tie`, `airport-stop-late-fix` |
| `turn_at_g_last` (rule 1) | 1 | `navon-and-back-no-speed-before-the-tunnel` |
| `sum_reset_at_moving_fix` (step 3) | 1 | `stops-before-and-after-a-station-without-speed` |
| `train_pair_adds` (step 3) | 1 | `fix-without-speed-before-a-long-stop` |
| `d_to_own_line` (track stop) | 1 | `stop-beside-a-second-line` |
| `path_tie_other` (graph) | 1 | `two-paths-of-equal-length` |
| `junction_sign_plus` | 1 | `junction-harishonim-rehovot` |
| `f7_heading_of_g` (F7) | 1 | `turn-off-before-the-airport` |
| `no_turn_off_over_3_lines` | 1 | `turn-off-over-three-lines` |
| `stand_step_anywhere` (step 3): a slow step of up to 15 s is a train step anywhere | 0 | none of the 60; see below |
| two at once: `old_rule` and a step 3 that never cuts | 40 | the 36 and the four of finding 8 |
| two at once: `no_rule_2` and a step 3 that never cuts | 44 | the 40 and the four of finding 8 |

- **`e-mutant-*`, 14 of 14.** Each fails under the wrong filter of its docstring, the two
  that name two mistakes under both. Ten of the 14 are the only case of the 60 that their
  mistake fails.
- **`e-f5-station_stay_*`, 10 of 10.** The `-at` and `-over` pairs sit on the threshold to
  the millisecond: `>=` fails the three `-at`, 180 s and 1 ms fails the three `-over`.
  `two_stations_200s_each-over` tells nothing that `only_the_second_station-over` and the
  `_180s_*-over` cases do not (it fails under the old rule, no rule 2 and 240 s only; "the
  station met last wins" passes it, because the legs end at the same fixes wherever the
  split tick lies). It does test its name, a split.
- **`e-stationstay-*`, 32 of 36.** The 27 rows that allow 0 s and `zones-165s-and-900s` fail
  under the old rule; the four rows that allow a stay (`break-120s`, `zones-165s-and-900s`,
  the two `residual-*`) fail under a limit of 100 s, so they do hold "a stand the train
  could make stays whole"; `break-900s-clean`, the plain case that the old rule had right,
  fails without rule 2. The other four: finding 8.
- **The W04 report's mutation table** names the same cases for the same mistakes: a stay of
  exactly 180 s splits (R01, here `limit_ge`), R05 and R06 (the two airport cases, here
  `tie_later_tick` and `split_on_a_fix`), the station met last and the longer stay (A03,
  A04) and only the first station (A05), the last three by one case alone.
- **`stand_step_anywhere` fails none of the 60.** It is a mistake of step 3, which this diff
  did not change, and the 60 are about rule 2. The older cases have it: of the 120 stored
  cases `e-trackstop-*`, `e-recheck-*`, `e-f5-*` and `e-real-*` it fails 16 (14 `e-f5-*`,
  two `e-trackstop-*`).

**Answer: not reachable with the error model of the brief. It is all or nothing, and the
"all" needs fixes that change place by 40 m or more along the track at every tick of the
stay.** Finding 4 stays a note. Scripts: `q6_kit.py`, `q6_noise.py`, `q6_rule.py`.

**The mechanism, read from `train_stretches` and `_train_step`.** The stay lies between G's
last moving fix and H's first. It stays in the ride in two ways only: every step between
consecutive on fixes is a train step (`abs(P(y) - P(x)) / seconds >= 8`, so 40 m per 5 s
tick, either way along the track), with no time limit; or the pair is a track stop, at most
480 s in sum. One step under 40 m sends the whole pair to the track stop. So no error makes
a part of a long stay come out, and the error of the positions cannot make a stay count as
shorter: the 480 s are counted on tick times from G's last moving fix to H's first.

**What I ran.** A vehicle runs along the track at 15 to 30 m/s, stops at a home 30 to 90 m
from open track (either side, 12 sites on the coast, south and Negev west lines, 1.2 km or
more from the next zone, both directions), stands 485, 600, 900 or 1,800 s and runs on in
the same direction; both halves hold two stations, so a part of the stay that came out with
either half would be seen. 5 s ticks. The error of a fix is drawn along and across the track.
Reported accuracy: sigma times a log-normal factor (sd 0.2), so F1 rejects what claims more
than 50 m. Speed field at rest: 0 to 1 m/s. The way in and out is either a vehicle that
brakes at 2.5 m/s2 and pulls away at 2 m/s2 ("real") or the built best case for a leak
("best": the last fast fix 60 m before the home, the first one 60 m after).

1. **The error alone, no model** (`q6_noise.py steps`, 2,000,000 steps per row). A random
   walk with a pull back to the true place, `x' = r x + sqrt(1 - r^2) sigma e`,
   `r = exp(-5 s / tau)`; tau 0 is white noise, the best case for a leak.

| sigma | tau | steps of 40 m or more | after such a step | longest chain seen | a stay of 485 s (96 steps in a row) |
|---|---|---|---|---|---|
| 5 m | 0, 20, 120 s | 0 | | 0 | |
| 10 m | 0 | 0.47 % | 7 % | 4 | 10^-110 |
| 20 m | 0 | 15.7 % | 30 % | 11 | 10^-51 |
| 20 m | 20 s | 0.27 % | 0.4 % | 2 | |
| 30 m | 0 | 34.6 % | 44 % | 15 (75 s) | 3 x 10^-35 |
| 30 m | 20 s | 4.5 % | 5 % | 4 | 10^-125 |
| 30 m | 120 s | 0.0003 % | | 1 | |
| 45 m, past the brief | 0 | 53 % | 58 % | 29 | 10^-23 |
| 60 m, past the brief | 0 | 64 % | 66 % | 37 (185 s) | 10^-17 |

   The last column is `p1 * p2^95` from the two columns before it. A sigma that would give
   1 % (480 m of white noise) is outside the 100 m corridor and outside F1.

2. **Through the model** (`q6_noise.py ou_real ou_best other`, 150 traces per row). Sigma 5,
   10, 20, 30 m with tau 0, 20, 120 s, real way in (1,800 traces) and best way in (1,800);
   one fix in ten with a further error of 3 sigma (450); sigma 45 and 60 m white (300); the
   speed field taken from the change of position, which makes moving fixes inside the stay
   (600), or missing (150). **5,100 traces: no tick of a stay in any ride.** In every row
   of all three parts each trace has an F5 cut or its run ends at the home (two fixes in a
   row off the corridor).

3. **Two places, as finding 4** (`q6_noise.py mp1 mp2`, best way in, stays of 600 and 900 s,
   100 traces per row). The phone is at the home or `far` metres along the track and changes
   place with probability q at every tick, with a small random walk on top.

| q | far 45 m | 60 m | 80 m | 150 m | 370 m |
|---|---|---|---|---|---|
| 1 (every tick), sigma 3 m on top | 47 | 100 | 99 | 100 | 100 |
| 1, sigma 10 m on top | 0 | 53 | 72 | 72 | 72 |
| 0.98, sigma 3 m | 3 | 9 | 5 | 6 | 8 |
| 0.98, sigma 10 m | 0 | 3 | 4 | 5 | 5 |
| 0.9, either sigma | 0 | 0 | 0 | 0 | 0 |
| 0.5, either sigma | 0 | 0 | 0 | 0 | 0 |

   Stays published whole, of 100. This is `q^(n - 1)` for n fixes: 0.98^119 is 9 % for 600 s
   and 0.98^179 is 2.7 % for 900 s; 0.9^119 is 4 in a million. In every row a stay came out whole
   or not at all; in two traces 20 and 30 s of it were not gps samples (fixes in the band
   past 100 m) but ticks placed between its fixes.

4. **The same with a vehicle that brakes and pulls away** (`q6_noise.py mp_real`, q 1,
   sigma 3 m on top, two places 80, 150 and 370 m apart, 150 traces per row). Stays of 600,
   605, 900 and 905 s, so half end at the home and half at the far place: 43, 44 and 50 of
   150 published whole (30 %), and 54, 56 and 51 when the speed field is taken from the
   positions. A first run with 600 and 900 s only, where every stay ends at the home: 0 of
   450, because the first fix of the vehicle pulling away is less than 40 m from the home
   (27, 22 and 24 of 150 with the speed field from the positions). So a real way in and out
   takes away about two thirds, not the leak.

5. **Is a stay counted as shorter than it was** (`q6_noise.py limit`, 150 traces per row). A
   home 30 to 34 m from the track with a true error of 4 m and a reported accuracy near
   20 m, which the track stop accepts: stays of 300, 450, 470 and 475 s come out in 48, 29,
   23 and 29 of 150, whole, and stays of 480, 485, 500 and 520 s in **0 of 600** (the best
   way in adds 5 s, so 475 s is a pair of exactly 480 s). The limit is sharp. With the speed
   field taken from the positions (sigma 30 m, white), where groups form inside the stay and
   the time inside a group is not counted: 0 of 750 for 470 to 520 s. With a reported
   accuracy near the true error and homes 30 to 90 m away, stays of 300 and 450 s: 0 of
   1,200, so the track stop is stricter in practice than decision 30's "24 to 40 m".

**How the answer depends on the error model.**

- Any error that is drawn afresh or drifts (white, random walk, heavy tail, any sigma that
  passes F1 and F2): no. The number is the step count of the table, not the 0 of 5,100.
- An error that changes between two fixed places: only when it changes at every tick. At 98
  ticks of 100 it is 3 to 9 %, at 9 of 10 it is nothing. I know of no phone that does this
  for 8 minutes; a fused provider that gives a satellite fix and a Wi-Fi fix in turn at every
  5 s tick would be one, and I could not rule it out without real recordings.
- The two places must lie 40 m apart along the track plus about three times the error on
  top. The way in and out must fit too: a real vehicle passes only when the stay ends at the
  far place.
- With such an error the model has no limit at all, and the track stop's "24 to 40 m from
  the track" does not hold either: stays of 300 and 450 s at homes 30 to 90 m away come out
  whole (`q6_rule.py attack`, 25 of 25 in each of six rows). Decision 30's sentence on what
  can leak does not cover this case; that is all the weight of the note.

**A closing rule, tried in a copy** (`q6_rule.py`, not needed for the verdict). `sign`: a
step advances only in the direction of the group before it, so a step back at 8 m/s is not
a train step (the stand at a station stays). One word in SPEC.md F5 step 3 and one factor
in `_train_step`. **Not adopted, by the conductor's decision;** ticket 0038 asks to look for
phones that jump at every tick in real recordings. Its price, for that ticket: 1 honest ride
of 1,800 built ones, and 10 of the 781 stored cases, one of them an honest ride that an
earlier round decided to keep. As written the rule cannot be adopted without a rule for a
step over a junction. The points below have the numbers; `q6_sign_why.py` prints why each
trace changes.

- Against the leak (`attack`, two places 60, 150, 370 m apart, every tick, best way in,
  25 traces per row): the model publishes 300, 450, 600 and 900 s whole in 25 of 25; `sign`
  publishes 0 s in all 300 traces. A second variant, `budget` (a pair with a step back is
  not cut, its time is taken from the 480 s), publishes up to 450 s and nothing longer.
- Honest rides (`honest`, 900 trains at 20 to 40 m/s past four or more stations, error on
  every fix with sigma 5, 15, 30 m and tau 0, 20, 120 s; no event, a stop at a signal of 30
  to 400 s, or a slow stretch at 3 to 12 m/s for 120 to 300 s; fixes with a speed, 20 %
  without a speed, 10 % lost): 835 traces give a ride, 195,176 samples. **0 traces differ
  from the model under `sign`**, 0 under `budget`. A pair with a step back came up in 14
  traces, all at sigma 30 m white, and the rides did not change.
- A second honest run with other seeds (`honest 4 50 50000`, 835 traces with a ride):
  **1 of 900 differs under `sign`**, 0 under `budget`; a pair with a step back in 14. So
  `sign` changed 1 honest ride of 1,800 built ones.
- **Why that ride changes** (seed 8650016: sigma 30 m white, 20 % of the fixes without a
  speed). A train at 25 m/s, 4.6 km after its start at Kiryat Malakhi. The error along the track is
  +72 m at one fix and -132 m at the next, 4.8 standard deviations of the difference, so
  that fix lies 77 m behind the one before it, and it is 54 m from the track. The model
  takes the pair: every step is 8 m/s or more one way or the other. Under `sign` the step
  back is no train step, the pair goes to the track stop, the track stop refuses it (a fix
  more than 40 m from the track), and the leg is cut on open track. Each half then holds one
  station, so the whole ride Kiryat Malakhi to Kiryat Gat is lost, 127 samples. The second
  ride of the trace is the same. So the price on built rides is one fix thrown back past the
  one before it, at the far end of the brief's error model, and it costs the whole ride and
  not a part.
- **The stored cases replayed with `sign`** (`stored sign k 3 4` for k 0, 1, 2): 781 cases,
  23 have a pair with a step back, **10 would get another expected result.**
  - Nine generated ones (`g0030`, `g0037`, `g0051`, `g0055`, `g0094`, `g0112`, `g0176`,
    `g0199`, `g0229`): no ride before and none after. Each has a fix that lies 0.4 to 2.3 km
    back along the track from the fix before it, one step of 5 to 25 s (a jump in the
    generated trace). The model keeps such a pair in one leg, `sign` cuts there, so the leg
    list has one or two legs more (`one_station`, `no_progress`, `no_peak`). Only the `legs`
    of the expected result change.
  - One edge case, `e-f5-line_sign_after_fix_past_junction-over` (W04 re-check 2, N4): a
    train A to T over the junction at km 20 of line s, the last fix on s snapped 300 m past
    the junction, so the next step goes back on s and then 150 m onto t. Its P change is
    -150 m in 5 s. The model keeps the ride (221 samples). Under `sign` this is a step back,
    the track stop refuses a pair on two lines, the leg is cut at the junction and **no ride
    is left**. This is the honest ride that the earlier round stored the case for.
- By the way, the traces of finding 1 with `sign` in place (`finding1`): all eight rows
  publish 0 s of the stay, the Nahariya, repeated fix and Beit Shean rows included. The step
  back from the turn is no train step under `sign`. Not a review of the fix of finding 1.

## Question 3: do SPEC.md, the model and the port list say the same thing?

For what this diff changed, yes, but for findings 6 and 7. Checked sentence by sentence:

- **F5 rule 2 and port item 4 against `_station_stop`.** One direction only (a moving group
  never has direction 0: it needs 60 m of P). On fixes of the run from G's last to H's first,
  both included, placed by F8a in the merged station list. First and last per station, the
  comparison `>` in whole ms, the station with the earliest `s1` (the model walks a dict in
  the order of first sight, the same thing). Split tick among all ticks from `s1` to `s2`,
  `|2 t - (t1 + t2)|`, earliest on a tie. `s1` and `s2` always tie with each other, so `s2`
  (H's first fix when it is the last in the station) is never the split tick and H stays whole
  in the later range. Port item 4's sentence "the tick only bounds F7's outward chain; the legs
  end at G's last and start at H's first" is true of the code. R1 ran an own rule written from
  this text against the model: 0 of 7,282 pairs differ.
- **Two paths of equal length.** `q3_path_tie.py` and `q3_path_tie_binade.py`: 72,000 random
  steps over both double joins, both ways, whole and fractional m, also with the sum just
  below a power of two: the model takes the path the text names in all. The sentence "gives
  both paths the same double" holds because every term at Ashkelon is a multiple of 2^-37 m;
  it would stop holding for one step of more than 32 km.
- **Track stop sum (M3), `d` (M4), three lines (M5), invariant 7.** Text, port items 2, 5, 7
  and the code agree: `<=` 480,000 ms; the sum is set to 0 before the pair is judged, which
  cannot matter because a pair with a fix in a zone is never a track stop; `info.d` is the
  nearest track's; `k0` and `l1` are the visit's ends; `slow_stretch_s` ends a stretch at a
  `gps` sample of 8 m/s or more after counting the step into it.
- **Zones at a line end.** "Compare with `zone_m` as given, ends included" is `station_at`.
  It rests on a fix past the end getting exactly the last vertex's m (R1: true at all ten
  ends with the formula as written).
- Port item 8: 14 `e-mutant-*` cases, 36 `e-stationstay-*`, 10 `e-f5-station_stay_*`: the
  manifest has these 60 new ids and no other.

Smaller, no change asked: `t(x)` is used in F5 without being defined (part of finding 6).
`2 * t_ms` needs 64 bits: a monotonic clock in ms passes 2^31 after 24.8 days of uptime
(not tested; a Kotlin port that holds `t_ms` in a Long is safe).

## Question 4: geometry 2026-12-20.3

- **The zone end rule on every line** (`q4_line_ends.py`, both ends of all 16 lines). 11 zones
  reach a line's end and each ends at exactly the last vertex's m, which equals `length_m` on
  all lines; 8 zones start at a line's start, at 0.0. 21 fixes 1 to 150 m past each end,
  straight on and 30 m to each side: at Nahariya, Beer Sheva Center, Bet Shemesh,
  HaRishonim, Beit Shean and Karmiel every on fix is placed at the end and is in the terminus
  station; at Navon and Modiin Center no fix is on (tunnel). At junction ends the fixes go to
  the adjoining line or to the end, in the same station where one reaches the end. Dimona's
  line runs 63 m past its zone, so a fix past that end is in no station, as the 300 m margin
  says. 0 exceptions.
- **A position between the line's end and the junction:** yes, finding 7.
- **The five generated cases** (`q4_stored_cases.py`): the claim holds. Of the 721 cases of
  `97a1f78`, 155 are on bundles that did not change and are the same bytes; 559 differ only in
  the version string; `g0024` and `g0204` have the same recording and another expected result
  (rule A, named in the W04 report); `g0007`, `g0071`, `g0206`, `g0214`, `g0227` have another
  recording. The old recording of each of the five, run on .3, gives its old expected result.
  A `Path` over the whole south line stops at Beer Sheva Center on .3 and not on .2, where
  its `m` 86728.0 lay past the line's 86727.8: the generator asks `lo <= m <= hi`. 60 new
  ids, none gone.
- **Where "now inside" publishes more:** finding 1 at Beit Shean (R1). Finding 7 is the one
  place where "now outside" changes a ride.

## Question 1: is the blocker closed?

For a pair of one direction, yes. What I ran:

- **An independent rule A** (`rc.my_rule_a`, with its own zone lookup and same place merge
  from the bundle's JSON, written from SPEC.md) against `legs._station_stop` on every pair
  of one direction of 6,000 random traces (`q1_random.py`, seeds 2000 to 7999): 7,282
  pairs, 2,894 splits, **0 pairs differ**, split tick included.
- **From the output alone**, the same 6,000 traces: no ride holds two gps samples of one
  station more than 180 s apart without a fast fix between them (0 traces; the longest is
  180 s). By ground truth: 0 traces with gps samples of a stay in a zone over more than
  185 s, but for seed 6840 (finding 3). Control: 295 stays of up to 180 s are in a ride.
  The traces mix: the stay at the platform, anywhere in the zone, 0.5 to 30 m inside or
  outside its edge, at a line's end; fixes lost, rejected by accuracy or age, off the
  corridor, in the band, with a tick gap of 10 to 90 s, jumping to a second place (in the
  zone, outside it, in the next zone, across the track); speed 0, missing, small or fast;
  the way in and out plain, without speed, without a fix, rejected or with a slow speed
  field; the way on or back; train or car.
- **By hand** (`q1_attacks.py`): a stand 1 m inside the zone edge (185 s and 900 s: cut),
  on the edge, 1 m outside it (cut too: the first fast fix after it lies in the zone), fixes that change
  between the two sides of the edge (0 s); Kiryat Haim and Kiryat Motzkin: 165 + 165 s
  gives 330 s (the residual the SPEC names), 60 + 175 s gives 235 s, Haim, Motzkin, Haim
  with 120 s or 90 s each gives 0 s (Haim's span counts over the visit to Motzkin); 900 s
  at the first or the last station with the first or last 2 km plain, without speed or
  without a fix: 0 s; 900 s at the airport with fixes all the time or only in the first and
  last 30 s: 0 s.
- No two zones meet or overlap on a line in geometry .3 (the nearest pair is 207 m apart).

Not closed: finding 1 (a pair with a turn), finding 3 (inside one group). Both are older
than the round.

## Question 2: does rule A cut honest rides it should not?

No new kind. Finding 2 has the numbers and the wording that the report lacks.

## What I did not check

- **The fixes of findings 1, 6 and 7** on `fix4-w04-f7-profile` (7881c32): not read and
  not run, on the conductor's word. They get their own review; the verdict stands on it.
- Question 5: the wrong filters are mine, one reading of each named mistake, and a case is
  judged against the filter of its own name only. The first 19 and the six added ones ran
  against the 60 new cases; only `stand_step_anywhere` also ran against older cases (120 of
  the 721). Whether each of the 60 is the only stored case that fails its mistake among all
  781 is the W04 report's claim and was not repeated. The Python tests that go with the cases
  (`tests/test_edge_mutants.py`, the rows of `gen/edge_station_stay.py` in five tick phases)
  were not run.
- Question 6: real recordings (every trace is built, the error models are mine); a phone
  that gives two places in turn; ticks other than 5 s; a stay between two stretches that turn
  around (that is finding 1). The `sign` rule against the model's tests; a variant of `sign`
  that takes a step over a junction as forward (not written); why the `budget` variant
  changes none of the honest rides was not looked at, nor `budget` against the stored cases.
- F7 step 6 (left out on the conductor's word) and the rest of F7 against its text.
- SPEC.md sentences that this diff did not change, but for the time of a fix and position to
  coordinates. The 35 mutants and A01 to A08 of the fix round were not repeated.
- The fix idea of finding 1 against the stored cases and the model's tests.
- Finding 1 at Bet Shemesh, Karmiel, Beer Sheva Center and Dimona; a turn at a junction.
- The model's pytest suite, `make_fixtures --check`, the pgTAP file, the server migration and
  the geometry tests: not run by me. The base row of finding 6 replays all 781 stored cases
  through the model with 0 failures, which is the stored half of `test_fixtures.py`.
- An F7 tick placed past a line's end (read from the code, not built).
- Real recordings. Every trace here is built.

## Commands (R1)

From the repo root, with the venv of the brief:

- `flock /tmp/rm-heavy.lock <python> docs/reviews/W04-round3-recheck-tests/q1_random.py <first seed> 1500 4`
  for 2000, 3500, 5000, 6500: about 2.5 minutes each.
- `<python> docs/reviews/W04-round3-recheck-tests/q1_attacks.py [geometry] [row ...]`: 3 s.
  With `RC_REPO=<an export of another commit>` it tests that tree.
- `<python> docs/reviews/W04-round3-recheck-tests/q1_fix_idea.py`: 2 s.
- `<python> docs/reviews/W04-round3-recheck-tests/q1_holes.py`: 4 minutes, one process.
- `flock /tmp/rm-heavy.lock <python> docs/reviews/W04-round3-recheck-tests/q2_honest.py 4`: 2.5 minutes.

## Commands (R2)

From `docs/reviews/W04-round3-recheck-tests/`, with the venv of the brief:

- `flock /tmp/rm-heavy.lock <python> q3_port_readings.py base 4`: all 781 cases, 6 min 54 s
  on the clock with the wait for the lock in it. `fix_time_rule2`, `fix_time_all`, `no_clamp`,
  `junction_clamp` with `1`: one process each, the four side by side in one lock; not timed.
  `count_ages 2`: 1 s.
- `<python> q3_path_tie.py 3000` (5 s), `<python> q3_path_tie_binade.py` (10 s).
- `<python> q4_line_ends.py [geometry]` (5 s), `<python> q4_gap.py` (3 s),
  `<python> q4_stored_cases.py` (11 s).

## Commands (question 6)

From `docs/reviews/W04-round3-recheck-tests/`, every one under `flock /tmp/rm-heavy.lock`:

- `<python> q6_noise.py steps`: 23 s, one process.
- `<python> q6_noise.py <part> 4 150` for `ou_real`, `ou_best`, `other`, `mp_real`, `limit`,
  and with `4 100` for `mp1`, `mp2`: each under a minute of work with 4 processes; with two
  other helpers on the lock each took 3 to 7 minutes on the clock.
- `<python> q6_rule.py attack 4 25`, `<python> q6_rule.py honest 4 50`: about a minute each.
  `<python> q6_rule.py honest 4 50 50000`: the second honest run, 6 min 43 s on the clock.
- `<python> q6_rule.py stored sign <k> 3 4` for k 0, 1, 2: 6 min 34 s, 3 min 29 s and 55 s
  on the clock. `<python> q6_rule.py finding1`: a few seconds.
- Without the lock, one process, a few seconds each: `<python> q6_sign_why.py honest 8650016 50000`
  and `<python> q6_sign_why.py case g0030 g0037 g0051 g0055 g0094 g0112 g0176 g0199 g0229
  e-f5-line_sign_after_fix_past_junction-over`.

## Commands (question 5)

From `docs/reviews/W04-round3-recheck-tests/`, every one under `flock /tmp/rm-heavy.lock`:

- `<python> q5_cases.py <k> 5 4` for k 0 to 4: the model and the first 19 wrong filters, four
  per run; 1.5 to 9 minutes each on the clock with the wait for the lock.
- `<python> q5_cases.py names no_rule_2,first_station_only,runs_only,stand_step_anywhere,old_rule_and_no_cut,no_rule_2_and_no_cut 4`:
  2 min 26 s.
- `<python> q5_cases.py names stand_step_anywhere,base 2 e-trackstop,e-recheck,e-f5,e-real`:
  120 older cases, 1 min 58 s.
