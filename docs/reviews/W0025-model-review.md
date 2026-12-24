# W0025 model review (rules A to H in the reference model)

Fresh reviewer, Fable 5.2 high. Branch `review-w0025-model`, code at 0e1b9ea. Scripts in
`docs/reviews/W0025-model-tests/`. No product code, plan or fixture was changed.

| Stopping point | State |
|---|---|
| First run, S1: Q1 (honest rides) | **done** (8666be5) |
| Second run, S1: Q2 (faulty filters) | **done** (3d3eb85). A second reviewer (Fable 5.2 high) took over from the handoff |
| Second run, S2: the sentences for the plan, the verdict | **done**, this commit. A third session (Fable 5.2 high) took over from the handoff. It read the plan and the three rule files, and ran nothing |

## Findings

| # | Weight | Finding | Smallest fix |
|---|---|---|---|
| 1 | should-fix, outside A to H | Two kept ticks under a second apart get one offset and C2 refuses the whole ride (Q1) | On the phone: no tick less than 1,000 ms after the last one. Main's log shows ticket 0041 with this title (b4cbd00, af91bcb); I did not read it |
| 2 | should-fix, a hole in the rules | A ride with gps samples deep inside a tunnel passes every rule. No honest ride has one. 20 of 20 built rides passed, with up to 380 s of such samples in a row (Q2, family T) | A ticket, decided by the conductor. Its text is T1 under "Sentences for the plan": a gps sample more than `f2_tunnel_portal_m` + `e` inside a tunnel on every kept line fails with C3. Not part of A to H |
| 3 | should-fix, text only | A vehicle whose fastest speed is under 15 m/s passes. The right filter drops it (F5 `no_peak`). The plan lists the 15 m/s limit as not visible, but no decision or ticket accepts it (Q2, family V3) | A stated limit, decided by the conductor: sentence P8 for the plan's "Limit of any server check", and a ticket for a soft check (quarantine when no speed field and no step reaches 15 m/s) |
| 4 | note | A faulty filter widens the vehicle the spec already publishes: farther than 100 m from the track, without any speed, with fixes F1 would drop, with a walk away from the track during a stop. None of it is visible after snapping (Q2, family V) | None. Accepted: SPEC.md F5 "What is still published, on purpose" (1) and (3), decisions 24 and 30, the plan's "Limit of any server check" |
| 5 | note | No rule asks that the chain moves towards the station of the run. Not reachable today: no junction lies between a possible F and its station, so a run back needs a path through the start station's zone (A3) or names one station twice (H) | Let S4's scan per geometry version also assert that no junction lies between a qualifying F and its station |
| 6 | note | Eight of the 34 broken filters gave no ride that differs from the right filter's, on 360 fresh recordings and 339 stored cases. They are named under Q2 | S7's `broken` kind needs recordings made for them |
| 7 | should-fix before S6 | Q3 rows 1, 3 and 10: the plan's text leaves a choice where one reading refuses honest rides | P1, P2 and P3 under "Sentences for the plan" go into the plan before S5 and S6 |

No blocker. The verdict is at the end.

## Q1. Is there a ride that the filter publishes and the rules refuse?

**None found for rules A to H.** The current privacy model made 3,065 rides from recordings of my own. 3,062 passed the
whole finish (`checks.recheck`), each with the filter's own station pair. The other 3 were refused by C2 alone, see "C2
and two ticks in one second". 1,404 rides have an F7 run, at least 60 a run at both ends. They are written as the apps
write them: positions at 5 decimals, whole second offsets, the speed at 2 decimals half even (`WireRounding.kt`), so a
speed of 7.995 reaches the server as 8.0.

### What ran

Python of `tools/ingest_ref/.venv` (main checkout), `-B`, one process per script, two at a time.

| Family | Script | Rides | With a run | Refused by A to H |
|---|---|---|---|---|
| 1. The stored recordings of `/tmp/rm-seeds` (the first 750) as another phone would have made them: ticks late by up to 9 s and some by 16 to 65 s; pairs of ticks 1 to 2 s apart; accuracy 20 to 50 m with that much position error; speeds missing (all after a point, every second one, in rows, as -1); a speed field that reads low by a factor; three of these at once | `q1_phones.py` | 976 | 290 | 0 |
| 2. Fresh journeys of `gen.scenarios` (plain, signal, special, long_run), seeds 770000000 and up, with a tick loop of my own in place of the generator's even one. The phone is where the journey puts it at the time of the tick. Styles: late, bunched, coarse, and a speed field that lags 4 s behind | `q1_fresh.py` | 995 | 229 | 0 |
| 3. F7 runs built by hand at all three underground stations: the airport from Tel Aviv, Navon from the airport, Modiin Center with a tick gap over Paatei Modiin, and Navon to the airport with a run at each end. Varied: F from 4 m outside the zone to the 3 km and 20 km limits, mean speed 8.1 to 59 m/s, the last one or two chain fixes without a speed or mixed, the dark time from 0.35 to 1.3 of the profile (so the profile and the fit, also fits slower than 8 m/s), ticks even, late or bunched, and a hole of 45 s in the dark ticks | `q1_runs.py` | 989 | 885 | 0 |
| 4. Trains over every junction of the generator's routes (26 stretches, both ways), with a stand at a signal near the junction (90 to 465 s), stands of up to 175 s at the stations on the way, position error of 2 to 14 m in every direction, speeds missing in rows, ticks even, late or bunched | `q1_junctions.py` | 105 | 0 | 0 |

About ten recordings of the Navon family fall into two of its slices, so family 3 counts about three rides twice.

`cover.py` counts in the same process how often the rides reach the branches that changed in S3 (`RM_COVER=1`, on 570 of
the rides above): 283 runs through rule B, 139 with a chain sample without a speed and 12 where the group needs more
than three samples; `hold` above 0 on 165 candidate paths; 76 parts that pass rule C only as a track stop; 14 rides
with 150 to 180 s in one zone; 71 rides with a sample that keeps two lines; 106 rides with a step under 3 s.

**Not reached by any ride: rule B's last sentence**, where the gps samples end before a group is reached and the
innermost one must lie within 15 s of the ride's other end. It needs a ride whose far end is cut inside the group of G
with at most two of its fixes left, so F lies within two fixes of the other station's zone and the run is nearly the
whole ride. On this network no station is that close to a place F7 can start from (Paatei Modiin is, and F7 step 2
excludes it). The sentence holds by the argument below, but only tests on hand placed rows cover it.

### Why no output fails, rule by rule

I went through each rule against `privacy_ref` before running anything, not against the plan's own reasons.

- **Every moving fix of the filter in the ride is a visible moving sample.** A filter group is on fixes next to each
  other, 15,000 ms apart at most, each with a speed of 8 or more, so it lies inside one server row. Whole, it has three
  samples and `sum(L) >= |dP| - 1.5`. Cut by F6, what is left starts at the ride's first gps sample (the fixes of a
  group are next to each other, and the ride starts at the tick after `a`). A leg never cuts a group, but for the turning
  fix that two groups share, which ends a leg. So the server's parts are parts of the filter's ranges between two
  groups, and what holds for such a range holds for each part of it.
- **`L` is never below the filter's own step by more than 1.5 m.** The uploaded point lies on the filter's line, so
  that line is kept, and the step takes the longest pair. `|dP|` is never above the filter's step length. On one line in
  one direction the errors of the ends cancel, and 2e is four times what one stretch can lose.
- **B.** The chain fixes are the filter's (F7 step 1), each within 15 s and with a field of 8 or a P change of 8 m/s,
  so rows without a speed pass. The walk reaches the first fix of G's group, or the ride's cut end as above.
- **A.** On this network the path that leaves F in its heading is the shortest path: every place F7 can start from
  lies on a stretch without a junction between it and the station (read from the junction list and the 3 km and 20 km
  limits). A5: a profile cruises at v >= 8 and is below 8 m/s only in its last 64 m, inside the zone. The stand of a
  short run is below `hold` for v up to 60. A fit below 8 m/s cruises at `dist / v` or more, so it loses about 1 s
  against 8 m/s before it reaches the zone, where `hold` is 26 s.
- **C.** A step of more than 15 s between two fixes of a leg is a train step by P (a stand and a track stop both ask
  for 15 s). Rows: each step has `|dP| >= 8 s`, and the floors lose under 1 s for the whole row. Track stops: the
  server's stop is the filter's or a part of it, and k parts with true times of 480 s together have at most
  `480 + k - 1` whole seconds, which is what the code allows.
- **D.** F5 rule 2 measures the same samples between the same two groups. Two groups with different directions are
  split by rule 1, which leaves the fixes between them in no leg.
- **F.** The share by floored offsets is off by less than `1 / D`. No sample lies between two samples one second apart,
  so `D - 1` is never 0 where it divides.
- **G.** Slow steps by position outside zones come from a track stop (480 s), the stand of a short run (under 28 s)
  and single steps next to them. The rest is ticket 0032's family (settled).

### Finding 1. C2 and two ticks in one second (outside A to H; should-fix; a ticket, no rule change)

Two kept ticks less than a second apart can get the same `t_offset_s`. Then C2 ("offsets rise") refuses the whole ride.
This is the old C2, not a rule of this work, and the re-check never sees such a ride.

- Measured: with 3 percent of the ticks 150 to 950 ms after the one before, 76 of 94 rides were refused, all by C2
  alone (`q1_fresh.py plain under1 783000000 200`). One such pair in a ride is enough. The 3 refused rides of family 1
  are the same thing: my change of the tick times left pairs under a second apart.
- Can a phone do it? Android's `RecordingSession.loop` takes a tick, then picks the next slot as
  `max(slot + 1, ceil(elapsed / tick))`. After a stall that ends just before a slot boundary the next tick follows at
  once. It needs a tick that is almost 5 s late, so it is rare, and the comment in that loop says stalls happen. I did
  not read the iOS loop and ran no app code.
- Ticket 0040 asks whether the server should refuse close samples. This is the other side: it already refuses the
  closest ones, and the ride is lost.
- Smallest fix, on the phone: the recorder takes no tick less than 1,000 ms after the last one. SPEC.md and the server
  stay as they are.

### Known and kept (not a finding)

The plan's exception for A5: a mean speed field above 60 m/s over the last 12 moving fixes with F under 3.6 km from
the station. `hold` grows with v, so such a ride is refused. I built none.

## Q3. Text against code

Read with the plan's section 1 beside the four files. **No place found where the code does what the text forbids.**
Below are the places where the text leaves a choice that the code makes, so S6 can go either way. Each needs a sentence
in the plan, and "Sentences for the plan" has them. The two places the first run left open are checked:
- *The "Slacks" paragraph against the code.* Read line by line: `kept_lines` (the running nearest distance only widens
  the first pass, the last line filters by the final one), `step` (longest pair), `allowed_stations` (one kept line,
  zone grown by e), `certain_stations` (every kept line, zone shrunk by e) and where each is used: C stand and the reset
  of the track stop sum use the first, D and E the second, A1 and H take the nearest kept line with 300 m + 2e, H rules
  a station out only on every kept line, G uses the zones as they are. Nothing differs from the text but rows 5 and 9.
- *`Row` against a slow version of my own* (`q3_row.py`, every part of the row with its stretches counted from the
  start of that part): 200,000 random rows, 143,455 with a slow part. No difference away from the limit. 13 rows differ
  where a part lies exactly on the limit, since the sums are floats. The plan's rule for the comparison (a value within
  2e of a limit is not compared) covers that. `stretches` equals my count on all rows.

| # | Rule | Text | Code | Risk for S6 |
|---|---|---|---|---|
| 1 | B | "three (`f4_min_fixes`) samples in a row" with 60 m | at least three: all fast samples in a row from F, or from the last sample without a speed, with `L` added up over all of them | high. A window of exactly three refuses an honest train at 9 m/s with ticks 2 s apart (three samples span 36 m) once the walk meets a slow sample farther in |
| 2 | B | "On the way each sample" meets 1 to 3 | the sample that completes the group is tested for the group first and needs no neighbour inward | medium |
| 3 | C, track stop | "added to the earlier track stops" | only parts that failed "train steps" count as stops. A part that passes as train steps adds nothing, as in SPEC.md F5 | high. Counting every part on open track refuses honest rides |
| 4 | Parts | "those before the first and after the last moving sample" | the part includes that moving sample, and a part needs two gps samples | low |
| 5 | G | section 1: a rule that allows something grows the zone by e | C7 uses the zones as they are, no e either way | low, but say it |
| 6 | A | "a candidate end station U must meet all of these" | 2 to 5 are tested for each pair of a kept position of F and a track point of U. The station passes when one pair passes all four | medium |
| 7 | A4 | says nothing about kept lines | fails only when the least distance of the outer sample is above the greatest of the inner one by more than 2e | low |
| 8 | H | silent on which pair wins | least summed distance to the two zones, then bundle order of from, then of to (docstring of `checks.py`) | medium: another order gives another station on a tie |
| 9 | C, track stop | "since the last gps sample in a zone" | among the gps samples up to b, the part's own included, zone grown by e on any kept line. A stop counts when its last sample comes after that one | low |
| 10 | Visible moving group, B | "gps samples in a row" | in a row among the gps samples. Interpolated samples between two of them do not end the row, only a slow or missing speed or more than 15 s | high. A phone with a fix at every second tick has an interpolated sample between all its moving fixes. Read as "next to each other in the upload", it has no group, and rule B refuses its run |

Also seen: `stations_within` takes `min()` over `zone_distance`, which is `None` when no path exists, and raises on a
bundle with a line that cannot be reached. The real bundles are connected. Model only.

## Q2. What a faulty filter can publish past rules A to H

**One hole (finding 2, tunnels), one limit that nobody has accepted by name (finding 3, slow vehicles), and the known
limit of a vehicle beside the track. No walk, stay or stop longer than the spec allows passed.**

### What ran

`q2_faulty.py` breaks the privacy model in 34 ways, one at a time: a threshold with the wrong unit or missing, a rule
left out, three older behaviours. Each broken filter ran on two sets, and every ride that differs from the right
filter's went through the finish (`checks.recheck`) and then the soft check C4, which quarantines a ride.
- 360 fresh recordings with the generator's label for every tick, 60 each of six families: plain, near an underground
  station, signal stop, long run to Navon, and plain and near-underground with 60 or 100 percent of the speeds missing
  (`q2_faulty.py 0 34 60`, about 12 minutes).
- The 339 stored edge cases on real geometry (`e-*` in `schema/fixtures/privacy/cases`). Each sits at one rule's limit.
  They have no labels (`q2_edge.py 0 34 e-`).

Measures of a ride that passes: `off`, the longest time of samples in a row that the labels put away from the train,
with a gps sample among them; `stay`, gps samples in a row in one zone with no speed of 8 or more; `stop` and `slow`,
gps steps in a row under 8 m/s by position, outside zones and anywhere; `wrong`, an end station that the journey never
touched and no ride of the right filter names. The labels call a long wait at a station on the way "train", so `off`
alone would miss it. `q2_look.py` prints one ride for reading.

| Broken filter | Fresh: differ, refused, C4, pass | Stored: differ, refused, pass | Passing rides over a limit |
|---|---|---|---|
| F1 any accuracy | 22, 0, 2, 20 | 1, 0, 1 | one with off 210 s, equal to the right filter's ride (V) |
| F1 any fix age | 0 | 0 | not exercised |
| F2 corridor 400 m | 2, 0, 1, 1 | 1, 0, 1 | none. The one C4 held had off 239 s (V1) |
| F2 no tunnel rule | 4, 0, 1, 3 | 0 | one with off 325 s, equal to the right filter's (V). See family T |
| F3 off fixes never end a run | 7, 0, 4, 3 | 0 | none |
| F4 speed limit 2.2 | 13, 6 (C), 0, 7 | 15, 12 (C, D), 3 | none over 180 s; one wrong station (V4) |
| F4 missing speed moves | 106, 7 (B, A5, C), 3, 96 | 64, 4 (A5, B, D), 59 | one with off 420 s (V2); two wrong stations (V4) |
| F4 no gap limit | 23, 11 (B, C), 2, 10 | 3, 3 (C, D), 0 | none |
| F4 off fix between ignored | 0 | 0 | not exercised |
| F4 two fixes, no advance | 52, 4 (B), 1, 47 | 2, 0, 2 | one wrong station (V4) |
| F5.1 no reversal split | 0 | 1, 0, 1 | none (stay 80 s at HaHagana, a change of trains) |
| F5.2 off | 1, 1 (D), 0, 0 | 35, 35 (D), 0 | none |
| F5.2 as before round 3 | 0 | 29, 29 (D), 0 | none |
| F5.3 every step is a train step | 20, 14 (C, G), 0, 6 | 25, 25 (C, G), 0 | none |
| F5.3 stand without the 15 s | 2, 2 (C), 0, 0 | 0 | none |
| F5.3 train step by the speed field | 6, 1 (C), 1, 4 | 3, 0, 3 | none |
| track stop without a time limit | 3, 3 (C, G), 0, 0 | 1, 1 (C, G), 0 | none |
| track stop: each stop alone | 0 | 0 | not exercised. The model's own test has the ride ("C two of 300 s") |
| track stop near a station allowed | 0 | 0 | not exercised |
| track stop out of sight and off the track | 5, 0, 0, 5 | 1, 1 (C), 0 | none |
| F5 no progress or peak asked | 0 | 3, 0, 3 | three, a car at 14 m/s for 550 s (V3) |
| F6 an interpolated tick touches | 0 | 0 | not exercised |
| F6 keeps the ticks in the end stations | 172, 172 (H), 0, 0 | 353, 353 (H), 0 | none |
| F6 cuts at the first tick in the start station | 168, 168 (H), 0, 0 | 349, 349 (H), 0 | none |
| F6 no 300 m | 3, 3 (H), 0, 0 | 0 | none |
| F7 chain not asked | 10, 9 (B), 0, 1 | 0 | one wrong station (V4) |
| F7 station before the target not asked | 0 | 16, 16 (E), 0 | none |
| F7 path through another zone | 0 | 0 | not exercised, as the plan says of rule A3 |
| F7 no open limit | 0 | 3, 0, 3 | none. All three are shorter train rides without a run |
| F7 stretch as before round 2 | 2, 0, 0, 2 | 0 | none |
| F7 profile as before ticket 0036 | 56, 51 (A5, G), 0, 5 | 21, 12 (A5, G), 9 | none (P) |
| F7 any heading | 0 | 0 | not exercised (finding 5) |
| F7 any length of run and fit speed | 0 | 0 | not exercised |
| F8 by tick number | 150, 7 (F), 9, 134 | 8, 1 (F), 7 | two, equal to the right filter's rides (V); see P |

The right filter itself publishes up to 325 s off the train in these recordings (two rides over 180 s, both a car in
the corridor before the train), a stay of up to 111 s and a track stop of up to 300 s.

### Every passing ride with more than 180 s off the train

| Broken filter, recording | Off the train | What it is | Judgement |
|---|---|---|---|
| F4 missing speed moves, signal 782000010 | 420 s | The whole ride is a car at about 24 m/s beside the track from the airport's zone to HaHagana's, and the phone gave no speed at all. The right filter makes no ride, since nothing counts as moving | Family V2. Accepted limit |
| F1 any accuracy, plain 780000034 | 210 s | 195 s of a car in the corridor and 15 s of a walk before the train. The right filter publishes the same seconds from this recording | Family V. Accepted limit, not caused by the fault |
| F2 no tunnel rule and F8 by tick number, signal 782000015 | 325 s | The same: a car in the corridor, 270 s, and a walk of 55 s. The right filter publishes it too | Family V. Accepted limit, not caused by the fault |
| F8 by tick number, plain 780000034 | 210 s | As the second row | Family V |
| F2 corridor 400 m, plain 780000039 (held by C4) | 239 s | A car 115 to 300 m from the track for 154 s, then 85 s of a walk in HaHagana's zone, then the train. C4 held it only because this recording has a generated outlier on the train part (two steps over 400 m/s). Without one it passes | Family V1. Not visible, accepted limit |
| F5 no progress or peak asked, `e-turntie-nahariya` (3 cases, no labels) | 550 s | A car at 14 m/s from Akko to Nahariya, the whole ride. The right filter drops the leg for its peak speed | Family V3. Finding 3 |

### The families

**V. A vehicle beside the track at 8 m/s or more. Accepted limit, already decided.** SPEC.md F5, "What is still
published, on purpose", item (1): the filter cannot tell such a vehicle from a train, a train rider who goes on by car
included, and item (3): a stay of up to 180 s in a zone on the way. Decisions 24 and 30 (up to 470 s measured), and the
v1 plan's section 4. The server sees positions on the track, so it cannot do better. A faulty filter widens it in four
ways, and the server can see none of them:
- **V1, farther than 100 m from the track** (F2 corridor). The plan names "the distance to the track before snapping"
  as not visible. Accepted by the plan's "Limit of any server check".
- **V2, without any speed** (F4 missing speed moves). The server takes a ride without speeds by position alone, which
  it must, since a phone may give none. Nothing slow passed this way: of 170 differing rides 11 were refused, and no
  passing ride had a stay over 180 s or a slow stretch over 480 s. Not a hole: the vehicle is the same one that the
  right filter publishes from a phone that gives speeds.
- **V3, slower than 15 m/s at its fastest** (F5 `no_peak`). **Not accepted anywhere by name. Finding 3.** The right
  filter drops a leg whose fastest moving fix is under 15 m/s, which keeps out a car in town, a bus or a fast bike. A
  filter without that rule publishes it, and no rule A to H or C4 asks for it. The plan's list under rule C says the
  15 m/s limit is not visible. That is true for a hard check: F6 can cut the fast fixes of an honest leg out of the
  ride. I found no decision or ticket that accepts the gap.
- **V4, joined to a train ride.** The train arrives, the rider walks under 60 s in the zone and drives on beside the
  track. The right filter loses the ride for missing speeds, the broken one publishes train and car as one ride with
  the car's station as its end (recordings 785000036 and 785000053, 81 to 130 s off the train). Item (1) of SPEC.md
  F5 names exactly this.

**T. Gps samples deep inside a tunnel. A hole in the rules. Finding 2.** F2 takes a fix more than 150 m inside a
tunnel as no fix, so the right filter never publishes a gps sample there: 0 in 663 rides of 1,019 recordings
(`q2_tunnel.py honest`). No rule A to H looks at it. A filter without the tunnel rule publishes a vehicle on the road
above a tunnel, or a phone that reckons on without a signal, as measured positions in the tunnel. Built to see it: a
phone with a fix all the way from HaHagana to Navon, 20 recordings. All 20 rides passed the finish and C4, with 93 to
122 gps samples deep in the tunnels, up to 380 s in a row (`q2_tunnel.py 20`). The harm is more to the data than to
privacy: tunnels are where the project measures, and these samples say "gps" where a train has none. The fresh
recordings showed it only in passing (4 rides differ, the generator's bus above a tunnel drives too short a way).
- Smallest fix: a rule of one sentence. "A gps sample that lies more than `f2_tunnel_portal_m` [150] + `e` inside a
  tunnel on every kept line fails (C3)." No output fails it: F2 classes by the nearest line, and the tunnel ranges are
  already in the plan's `near` mode. One thing to check first: F8a may place a fix on the line before it when that
  line is under 15 m farther, so a place where one of two lines side by side is in a tunnel needs a scan per geometry
  version, as for the line tolerance.

**P. Positions that the filter invents, a little off. Not a privacy fault.** The old F7 profile (56 and 21 rides
differ, 63 refused by A5) passes only on runs under 3.6 km, where its stand at F is inside `hold`: the 14 runs that
passed are 1,406 to 1,786 m long. F8 by tick number
(158 differ, 8 refused by F) passes when the samples are within rule F's slack, one second of travel. Both are
positions in a tunnel or between two fixes, never a real place. What passes is misplaced by less than the slack that
the plan gives honest rides.

**Everything else was refused or is harmless.** A stay over 180 s (F5.2, 65 rides) always failed D. Slow steps kept
as train steps and a track stop without a limit failed C or G. Both F6 faults failed H in all 1,042 rides. A run
without its chain failed B in 9 of 10, and the tenth is V4. The rides that pass and are not in the tables above are
train rides that the broken filter cut at another place, with at most 180 s off the train.

### What this does not show

- Eight broken filters gave no ride that differs (finding 6): F1 any fix age, F4 off fix between ignored, track
  stop each stop alone, track stop near a station allowed, F6 an interpolated tick touches, F7 path through another
  zone, F7 any heading, F7 any length of run and fit speed. For "each stop alone" the model's test
  `test_recheck_legs.py` has the ride. The others rest on the rule by rule reading.
- One run of 360 recordings. Two of its rides with more than 180 s off the train were not also the right filter's,
  and C4 held one of them. A larger run can find more rides of families V and T. I expect no new family, but I did
  not run it.
- The stored cases have no labels. There a ride counts as clean when `stay`, `stop` and `slow` are under the limits,
  which cannot see a vehicle.
- Finding 5 is an argument, not a run: I built no ride with a run against its chain.

## Sentences for the plan

Text for section 1 of `docs/plans/2026-12-23-server-recheck.md`. Each block is plan text, ready to paste, with its
place named above it and the code it was read against below it. The plan itself is not edited by this review.

How they were checked: each sentence was read once more against the model at 0e1b9ea, line by line, in
`tools/ingest_ref/ingest_ref/recheck_track.py`, `recheck_legs.py` and `recheck_ends.py`. Nothing was run for them.
Not read in this session: `checks.py`, `privacy_ref` and SPEC.md. Where a sentence leans on one of those, the note
under it says so.

| Block | Q3 row or finding | Rule | Needed before |
|---|---|---|---|
| P1 | 10 | Notation, visible moving group | S5 and S6 |
| P2 | 1, 2 | B | S5 |
| P3 | 3, 9 | C, track stop | S6 |
| P4 | 4 | Parts | S6 |
| P5 | 5 | G, zones | S6 |
| P6 | 6, 7 | A | S5 |
| P7 | 8 | H | S5 |
| P8 | finding 3 | Limit of any server check | no stage; it is a limit, not a rule |
| T1 | finding 2 | text for a ticket, **not part of A to H** | no stage |

### P1. "Gps samples in a row" (row 10)

**Place 1.** "Notation", in place of its last sentence ("`gps` samples next to each other in the upload are on fixes
next to each other in the leg, because the filter gives every tick between two of them a position.").

```text
Two gps samples are **next to each other** when no other gps sample lies between them in the upload. The interpolated
samples between them do not count: the filter gives every tick between two fixes a position, so the two stand for
fixes next to each other in the leg. "Gps samples in a row", "the next gps sample" and "a gps step" are all meant
this way. A gps step goes from one gps sample to the next: `D` is the difference of their two offsets and `L` the
track distance of their two positions, and the samples between them take no part in it. The visible moving groups,
the parts and rules B, C, D and E look at gps samples only. A sample of another source enters only where a rule names
it: the run in A, the ride's outer sample in B and in the gap rule of C, and rules F, G and H.
```

**Place 2.** "Visible moving group", after "because F6 may have cut the rest."

```text
A row ends at a gps sample with a speed under 8 or without one, which is in no row, and at a step of more than 15 s
to the next gps sample, which starts a new row. An interpolated sample between two gps samples never ends a row, so a
phone that gets a fix at every second tick has groups like any other. The `L` that is summed is that of the row's gps
steps. "Any length" means both limits: a row that holds the first or last gps sample of the ride needs neither three
samples nor the 60 m.
```

Read against: `RideTrack.gps` (`recheck_track.py` line 73), `moving_groups` and `_advances` (lines 161 to 181),
`parts` (lines 200 to 213), `chain_steps`, `rule_c`, `rule_d` (`recheck_legs.py` lines 16 to 99) and
`run_at`, `run_failures`, `_chain_to_a_group` (`recheck_ends.py`): each walks `ride.gps`, and every step they measure
is `ride.step(i, j)` between two of its members.

### P2. Rule B: when the group is reached (rows 1 and 2)

**Place 1.** Rule B, in place of its first paragraph up to "On the way each sample". The list 1 to 3 and the sentence
after it ("When the gps samples end before a group is reached ...") stay as they are.

```text
*(S3: rewritten.)* From F inward, one gps sample after the other, until a group is reached. **The group is reached**
at the first sample with `speed_mps >= 8` where the samples with such a speed in a row up to it, counted from F or
from the first such sample farther in than the last sample without a speed, are at least three (`f4_min_fixes`) and
the `L` of all their steps, summed, is at least 60 m (`f4_min_advance_m`) less `2e` for each stretch. All of them
are summed, however many: this is not a window of the last three. Rule B makes this test itself and does not take
the visible moving groups of rule C, because there F's row counts with any length. The sample that completes the
group is tested for nothing else: it needs no gps sample farther in, and 2 and 3 are not asked of it. Each sample
before it, F included,
```

**Place 2.** Rule B, a new bullet after "*Why no output fails.*"

```text
- *Why all of them and not three.* A train at 9 m/s with a fix every 2 s covers 36 m in three samples, less than the
  54 m that 60 m less `2e` asks on one stretch. A window of three never reaches a group, and the ride fails at the
  first slow sample farther in. Summed over all, the group is reached at the fourth or fifth sample.
```

Read against `_chain_to_a_group` (`recheck_ends.py` lines 147 to 170). `fast` grows with every sample that has a fast
speed field, is emptied only by a sample without a speed (line 162), and a slower sample fails the ride (line 164).
The test of line 158 counts `len(fast)` and sums the steps of all of `fast` with `stretches`. It returns before the
15 s test of line 166 and the row test of line 168, which is row 2. A gap of more than 15 s fails the ride and does
not start a new row, so every step that is summed has `D <= 15`. `rule_b` never calls `moving_groups`.

### P3. Rule C: which parts are stops, and the sum (rows 3 and 9)

**Place.** Rule C, after item 2 ("Track stop") and before "And for every step, moving or not".

```text
**Which parts are stops, and the sum.** The parts are taken in upload order. A part that passes as train steps (1) is
no stop and adds nothing to the sum, also on open track. Only a part that fails 1 is tested by 2. Without the other
conditions of 2 the ride fails. With them the part is a **stop** of `D(a, b)` seconds, the difference of the offsets
of its first and last sample. Let z be the last gps sample at or before b, the part's own samples included, that is
in a station zone grown by `e` on at least one kept line. The earlier stops in the sum are the stops whose last
sample comes after z, and all earlier stops when the ride has no such z. With n of them, the part passes when its own
seconds plus theirs are at most `f5_track_stop_max_s` [480] + n.
- *Why only a part that fails 1 counts.* A part can be minutes of fast travel, for example gps samples without a
  speed between two groups. If every part on open track counted, two such parts would add up to more than 480 s and
  an honest ride would fail.
- *Why n.* Offsets are floored, so k stops with true times of 480 s together can show up to 480 + k - 1 whole seconds.
```

Read against `rule_c` (`recheck_legs.py` lines 39 to 58): line 48 skips a part that passes `_train_steps` before
anything is added to `stops`; line 51 fails a part that is not between two moving samples or not on open track;
line 53 takes z over `ride.gps` with `i <= b` and `allowed_stations`; line 54 keeps the stops with `last > z`; line 56
compares with `track_stop_s + len(earlier)`. `_train_steps` is lines 61 to 71, `_on_open_track` lines 74 to 83.

### P4. Parts (row 4)

**Place.** "Parts", after "and the whole ride when it has none."

```text
A part holds both of its end samples: the part before the first moving sample ends with that sample, and the part
after the last one starts with it. A part needs two gps samples or more; a single one is no part.
```

Read against `parts` (`recheck_track.py` lines 200 to 213): `i >= a` and `i <= b`, and `len(samples) > 1`.

### P5. Rule G uses no `e` (row 5)

**Place 1.** "Slacks", at the end of the bullet "*Zones.*"

```text
Rule G is the one exception: it takes the zones as they are.
```

**Place 2.** Rule G, after its first paragraph.

```text
Rule G uses no `e`. The zones are taken as they are, neither grown nor shrunk, and the step test is `L < 8 * D`
without slack. The stretch is counted in offsets, from the first sample of its first slow step to the last sample of
its last one.
```

Read against `slow_stretch_s` and `rule_g` (`recheck_legs.py` lines 133 to 151): `stations_at(p, 0)`, `any` over the
kept lines for "in a zone", `step.metres` (the longest pair) below `min_speed_mps * step.seconds`, and
`seconds > slow_stretch_s`.

### P6. Rule A: a station passes by one pair (rows 6 and 7)

**Place 1.** Rule A, after "The end station is chosen among the stations that pass, not nearest first."

```text
Condition 1 is asked of U once. Conditions 2 to 5 are asked of a pair: one kept position of F and one track point of
U, of which a station has one for each line it is on. The path of 2 and 3 and the `d` of `hold` go from that position
of F to that track point by the shortest path, not to the edge of the zone. The distances of 4 and 5 are track
distances to the same track point. U passes when one pair passes all of 2 to 5. Two pairs that each pass a part of
them do not add up.
```

**Place 2.** Rule A, at the end of condition 4.

```text
Where a sample keeps more than one line, every kept line of every sample of the run counts, F included: 4 fails only
when the least distance of the outer sample is more than `2e` above the greatest distance of the inner one, and the
metres of a step in 5 are the greatest distance of the inner sample less the least of the outer one.
```

Read against `run_failures` (`recheck_ends.py` lines 80 to 96, the pairs in lines 94 to 96) and `_path_failures`
(lines 99 to 116: the path in line 101, A4 in lines 108 to 110, A5 in lines 112 to 115). The 1,200 + 1 s span check of
H and rule E are asked of U once as well, as the plan already says.

### P7. Rule H: which pair wins (row 8)

**Place.** Rule H, a new bullet at the end.

```text
- *The pair.* Each station that passes at the start is paired with each that passes at the end, the two being
  different after merging. The pair with the least sum of the two distances from the ride's outer samples to the
  zones wins. On equal sums the pair whose `from` comes first in the bundle's order of stations wins, then the one
  whose `to` does.
```

Read against `stations_pair`, `end_stations` and `stations_within` (`recheck_ends.py` lines 174 to 213). The distance
is `zone_distance` of `privacy_ref`, which I did not read; the docstring of `stations_within` says it is 0 inside the
zone. Two things follow for S5 and S7, neither checked here:
- The SQL needs the bundle's order of stations. Whether the import stores it, I did not look.
- Model and database measure on different geometry, so two pairs with nearly equal sums can come out the other way
  round. The plan's rule for the comparison (within `2e` of a limit) does not name this case. My suggestion for
  section 4: a ride where two passing pairs have sums within `4e` of each other is not compared. No ride of Q1 or Q2
  showed such a pair.

### P8. The slow vehicle, a stated limit (finding 3)

**Place.** "Limit of any server check", at the end of the paragraph. NNNN is the ticket the conductor files.

```text
One more limit is stated here and not closed: a vehicle beside the track that never reaches 15 m/s. The filter drops
a leg whose fastest moving fix is under 15 m/s (F5). The server cannot ask the same of a ride, because F6 can cut the
fast fixes of an honest leg out of it. So a client without that limit gets a vehicle at 8 to 15 m/s published: a car
at 14 m/s for 550 s from Akko to Nahariya passed rules A to H and C4 (`docs/reviews/W0025-model-review.md`, Q2,
family V3). Ticket NNNN holds the question of a soft check.
```

Rests on Q2 (three stored cases `e-turntie-nahariya`, broken filter "F5 no progress or peak asked"). The model has no
line for it, which is the point.

### T1. The tunnel rule, text for its ticket (finding 2). Not part of rules A to H

Not for section 1 of the plan now. The conductor decided that this is a ticket and that SQL for A to H does not wait
for it.

```text
Title: A gps sample deep inside a tunnel passes every server rule

Symptom. F2 takes a fix more than `f2_tunnel_portal_m` [150] inside a tunnel as no fix, so the filter never publishes
a gps sample there. No rule A to H of the server re-check asks for it. A client without the tunnel rule gets a
vehicle on the road above a tunnel, or a phone that reckons on without a signal, published as measured positions in
the tunnel.

Evidence. `docs/reviews/W0025-model-review.md`, Q2, family T. Honest rides: 0 such samples in 663 rides of 1,019
recordings. Built: a phone with a fix all the way from HaHagana to Navon, 20 recordings. All 20 rides pass the finish
and C4, with 93 to 122 such samples each and up to 380 s of them in a row (`q2_tunnel.py 20`).

Why it matters. Less for privacy than for the data: tunnels are where the project measures, and these samples say
"gps" where a train has none.

Proposed rule (new, not one of rules A to H). A gps sample that lies more than `f2_tunnel_portal_m` + `e` inside a
tunnel on every kept line fails with C3. Interpolated and extrapolated samples are not tested: an honest ride has
them in every tunnel.

To check before it is written.
1. "Inside" must be measured the way F2 measures it. The review that proposed the rule did not read F2 against this
   sentence.
2. F8a may place a fix on the line before it when that line is under 15 m farther. Where one of two lines side by
   side is in a tunnel, the uploaded position can lie on the tunnel line while F2 judged the other one, and 15 m is
   more than `line_tol_m`, so the server may keep the tunnel line alone. A scan per geometry version, as for the line
   tolerance, must show that no such place lets an honest sample fail.

Scope to decide. Before the server takes real uploads, or after. The rule needs only the stored positions, the source
of each sample and the tunnel ranges, so it can also be run later over rides that are already published.
```

## Verdict

**Yes: rules A to H may be written in SQL now. No blocker.**

- Q1: no rule A to H refused an honest ride in 3,065 rides of four families.
- Q2: from 34 broken filters no walk, stay or stop longer than the spec allows got past the rules. What passed is the
  vehicle beside the track that the spec accepts, the slow vehicle (finding 3) and the tunnel samples (finding 2).
- Q3: the code does nothing that the plan's text forbids. The text leaves ten choices open, and the code makes each.

Conditions and order:
1. **P1, P2 and P3 go into the plan before S5 and S6 start** (finding 7). In each, one fair reading of today's text
   refuses honest rides, and the SQL authors do not see the model. The comparison of S7 would show it, but only after
   the SQL is written. P4 to P7 go in at the same time; they cost nothing and close the other five rows.
2. S4 (geometry relations and config) touches none of them and can start at once.
3. **Findings 2 and 3 as tickets: I agree that neither holds back A to H.** The tunnel rule is one more test on each
   gps sample and changes no rule A to H, so nothing written now has to be undone for it. It should not go into S6 in
   a hurry either: without the F8a scan of T1 it could refuse honest rides, which is the worse fault. Finding 3
   cannot be a hard rule at all, so stating the limit (P8) is the whole fix on this side.
4. Finding 1 is ticket 0041 on main. Finding 5 asks one more assertion of S4's scan. Finding 6 asks recordings of S7.

What the verdict does not cover:
- This session ran nothing. The numbers of Q1 and Q2 are those of the two sessions before it.
- Eight of the 34 broken filters gave no ride that differs (finding 6), and rule B's last sentence was reached by no
  honest ride (Q1). Both rest on reading and on the model's own tests.
- The sentences were read against the three rule files only. `checks.py` (the order of the rules in the finish, the
  answer when no pair of stations is left), `privacy_ref` and SPEC.md were not read for them.
- The model raises in `stations_within` on a bundle with a line that cannot be reached (Q3). The SQL must not copy
  that: on such a bundle it should refuse or pass by a stated rule. The real bundles are connected.
