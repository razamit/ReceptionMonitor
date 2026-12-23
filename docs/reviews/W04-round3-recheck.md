# W04 round 3 re-check: the review fix round and geometry 2026-12-20.3

Re-checker: a fresh reader (Fable 5.2, high effort). Diff: `97a1f78..f9c498d` on branch
`review-w04-round3c`. Scripts: `docs/reviews/W04-round3-recheck-tests/`.

**Status: R1 done (questions 1 and 2). R2: questions 3 and 4 done. Questions 5 and 6 and the
overall verdict are not done.** The context guard stopped the first run after R1 and the second
after question 4. As it stands: no blocker found; three should-fix that should land before the
ports are written (findings 1, 6 and 7). Finding 1 is decided by the conductor (fix before the
ports). F7 step 6 is left out of R2 on the conductor's word (fixed on `fix4-w04-f7-profile`).

## Verdict

Not given yet. See the status line.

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
in this diff. Real GPS error does not jump like that for 15 minutes; 45 m to and fro is
enough though.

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

- **Questions 5 and 6: not started.** The new stored cases (`e-mutant-*`, the `station_stay`
  cases, `e-mutant-two-long-stays-split-in-the-first`) against their names; finding 4 with a
  realistic noise model and its verdict. The overall verdict waits for them.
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
