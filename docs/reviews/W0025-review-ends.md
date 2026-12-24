# W0025 full review, half one: the ends, the finish cost, the two limits

Reviewer: Fable 5.2 (high), fresh, 2026-12-24. Branch `review-w0025-ends`, on top of 1f9cbbc.
Scope: rules A, B, E, H and the text they rest on; migration 20261223300400; the two accepted limits.
The other half (rules C, D, F, G and the harness) is another reviewer's.

**State: S1, S2 and S3 are done, by two runs of the reviewer (the first stopped at its context limit after S1).**
Two harness kinds of S2 (`sequences`, `concurrency`) ran later, collected by the conductor; the last section has
their result. The lists "Not checked" say what is missing.

**Verdict for this half: no blocker.** Rules A, B, E and H and migration 20261223300400 do what the plan
says, and every limit I tried by running sits where the plan puts it. Two should-fix findings: 1 (the zone
edge, accepted by the conductor, the fix waits for the other half) and 6 (a slow end is one gps step wider
than the text the owner accepted). Notes 2 to 5 and 7 need no change of the code.

## Findings

### 1. Should fix: a stand at the edge of a station zone has no hard limit

- **Where.** `supabase/migrations/20261223300300_w0025_recheck_legs.sql`: line 154 and 161 (a step is
  "in one station" on the zone grown by `e`), line 242 (such a step is good for rule C), lines 288 to 297
  (rule D counts only samples in the zone shrunk by `e`, `held`), line 349 (rule G takes the zone as it is,
  and a sample inside it is not counted). The plan says the same: section 1 "Zones" (lines 88 and 89),
  C.1 (line 207), D (line 243), G (line 274). The model follows the plan, so the comparison shows 0
  differences here.
- **What happens.** A gps sample that lies from the zone's edge to 3 m inside it is in the station for
  rule C (any pace is a train standing at a station), not in the station for rule D (the 180 s do not
  count), and inside a zone for rule G (C7 does not count). No hard rule limits a stay there. From 3 m
  before the edge to the edge only C7 counts, so 600 s pass there and not the filter's 480.
- **The rides, seen run** (`docs/reviews/W0025-review-tests/ends/zone_edge.sql`, geometry 2026-12-20.3,
  coast line, Caesarea's zone starts at 73532 m; a fix every 5 s, speed 0 as a phone at rest sends it):

  | Ride | Answer |
  |---|---|
  | train, stand of 3,000 s at 73537 (5 m inside), train | rule D refuses |
  | the same at 73533 (1 m inside), with speed 0 or without a speed | ends, C, D, F pass, C7 counts 0 s |
  | the same at 73530 (2 m before the zone) | C, D, F pass, C7 counts 2,995 s and refuses |
  | through `rpc.finish_ride`: stand of 1,150 s at 73533 | **200 accepted** |
  | stand of 3,000 s at 73533 | 200 quarantined, by C4 alone (a stop above 1,200 s) |
  | 3,000 s going to and fro between 73530.3 and 73533.7, every 5 s | **200 accepted** |
  | end of the ride: 1,150 s of gps samples 1 m inside the zone of Hadera West | **200 accepted** |
  | start of the ride: the same in the zone of Binyamina | **200 accepted** |
  | end of the ride: 175 s of gps samples 8 m inside the zone of Hadera West | **200 accepted** |

- **What is published wrongly.** A stay of 1,150 s at a real place beside a station zone's edge, from an
  app with a broken or old filter, with a sample every 5 s and true speeds. With places that move 3.4 m
  between samples, C4 does not stop it either, and 3,000 s were accepted. At the two ends of the ride the
  same holds for gps samples, and up to 10 m inside the end station's zone a stay of 180 s passes too
  (rule H rules a station out only by a sample 10 m inside).
- **Why it is wider than the two accepted limits.** Limit 1 says of the position slack: one ride of 1,000,
  and stands only "with a sample every second and places that go to and fro" (ticket 0040), and adds that
  both apps tick every 5 s. This stand needs neither. Limit 2 says that at an end only interpolated samples
  of at most 15 s, with no gps sample among them, may be slower than a train. Here gps samples are, for
  1,150 s. The unchanged filter publishes none of these rides: a fix placed inside the zone for more than
  180 s splits the leg (F5 rule 2), and one placed outside it is a track stop of at most 480 s (concluded
  from SPEC.md, no recording was built).
- **How likely.** It needs a stay whose place on the track falls into a window of 3 m (no limit) or 6 m
  (600 s), at one of the two edges of a zone, and a phone that reports nearly the same place the whole
  time. That is rare, and it is why this is not a blocker. It is still a real stay of a real person, and it
  comes from our own apps, not from a crafted client.
- **A direction, not a fix.** An honest stand whose samples touch the grown zone lasts at most 480 s (track
  stop) or 180 s (in the zone). A count of the samples that touch the grown zone, with the larger limit,
  would refuse no output. The other reviewer has rules C, D and G; this finding should be read together
  with that half.

### 6. Should fix or state: a slow end can hold one gps sample at rest and last 30 s

- **Where.** `supabase/migrations/20261223300300_w0025_recheck_legs.sql`, lines 242 to 244: a step is good
  when it is F7 chain from the ride's start and its start-side sample has a speed (the mirror image at the
  end). The plan says the same (C.1, "F7 chain", and "the mirror image counts at the start"). The chain is
  counted from one end of the ride as far as it goes, so in a ride whose gps samples all have train speed
  and lie at most 15 s apart it reaches the other end, and the step into a last gps sample that is not
  moving counts as chain. Nothing asks for its length. Behind that sample the 15 s of limit 2 follow.
- **The rides, seen run** (`docs/reviews/W0025-review-tests/ends/slow_end.sql`, Binyamina to Hadera West,
  a gps sample every 5 s at 30 m/s, the last one at 81050 m):

  | Ride | Answer |
  |---|---|
  | train; 15 s later a gps sample at the same place with speed 0; then 15 s of interpolated samples there | **200 accepted**, C7 counts 30 s |
  | the same, the gps sample without a speed | rules pass |
  | the same, the gps sample 16 s later | rule C refuses |
  | two gps samples at rest, 15 s apart, then the tail | rule C refuses |
  | the same slow end after a stop of 60 s at Caesarea on the way | 422 C3 (the chain from the start ends at the stop) |
  | a gps sample at rest at each end, with a tail at each end | 422 C3 (neither chain reaches the other end) |

- **Why it is wider than limit 2.** The text the owner accepted says: interpolated samples of at most 15 s
  at an end, with no gps sample among them. Here the end shows 30 s that are slower than a train, and a real
  gps fix at rest lies among them. It works at one end only, and only in a ride with no slow gps sample
  elsewhere, which is a ride between two neighbouring stations.
- **Who makes it.** Not the unchanged filter: a leg ends at its last moving fix (SPEC.md F5 step 3; read,
  no recording built). An outdated or broken filter that keeps one fix behind the last moving one does.
  That fix comes at most 15 s after a fix at 8 m/s or more, so on a train the rider is still aboard. In a
  car beside the track (limit 1) it can be the place where the car stopped.
- **A direction, not a fix.** Either the text of limit 2 says "one gps step of at most 15 s and then 15 s
  of interpolated samples", or the chain from one end stops counting as good at the last moving group of
  the ride, so that the step into a last sample at rest is tested by position. I did not measure whether
  the second refuses an honest ride. Rule C is the other reviewer's half; read this with it.

### 2. Note: "exactly the same ride" is "every place within 2 m"

`tools/ingest_ref/ingest_gen/twin.py`, `SAME_M = 2.0`. The judge calls the twin's ride the same when
stations, sample count, offsets, sources, speeds and accuracy are equal and every place lies within 2 m.
Seen in my run of a fresh seed: 0.94 m for one ride. The report of S7c-2 says 0.95 and 1.11 m. The
argument holds (the server cannot use a metre it rounds away), but the sentence the owner accepted said
"exactly the same ride". Seen in the code and in the run.

### 3. Note: rule A5 gains metres where a sample keeps two lines

`20261223300200_w0025_recheck_ends.sql`, lines 115 to 123, and the plan, A4 (lines 150 to 152). The metres
of a run step are the greatest distance of the inner sample to U less the least of the outer one. Where a
sample keeps two lines whose distances to U differ by x, a run that stands there gains x at every step.
The plan says two kept positions are up to 32 m apart by track outside one place. Concluded from the text,
not run, and I did not look for such a place within the reach of an underground station. A run holds
extrapolated samples only, so a broken filter of ours does not publish a real place this way. Checked against
today's network in the second run: no such place lies within the reach of a run (see "S3, notes 3 and 4").

### 4. Note: the samples of a run are not tested against other zones

`app.in_other_zone` is dropped (ends, line 303). Rule A3 tests the shortest path from F to U, and A4 only
that the distance to U does not grow. A run sample on another branch that also comes nearer U would pass
both. Concluded from the text, not run; Checked in the second run: today's network has no branch and no other zone
within the reach of a run (see "S3, notes 3 and 4").

### 5. Note: a stray fact for the record of S2

The new `idx` in `rpc.finish_ride` (finish cost, lines 117 to 119) equals the old row number only because
`app.store_chunk` writes `ride_chunks.sample_count` and the rows with `pos` 0 to count - 1 in one call
(20261222100900, lines 316 to 328), and the finish has checked that chunks 0 to n - 1 are all there and no
other. Nothing in the tables enforces it. A later change that stores samples another way must keep it.
Seen in the code, not run.

### 7. Note: where the limits of the slow end really sit

Seen run (`slow_end.sql`). None of it is wider than limit 2, but the numbers differ from a plain "15 s":
- A tail of 16 s passes with 114.1 m and fails with 113.9 m (7.1 m/s): the gap rule takes 6 m of slack
  and one second. As a phone uploads it, 113.9 m passes too, because places are rounded to 5 decimals.
- A tail may lead back along the track (60 m back in 15 s: accepted). It still has to end within 306 m of
  a station, so 300 m back is refused by rule H.
- A tail may end up to 9.9 m inside the zone of the end station (11 m: refused by H).
- The samples of a tail must lie evenly between the last gps sample and the last sample, within 6 m and
  one step's length (rule F). 20 m off is refused.
- A tail can also be fast: 900 m in 15 s to within 306 m of the zone passes, so the last gps sample of a
  ride can lie 1.2 km before its end station. That shows no slow time.

## What I checked and found right

**S1, by reading the text of the plan, SPEC.md F5 to F8 and the SQL. The rides of my own for A, B, E and H
are further down.**

- *A0* (ends, lines 268 to 276): one row of extrapolated samples at each end, beside a gps sample; a
  sample without a time or a line refuses. Follows from F9 and F7.
- *A1 and span* (ends, lines 65 to 71): underground after merging, 1,200 + 1 s. The 300 m are rule H's.
- *A2* (lines 89 to 95): length and open metres of the same shortest path, both with `2e`, NULL refuses.
- *A3* (lines 96 to 105): every stretch of the path and F's own position against the zones of other
  places, shrunk by `e`.
- *A4 and A5* (lines 109 to 137): as the plan says, one stretch, `hold` as in the plan. I derived `hold`
  from SPEC.md F7 step 6: with `a` = 0.5 a run shorter than `v^2` stands at F for
  `(sqrt(d / v) - sqrt(v))^2` seconds, largest at the largest v. Not checked by numbers.
- *Pairs* (lines 81 to 142): a place passes only when one pair of F's position and a track point passes
  all of A2 to A5.
- *E* (lines 72 to 79): the stations near the target after merging, gps samples only, zone shrunk by `e`,
  every kept line. No output fails it: the ride's gps samples are on fixes of the leg. The plan's own
  limit (a ride that starts at the near station) holds: from Paatei Modiin's zone to Modiin Center's is
  4.03 km, under C4's 5 km.
- *B* (lines 149 to 248): the walk from F inward, the reset of the count at a sample without a speed, the
  stretches of the fast row, the row of steps without a speed tested when a sample with a speed or the end
  of the gps samples comes, the 15 s to the next gps sample, and the 15 s to the ride's other end when no
  group is reached. I followed SPEC.md F7 step 1 and F6 step 1 for "why no output fails" and found no
  honest case that fails.
- *H* (lines 283 to 298): the candidates at each end, ruled out by a sample 10 m inside on every kept
  line, the least sum, then the ids byte by byte.
- *`app.steps_slow`* (positions, lines 99 to 154): I walked the three sums by hand for a new stretch, a
  step without length between two directions, a junction step and a missing value. It does what the plan
  says.
- *`app.position_step`, `app.near_stations`, `app.in_station_zone`, `app.station_places`,
  `app.place_lines`*: read, in line with the plan. The 1,000 m of the rough look in `near_stations` were
  not checked against the data.
- *`app.track_step` and `app.track_path`* (relations): both take the nodes next to a position in the same
  way, so the path is one of the shortest.

**Seen run.**

- *Samples with two lines in a station zone.* 90,222 points in the zones of 2026-12-20.3 (every 2 m, on
  the line and 5 m to either side, rounded to 5 decimals): 158 keep more than one line; 21 have a kept
  line outside the zone shrunk by `e`, in nine places, each a row of at most 5 points (10 m), the first of
  them 3.5 m from a line end or a zone edge where I looked (I did not look at each). So I found no platform
  where rules D and H are blind. One version only.
- *`broken` with a fresh seed.* `run_model_cases.py broken --count 120 --seed 9311 --shards 4`: 120 of 120
  equal to the model, 0 by rounding; 82 C3, 32 accepted, 6 quarantined. 4 rides pass with more than 180 s
  off the train (539, 705, 770 and 1,704 s), all four with another recording. That is in line with limit 1.
  The run took 3 min 12 s under the lock.
- *The catalog after 300400.* `rpc.finish_ride`: security definer, `search_path` empty, execute for
  postgres and service_role only. `app.snap_ride` and `app.track_nearest`: `search_path` empty, closed to
  all but postgres, volatile and stable as before.

**S2, migration 20261223300400 against the functions it replaces. Read and run.**

By reading, against 20261222100200 (line 104), 20261222100400 (line 32) and 20261222100900 (line 432):
- `rpc.finish_ride`: one statement differs, the `idx` update (see note 5). Every answer, the lock, the
  `for update`, the early return of a repeated finish and the order of the steps are the same text.
- `app.snap_ride`: each row now reads `track_nearest` from its own place. `track_nearest` has out
  parameters and returns one row also when it finds nothing, so a sample without a track gets nulls in
  both versions.
- `app.track_nearest`: the same query, the point made once.

By running (`docs/reviews/W0025-review-tests/ends/s2_old_new.py` and `s2_finish_twice.py`):
- *Old against new.* 30 rides of the kept file of `broken`, seed 9311 (the first 24 that pass C3 and the
  first 6 that fail it), through `rpc.ingest_chunk` and `rpc.finish_ride`: once with the functions as
  migrated, once with the three old bodies put back by `create or replace`. Compared per ride: every
  answer, `idx`, `line_id`, `track_km` and `segment_id` of every sample, the ride row (status, `line_ids`,
  content hash, reasons, stations, `finish_answer`), its segments, its events, the stubs and the counters.
  **30 of 30 the same**, 7,476 sample rows; 19 processed, 5 quarantined, 6 refused; 21 rides had more than
  one chunk, up to 4. After the run the three functions had the same text, owner settings and grants as
  before (md5 of `pg_get_functiondef`, `proacl`).
- *Three finishes at once, then a fourth.* The same 30 rides: every call before the finish, then the
  finish on three connections at the same moment, then once more alone. 30 of 30: the four answers are
  one answer, and the tables hold exactly what a single finish leaves (counters included, so nothing was
  counted twice).
- The speed of the two versions was not compared (the brief asks for no benchmark). 30 rides took 54 s
  new and 59 s old on this database.

**S3, rides of my own at the limits of A, B, E and H** (`ends_limits.sql`, exact positions, each ride
forwards and backwards, at other places than test 16 uses). Every limit sits where the plan puts it:
- *H*: first sample 306 m behind Binyamina's zone passes, 306.1 m fails; the same before Hadera West; a
  last sample 9.9 m inside the end zone passes, 10 m fails; a sample in the middle of the ride 10 m inside
  the start zone fails. A run into Modiin Center: 306 and 306.1 m, 9.9 and 10 m, the same.
- *A2*: F with 3,006 m of open track east of the airport (a1, 13948 m) passes, 3,006.1 m fails.
- *A4*: a run that steps back 6 m passes, 6.1 m fails.
- *A5*: a run that stands at F, 413 m before the track point of Modiin Center, passes with 28 s and fails
  with 29 s; 1,913 m before it, 6 s and 7 s. The plan's `hold` gives 26.4 s and 4.4 s, and 1.75 s more
  pass by the slack. A run at 8 m/s passes, at 7.5 m/s fails.
- *A1*: the same run towards Paatei Modiin (not underground) fails.
- *B*: F at 8 m/s passes, at 7.9 fails; F without a speed 15 s and 106 m behind the fix before passes,
  105.9 m fails; 16 s between F and the fix before fails; a fix at rest and then three fixes at 9 m/s over
  54 m pass, over 53.9 m fail; a fix at rest and two fast fixes fail.
- *E*: a first gps sample 2.9 m inside the zone of Paatei Modiin passes, 3 m fails; an interpolated
  sample 8 m inside does not count. `app.station_near` holds one pair in this version: Paatei Modiin near
  Modiin Center.

**S3, limit 2 by running** (`slow_end.sql`): 15 s standing at an end passes and 16 s fails, at the end, at
the start, at both ends in one ride (200 accepted), with a sample every second, and through the finish (422
C3 for 16 s at either end). A run next to an interpolated sample is refused in both orders (A0). A slow
start of 15 s at the airport and a run into Navon in one ride is accepted, as "each end by itself" says. A
ride with one gps sample and 15 s on each side passes C3 only at 79 m/s between two stations and is
quarantined by C4. A ride without any gps sample at train pace is accepted, also with two samples 330 s
apart; the plan says so ("No gps sample", SPEC.md F9), and at 7 m/s rules C and G refuse it.

**S3, notes 3 and 4 against the network of 2026-12-20.3.** Rule A2 leaves F these stretches: a1 7936 to
10554 m and 11413 to 13948 m (airport), a1 33893 m to the line's end (Navon), Modiin line 2515 m to its end
(Modiin Center). No track node lies in them (the nodes of a1 are at 0, 6814, 24391 and 54176 m), no other
station's zone, and of 17,925 points (every 5 m, on the line and 5 m to either side, rounded as uploaded)
none keeps two lines. So neither note has a place to happen today. Both come back with a new junction or a
second line within 20 km of an underground station.

## Not checked

- **S1**: `near_stations`' rough look of 1,000 m against the data; geometry versions .1 and .2; the model's
  files `recheck_ends.py` and `recheck_track.py` (not read); `hold` against SPEC.md F7 step 6 by a built
  recording (the SQL gives the plan's formula, see A5 above).
- **S2**: the other 90 rides of the kept file (the machine lock was held by another helper for more than
  half an hour, so I ran 30 rides without it, about a minute each way); RLS on the tables the three
  functions touch; a ride whose chunks arrive out of order was not built by hand (the kept rides send them
  in order).
- **S3, limit 2**: whether the unchanged filter can make the ride of finding 6 was concluded from SPEC.md,
  no recording was built. No ride with a tail on a second line or over a junction.
- **S3, limit 1**: one fresh seed of 120 rides by the first run. Not tried: rides built by hand against
  the twin, the judge's code (`recheck_checks.py`), `prefix`.
- **S3, the limits**: A3 and the span of 1,201 s only as test 16 has them; rule H's tie between two pairs;
  a sample that keeps two lines at an end.
- `supabase test db` and the stored fixtures were not run by me.

## The two harness kinds of S2 (written before they ran, result below)

`run_model_cases.py sequences --count 60 --seed 9312` and `concurrency --count 40 --seed 9312` are the only
part of this half that has no result. Another helper's run held the shared machine lock from before 11:40
until after 12:15, and it had three of its four parts still to go. The two kinds wait behind it in one
script, each under the lock, against the review's own database. Their answers go to two log files outside
the repository. Until someone reads them, S2 rests on the 30 rides above: old against new, and three
finishes at once. Whoever reads them adds the two result lines here.

**Result, added by the conductor** (2026-12-24, on this review's own database, functions as migrated):
`sequences --count 60 --seed 9312`: 60 of 60 cases pass (at 12:23). `concurrency --count 40 --seed 9312`: 40 of 40
cases pass (at 13:23).
