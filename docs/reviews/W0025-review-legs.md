# W0025 full review, half two: rules C, D, F, G, the finish, the geometry relations, the judges

Reviewer: Fable 5.2 (high), a fresh helper. Branch `review-w0025-legs`, from 1f9cbbc. Written 2026-12-24.

**State: not finished.** The context guard stopped the run after stopping point S1. S1 is done. S2 is done in part
(the geometry relations and a reading of `finish_check`). S3 is read in part and nothing of it was run. The lists at the
end say exactly what was run, what was only read and what is open.

**Verdict so far.** No blocker and no should-fix finding in rules C, D, F and G. The SQL of `app.leg_recheck` and
`app.slow_stretch_s` does what section 1 of the plan says on every ride I sent it, and the plan's rules follow from
SPEC.md F5, F8 and section 5. No verdict on the whole unit: the answer to the phone and the harness judges are not
reviewed yet, and one doubt about a judge (open point O1 below) is not tested.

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

**`finish_check` (part of S2, read only):** the order is C2, the ends, the legs, C7. `leg_recheck` must return `'{}'`
and `slow_stretch_s` a number at most the config value; a null from either refuses. `rpc.finish_ride` rejects on any
check name and reads the stations only when there is none.

## Not checked

- **S2, open:** what a refused ride gets back, against `schema/v1/response.schema.json` and the contract
  (`app.reject_ride` and `app.resp` were not read); whether the answer gives away more than the check name; a ride sent
  through `rpc.finish_ride` on an older geometry version; an error raised inside a rule.
- **S2, open:** how far apart two kept positions of one sample can be by track outside the station zones. C and G
  take the longest pair, so a rider who stands where a sample keeps two lines gets that distance as the length of every
  step. The plan says at most 32 m outside zones. At 34 m a stand with 5 s ticks would never be slow for certain. I did
  not scan this.
- **S3, open:** `older_filters.py` and `older_predicates.py` were not read. `recheck_checks.py`, `twin.py` and
  `slow_end.py` were read once, and no fault was planted in any judge.
- **O1, a doubt to test first in S3:** the judge of `broken` accepts the reason "within the position slack" when the
  model refuses the ride with `position_tol_m` 0, by any rule. If the model at 0 also refuses many honest rides, for
  reasons that have nothing to do with the stay, this reason waves through rides it should stop. Test: run
  `refused_by(g, samples, cfg, position_tol_m=0)` over the stored expected rides and count the refusals.
- **O2, read only:** `RecheckReport._rounding` clears every problem of a case when the answer counts as rounding, the
  differences in the other fields of the state too.
- The model itself (`ingest_ref/recheck_legs.py`, `recheck_track.py`) and how it places samples on the phone bundle.
- Rules A, B, E, H, migration 300400 and the two accepted limits: the other reviewer's half.
- The lock `/tmp/rm-heavy.lock` was held by the mutant runs the whole time. The 990 random rides ran without it, in two
  runs of 2 and 9 seconds on my own database, one connection.
