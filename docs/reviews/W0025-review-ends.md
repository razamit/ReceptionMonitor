# W0025 full review, half one: the ends, the finish cost, the two limits

Reviewer: Fable 5.2 (high), fresh, 2026-12-24. Branch `review-w0025-ends`, on top of 1f9cbbc.
Scope: rules A, B, E, H and the text they rest on; migration 20261223300400; the two accepted limits.
The other half (rules C, D, F, G and the harness) is another reviewer's.

**State: not finished.** The context guard stopped this run. Stopping point S1 is reached (the rules read
against SPEC.md and the plan). S2 is read and concluded but not run. S3 is partly run. The lists "Not
checked" below say exactly what is missing. No verdict on the merge can be given from this half yet.

**So far:** no blocker, one should-fix (finding 1), four notes.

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
extrapolated samples only, so a broken filter of ours does not publish a real place this way.

### 4. Note: the samples of a run are not tested against other zones

`app.in_other_zone` is dropped (ends, line 303). Rule A3 tests the shortest path from F to U, and A4 only
that the distance to U does not grow. A run sample on another branch that also comes nearer U would pass
both. Concluded from the text, not run; I did not check whether today's network has such a branch within
the reach of F7.

### 5. Note: a stray fact for the record of S2

The new `idx` in `rpc.finish_ride` (finish cost, lines 117 to 119) equals the old row number only because
`app.store_chunk` writes `ride_chunks.sample_count` and the rows with `pos` 0 to count - 1 in one call
(20261222100900, lines 316 to 328), and the finish has checked that chunks 0 to n - 1 are all there and no
other. Nothing in the tables enforces it. A later change that stores samples another way must keep it.
Seen in the code, not run.

## What I checked and found right

**S1, by reading the text of the plan, SPEC.md F5 to F8 and the SQL. No ride of my own was run for A, B, E
or H.**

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

**S2, by reading only.** The three functions against 20261222100200 (lines 104 to 115), 20261222100400
(lines 32 to 60) and 20261222100900 (lines 432 to 532):
- `rpc.finish_ride`: one statement differs, the `idx` update (see note 5). Every answer, the lock, the
  `for update`, the early return of a repeated finish and the order of the steps are the same text.
- `app.snap_ride`: each row now reads `track_nearest` from its own place. `track_nearest` has out
  parameters and returns one row also when it finds nothing, so a sample without a track gets nulls in
  both versions.
- `app.track_nearest`: the same query, the point made once.

## Not checked

- **S1**: no ride of my own at the limits of A, B, E or H; the `hold` formula by numbers; `near_stations`'
  rough look against the data; geometry versions .1 and .2; the model's files `recheck_ends.py` and
  `recheck_track.py` (not read); findings 3 and 4 against the real network.
- **S2**: nothing was run. Missing: the old and the new functions on the same rides in two transactions
  (answers, `idx`, `line_id`, `track_km`, `segment_id`), two finishes at once, a repeated finish, the
  kinds `sequences` and `concurrency` with a fresh seed, RLS on the tables the three functions touch.
- **S3, limit 2 (the slow end)**: only the zone edge rides above. Not run: 15 and 16 s at each end, a tail
  that leads back along the track, a tail behind a last gps sample without a speed, a ride with one gps
  sample, a ride with a run at one end and a slow end at the other.
- **S3, limit 1**: one fresh seed of 120 rides. Not tried: rides built by hand against the twin, the
  judge's code (`recheck_checks.py`), `prefix`.
- `supabase test db` and the stored fixtures were not run by me.
