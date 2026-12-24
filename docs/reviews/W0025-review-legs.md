# W0025 full review, half two: rules C, D, F, G, the finish, the geometry relations, the judges

Reviewer: Fable 5.2 (high), a fresh helper. Branch `review-w0025-legs`, from 1f9cbbc. Written 2026-12-24.

**State: not finished, close to it.** S1 and S2 are done. S3 is done in part: O1 is measured, the two judges of the
older filters are tested on made-up input, O2 is read only, and no fault was planted in the database under a judge.
Three reviewers of the same kind worked on this half in turn; the second stopped at its context limit inside S3.
The lists at the end say exactly what was run, what was only read and what is open.

**Verdict for this half: merge is possible from this half's side, with finding 1 as should fix.** No blocker. Rules
C, D, F and G do what section 1 of the plan says on every ride sent, the plan's rules follow from SPEC.md F5, F8 and
section 5, and the finish refuses on every null, empty part and error that I could make. Finding 1 is treated as
should fix by the conductor and is not worked on here. Findings 3 and 4 are notes: 3 is the same mechanism as 1 at a
junction, small for a phone that runs the app; 4 is a gap in one judge. The doubt O1 about the judge of `broken` did
not hold. The verdict rests on judges that I tested from the outside only: what is open in S3 is listed below.

## Method

- I read SPEC.md F1 to F9 and section 5, then section 1 of the plan, then migrations 300150, 300200 and 300300, rule by
  rule, before running anything.
- I wrote my own version of rules C, D, F and G from the plan's text (`W0025-review-tests/legs/mymodel.py`): brute
  force, every part of a row tested for "slow for certain", the chain by its definition and not by a count. I had read
  the SQL before, so it is not blind. I did not open `ingest_ref/recheck_legs.py` or `recheck_track.py`.
- Random rides on exact positions went to `app.leg_recheck` and `app.slow_stretch_s` and to my version
  (`fuzz.py`): stands, gaps of 15 and 16 s, speeds of 7.9 and 8, samples 2.9, 3 and 3.1 m from zone ends, interpolated
  samples at the tolerance plus and minus 0.01 m, rides without a gps sample, a second kept line.
- One planted fault in a transaction that was rolled back.

## Findings

### 1. A stand of any length passes in the 3 m inside each end of a station zone (note; seen running)

- File: `supabase/migrations/20261223300300_w0025_recheck_legs.sql`, lines 242 (C takes the zone grown by `e`), 291 to
  297 (D takes it shrunk by `e`) and 349 (G takes it as it is). The plan asks exactly this (section 1, "Zones").
- Ride (`s1_rides.py`, ride 2): a train from 71,300 m on `coast`, then 401 gps samples every 5 s with speed 0 at
  73,533.5 m, which is 1.5 m inside Caesarea's zone (73,532 to 74,378 m), then the train on to 81,200 m.
- Answer: no rule refuses it. C calls every step a stand in a station, D does not count the samples as in the zone, G
  does not look inside a zone. 2,000 s of a stand are published, with true speeds and the usual 5 s ticks. The time has
  no limit but the ride's own.
- The neighbours behave as the plan says: 1.5 m before the zone start G counts 2,000 s and answers C7; 3.5 m inside,
  D refuses; 3.5 m before, C refuses.
- Why only a note: it is a case of the accepted limit "within the position slack" (with `position_tol_m` 0 rule D
  refuses it). It differs from the cases the plan lists there: it needs no to and fro, no missing speed and no sample
  every second. It needs a rider whose place projects into one of those 3 m, about 450 m of track in all (76 zone
  entries, two ends each), with a train group before and after. I pass it on because the plan's text gives 1,200 s as
  the figure for a zone and this one has none.

- Added in S2 (`s2_junction2.py`, through `rpc.finish_ride`): the sentence "the time has no limit" holds for the hard
  checks only. The same ride with 2,000 s at one position is quarantined by the soft check C4 (a run of steps under
  0.5 m/s by straight distance, longer than 1,200 s), so it is kept and never published. With 1,195 s it is accepted.
  A stay whose positions move 2.5 m or more between ticks is not a stop for C4.

### 2. The known open point: a step above 15 s inside a station (note; seen running, and a planted fault)

- File: the same migration, line 242, `(k.inside and k.d <= max_gap)`.
- The SQL is right. A step inside a station that is longer than 15 s is not a stand. It goes into the row test with its
  neighbours, as SPEC.md F5 step 3 asks (a stand is at most 15 s, anything longer must make 8 m/s).
- Ride (`s1_rides.py`, ride 1): between two train groups, three gps samples with speed 0 inside Caesarea's zone, 16 s
  and 115 m apart each. One such step is not slow for certain by itself (115 + 6 is not below 8 times 15), two in a
  row are (236 is below 248). The database answers C. With only one such step it passes, which is the slack at work.
- Planted fault (`planted_station_gap.py`): with `(k.inside)` in place of the condition the same ride passes every
  rule. So this ride kills the mutant that the report lists as surviving ("a step inside a station counts as good
  when it is longer than 15 s"). Until a test like it is in pgTAP 17, nothing there holds this condition.

### 3. A stand at a junction, outside every station, passes C and G where a position keeps two lines (note; seen running)

- Files: `supabase/migrations/20261223300150_w0025_ride_positions.sql`, `app.position_step` (the longest track
  distance over the kept lines of both samples); `20261223300300_w0025_recheck_legs.sql`, rule C through
  `app.steps_slow` and rule G, line 346 (`p.metres < vmin * (x.next_t - x.t)`). The plan asks for it: "a rule refuses
  only when it fails for every kept line" (section 1, "Line").
- What happens: just after a switch two lines run a few metres apart. A position there keeps both, at `m` metres
  after the switch on each, so its two kept positions lie `2m` apart by track. A phone that stands there uploads the
  same position at every tick, and every step gets that length. With a tick every 5 s rule C cannot call the stand
  slow from 34 m on (34 + 6 of slack is 8 m/s), rule G from 40 m on (no slack there). No zone is near, so D is silent.
- The plan's figure is off. It says two kept positions are more than 32 m apart in one place only, inside a station
  zone. That scan took points on the full track. A phone uploads a position on its bundle line, rounded to 5 decimals.
- Scan (`twolines_find.py`, `twolines.py`, `twolines_phone.py`; all three versions give the same numbers outside
  zones, since the track is the same). Every position of 5 decimals within 10 m of a line was tested: 8,922 keep two
  lines, never three, and every pair has a path.
  - Positions on a phone bundle line, walked every 0.2 m: 171 keep two lines, 98 of them outside every zone. Six lie
    34 m or more apart, up to 42.0 m: two on `coast` and two on `east` after their switch at `coast` km 76.368, one on
    `a1` and one on `lod` after the switch at `a1` km 6.814. One of the six reaches 40 m.
  - Any position within 10 m of a line, which is all that C1 asks: 4,785 positions outside every zone lie 34 m or more
    apart, up to 3,444 m. The widest place is 1.7 km of `coast` beside `sharon`, for positions 7 m or more from their nearest line.
    The app never uploads such a position, a client that does not place its positions on the track could.
- Rides through `rpc.finish_ride` (`s2_junction.py`, `s2_junction2.py`), a train from Caesarea to Hadera West with a
  stand at the bundle position 21 m along `east` (lat 32.46576, lon 34.94413), speed 0, a tick every 5 s:
  - 1,195 s and 1,205 s: accepted, on 2026-12-20.3. `leg_recheck` is empty and the slow stretch is 0 s.
  - 2,000 s: the hard checks pass on 2026-12-20.1 and 2026-12-20.3, and the soft check C4 quarantines the ride.
  - The same 2,000 s on one line, 100 m earlier: refused, C3 (rule C), slow stretch 1,995 s.
  - 3,000 s to and fro between this position and the next bundle position that keeps two lines (3.8 m away, pair
    34.4 m): C passes, G counts 2,995 s and the ride is refused with C7.
  - At the bundle position 17 m after the switch on `coast` (pair 35.1 m, `s2_junction3.py`): 595 s are accepted,
    610 s are refused with C7. Rule C is silent both times.
- Why a note: for the app it comes to one position of about one square metre where a stand of up to 1,200 s is
  published (a track stop may last 480 s), and five more where G caps it at 600 s. It is the same mechanism as
  finding 1, a rule that allows on one kept line while the rule that refuses needs all of them. The plan for finding 1
  should say whether it covers this place too, and the plan's sentence about 32 m should be corrected.

### 4. The judge `stay` of the older filters looks at one run at a time (note; seen running, a hand-made ride)

- File: `supabase/harness/older_predicates.py`, `Seen.stay` over `Seen.stretches`, which go run by run.
- Ride (`s3_predicates.py`): stored recording `g0190`. Today's filter makes two rides, to Sderot and from Sderot,
  1,700 s apart. Between them the recording has 287 off fixes, 9 ticks without a fix and 43 on fixes, all 43 in
  Sderot's zone, in two runs. A ride made by hand from both rides and those 43 fixes holds fixes in one zone 1,690 s
  apart, with no moving fix between. F5 rule 2 condemns that. `look` condemns nothing, because each run by itself
  holds less than 180 s in the zone.
- Why a note: no stored filter makes such a ride, since a leg stays inside one run. If an older filter did, a ride
  the database takes would be printed under "not condemned" and not counted as a failure. I did not send this ride
  to the database (the hand-made rows have no coordinates).

## Checked and found right

**The plan against SPEC.md** (read, not run):
- C. The server's parts are parts of the filter's ranges between two moving groups: every moving group of the filter
  lies inside one server row, since a server row does not end at an off fix or at a turn. A step between two fixes of a
  leg is in a group, a stand of at most 15 s, a step of a track stop of at most 15 s, a chain step, or it makes 8 m/s
  by P. So D above 15 with "slow for certain" refuses no output. F6 cannot cut inside a track stop, because the stop
  touches no zone, so "between two moving samples" holds for every stop that is in a ride.
- C, the sum of track stops. The server's stops are parts of the filter's, the sum starts again at the same samples,
  and one second for each earlier stop covers the floors.
- D. F5 rule 2 measures the same samples between the same groups. The part left out, chain from end to end, is the
  case where the filter has no rule 2 either.
- F. F8 places a tick at the share of the time along the step. The floors move the share by less than 1 / (D - 1).
  D - 1 is never 0 there: C2 asks rising offsets, so two gps samples with a sample between them are 2 s apart or more.
- G. As SPEC.md section 5, with the one added sentence about kept lines, which only makes it milder.

**The SQL against the plan** (read line by line, then run):
- Visible groups: speed exactly 8 counts, a row ends above 15 s, three samples, 60 m less `2e` for each stretch, a row
  with the first or last gps sample counts with any length, one sample included.
- Parts: before the first group, between groups, after the last, the whole ride without a group; never one sample.
- The chain from both ends: the outer sample is the right one in each direction, a row without speeds is cut back to
  its longest part that is not slow, a step with a speed ends the row.
- The row test `app.steps_slow`: equal to a brute force over every part, with steps of length 0, turns and a second line.
- Track stop: between two moving samples, every step at most 15 s, one line kept by all gps samples, no zone shrunk by
  `e` on the stretch, the sum with its restart and the `+ n`.
- The gap rule, with the ride's outer interpolated sample as neighbour, and on a ride without a gps sample.
- D: the span of the samples held by one place inside one part; a part holds both its ends.
- F: one pair of lines of x and y for all samples between, one line of the sample for both measures.
- G: any source, the longest pair, both samples outside every zone on every kept line, offsets from first to last.
- Missing values: a null config value, a step without a path and a sample without a line refuse, none of them passes.
  `good`, `bad_c`, `bad_d` and `bad_f` cannot be null. Nothing in `leg_recheck` or `slow_stretch_s` catches an error.

**Run:**
- `fuzz.py`, seeds 3 and 5: 990 random rides, database against my version, 0 differences in the names of the failing
  rules and in the seconds of the longest slow stretch. 278 passed, the rest were refused by C, D, F, G and their
  combinations (C alone 386, F alone 54, D alone 22, G alone 2).
- `s1_rides.py`: the six rides of findings 1 and 2, database and my version equal.
- Boundaries that the random rides hold: a value exactly at a limit (8 m/s, 15 s, 3 m from a zone end, the F
  tolerance), a missing speed, a ride of one or two samples, a ride without a gps sample, a row cut by a gap. Two
  samples with one time never reach these rules: C2 refuses them first (read in `finish_check`, not run).

**Geometry relations (part of S2, run):**
- `geocheck.py`: `app.track_step` equals my own shortest path, built from `app.track` and `app.junctions` only, on 1,500
  random pairs of positions for each of the three versions, a quarter of them exactly on a node. Largest difference
  5e-10 m, no pair without a path. Node counts 57, 58, 58 as the plan says.
- `zones.py`: the zones of `app.station_lines` equal the phone bundle's `on` entries in all three versions (74, 76, 76
  entries), the three carried zones of versions 2 and 3 included. Largest difference 1.5e-11 m.
- A ride on an older version: `finish_check` reads `geom_version` from the ride and every rule uses that version's
  track, zones and node table. All three versions are in `accepted_geom_versions` and have their relations
  (`track_node_dist` 3,249, 3,364, 3,364 rows; `station_near` one row each). Read and counted, no such ride was sent.

**The finish and its answer (S2, read and run):**
- `app.finish_check`: the order is C2, the ends, the legs, C7. `leg_recheck` must return `'{}'` and `slow_stretch_s` a
  number at most the config value. `rpc.finish_ride` rejects on any check name and reads the stations only when there
  is none. Its one exception handler is around the update of the content hash and catches `unique_violation` only.
- `app.reject_ride` deletes the ride with its chunks and samples, leaves a stub with the ride id, the check name and
  an hour, raises the `rejected` counter and answers `{"status": "invalid", "check": ...}` with http 422. `app.resp`
  adds nothing but the status and what it is given. The stub's check name is `not null` and limited to the six names
  of the schema, C7 included, so a later finish of the same ride gets the same answer.
- `s2_finish.py`, geometry 2026-12-20.1, through `rpc.ingest_chunk` and `rpc.finish_ride`, every body tested against
  `schema/v1/response.schema.json` with a JSON Schema validator, the http code against the schema's text: a train
  ride is accepted (200, `release_not_before`), 301 s on a platform on the way is refused with C3, 11 minutes at
  1 m/s with a speed field of 9 with C7, 590 s of the same is accepted. A refused ride leaves no row in `app.rides`,
  `app.samples` or `app.ride_chunks`. A second finish gives the same answer each time. The answer to the phone holds
  the status and the check name, nothing of the ride. The key `files` beside `http` and `body` is for the ingest
  function, which sends `http` and `body` only, and `files` in a header when a test hook is on (read in
  `coordinator.ts`, not run).
- `s2_version.py`: the same samples with three headers. With 2026-12-20.1 the ride is accepted from Tel Aviv
  University to HaHagana. With 2026-12-20.2 and 2026-12-20.3 it is refused with C3, because the carried zone on
  `ayalon` holds its first samples. So the finish reads the track and zones of the ride's own version.
- The contract: INTERFACE.md lists C7 among the checks of a 422 and names C3 for C, D and F and C7 for G. The Android
  enum `FailedCheck` has C7. No iOS source names a check; I did not read how the iOS upload treats a 422.

**Can a ride be accepted when a rule did not run? (S2, `s2_paths.py`, run)** No path found.
- A null or empty array of positions: no station pair, `leg_recheck` answers C, D and F. `slow_stretch_s` answers 0
  there, which would pass G by itself, but C3 has refused before. One, two or three samples of a train: no pair.
- Through the RPCs: one sample is refused with C2 (the test for rising offsets has no row to compare and counts that
  as failed), two samples with C3. `finish_check` of an unknown ride answers C2.
- Faults planted after the chunks were stored, a train ride that is accepted without them: `leg_recheck` answering
  null or an array with a null gives C3; `slow_stretch_s` answering null gives C7; `ride_positions` answering null or
  an empty array gives C3; `track_step` answering null (no path) gives C3; no zones for the version gives C3.
- An error: `track_step` raising makes the finish raise. The transaction is undone and the ride stays open, with no
  answer stored. A config without `c7_max_slow_stretch_s`, `position_tol_m` or `f4_min_speed_mps` makes
  `app.require_config` raise at the start of the finish, the same way.
- Without the node distances of the version the train ride is still accepted. That is right: it stays on one line
  and needs no node. A step over a junction would have no path and refuse.

**The judges (S3, run without a database):**
- O1, the reason "within the position slack" (`o1_stored.py`, `o1_honest.py`). The doubt was that the model at
  `position_tol_m` 0 refuses many honest rides, so that the reason would excuse a ride for something that has nothing
  to do with its stay. It does not: of the 690 stored expected rides, rounded as an upload rounds, the model at 0
  refuses none of the 511 on real geometry and 3 of the 179 synthetic ones (`e-f4-advance_60m-under`,
  `e-f5-station_step_meeting_point-at` by C, `e-f6-overshoot_end_300m-under` by H; each is built to lie on a limit).
  At 1 m and 2 m it refuses none. 14 random honest rides of the generator: none at 0, 1 or 2.
- `older_filters.judge` on made-up answers (`s3_judge_prefix.py`), nine cases, all as they should be: a condemned
  ride that is taken or quarantined is a failure; a listed ride passes only with exactly its listed fault, only under
  the two filters that list it and only when accepted; a slow end passes only when the ride is accepted.
- `ingest_gen/slow_end.py` (`s3_slow_end.py`), ten cases: 15 s of interpolated samples beside a fast gps sample at
  either end give the seconds; 16 s, a gps or extrapolated sample among them, a slow fix, a fix without a speed, an
  interpolated fix, a stretch in the middle and a stretch with a hole give none.
- `older_predicates.look` (`s3_predicates.py`), every seventh stored case of real geometry: none of 80 rides of
  today's filter is condemned. Of 11 rides joined by hand over a break at a station, 9 are condemned (`stay` in all 9,
  `slow into a zone` too in 5). One of the other two is right, a break of 140 s. The last is finding 4.
- Read: `recheck_checks.py`, `recheck_cases.py`, `older_filters.py`, `older_predicates.py`, `slow_end.py`. In
  `run_prefix` a run without any condemned ride counts as a failure, and a ride that is not condemned fails only on
  an answer that is neither accepted, quarantined nor a hard refusal.

## Not checked

- S2: an error raised inside a rule was made at `track_step` only. The ingest function's answer to a finish that
  raises was read, not run: `rpc.ts` turns an RPC error into `unavailable` with a retry after 300 s. How the iOS
  upload treats a 422 was not read.
- S2, the scan: the bundle lines were walked in steps of 0.2 m and each point rounded to 5 decimals. A cell that a
  line only clips at a corner can be missing. A line that comes near itself is kept once, as the server does.
- S2: finding 3 at ticks other than 5 s. Ticket 0040 settles that there is no minimum spacing; with a tick every
  second two kept positions 2 m apart are enough for rule C, and I did not count those places apart from the totals.
- **S3, open: no fault was planted in the database under a judge.** I did not run `run_model_cases.py` with the
  kinds `honest`, `recheck` and `broken` or `run_privacy_fixtures.py` in the mode `prefix` against a database with a
  weakened rule. The mutant runs of the unit do that; I did not read their results. The machine's load stood at 40
  and the heavy lock was taken the whole time.
- **O1, the planted fault** was not made: a ride that should be stopped, given to `why_it_passes`. The measurement
  above says that an unrelated refusal at 0 is rare, not that the reason is tied to the stay of the ride.
- **O2, read only:** `RecheckReport._rounding` clears every problem of a case when the database's answer is one of
  `near` and the model on the full track gives it. A second difference in the same case, in a field other than the
  check and the stations, would go with it. It can hide only a fault that shows on rounding rides alone, at most 2
  percent of the rides. Not run. `twin.py` was read once by the first reviewer and not tested.
- O1 on the stored rides used the bundle each case names, the synthetic ones included, not only the latest geometry.
- The model itself (`ingest_ref/recheck_legs.py`, `recheck_track.py`) and how it places samples on the phone bundle.
- Rules A, B, E, H, migration 300400 and the two accepted limits: the other reviewer's half.
- The lock `/tmp/rm-heavy.lock` was held by the mutant runs the whole time. The 990 random rides ran without it, in two
  runs of 2 and 9 seconds on my own database, one connection.
