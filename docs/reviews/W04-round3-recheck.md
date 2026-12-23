# W04 round 3 re-check: the review fix round and geometry 2026-12-20.3

Re-checker: a fresh reader (Fable 5.2, high effort). Diff: `97a1f78..f9c498d` on branch
`review-w04-round3c`. Scripts: `docs/reviews/W04-round3-recheck-tests/`.

**Status: R1 done (questions 1 and 2). R2 (questions 3 to 5 and the verdict) is not done.**
The context guard stopped the run after R1. Findings 1 to 5 below are final for R1; the
verdict waits for R2. As it stands after R1: no blocker in rule 2 itself, one should-fix
that should land before the ports are written (finding 1).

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

## What I did not check (R1)

- Questions 3, 4 and 5: SPEC.md against the model and the port list, the zone end rule for
  every line and the five changed generated cases, the new stored cases. Not started,
  except: the bundles of .2 and .3 differ only in ten zone ends and in `m` of Beer Sheva
  Center (86,728.0 to 86,727.8); five ends grew by 0.1 to 0.5 m to the line's length and
  five shrank to it; at all ten ends `m_A + 1.0 * (m_B - m_A)` equals the zone end exactly
  in doubles.
- The fix idea of finding 1 against the stored cases and the model's tests.
- Finding 1 at Bet Shemesh, Karmiel, Beer Sheva Center and Dimona; a turn at a junction.
- The model's own tests, `make_fixtures --check`, the pgTAP file and the geometry tests:
  not run by me in R1.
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
