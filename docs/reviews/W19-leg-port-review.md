# Review of W19-leg-port: the leg rule, the F7 profile, geometry 2026-12-20.3 and the F6 station clip on iOS

Reviewer: fresh helper (Fable 5.2, high), 2026-12-24. Branch `port-legs-ios` at da62ccf, diff
`git diff main...HEAD -- ios`. Sources: `schema/privacy/SPEC.md` of this branch, decisions 30 and 34, the port
lists in `docs/reports/W04.md`, the author's report `docs/reports/W19-leg-port.md`, and the Android review
`docs/reviews/W11-leg-port-review.md` (branch `port-legs-android`) for where such ports go wrong.

Status: **S1, S2 and S3 done.** S1 was written by the first reviewer, S2 by a second fresh helper (Fable 5.2,
high) from the handoff, S3 by a third (Fable 5.2) on the branch at d6a335e, after the author's fix of S2-1 and
the merge of main.

No product code was changed. Scripts are in `docs/reviews/W19-leg-port-tests/`.

## Verdict

**Merge.** No blocker and no should-fix is open on this branch.

- The Swift filter equals SPEC.md and the model, by reading and on 360 recordings of the review's own (S1). The
  recorder change of ticket 0041 is sound and a stored recording cannot be refused for its length (S2).
- The one should-fix of this branch, S2-1, is fixed by tests only (e6dcf4b, 4245ea8), and the fix was checked
  in S3: the six tests are the review's six recordings with the model's rides, and the stored case 851 is
  written by the model. Since the S2 commit nothing under `ios/` changed but two test files.
- Today the filter never runs in the app (`consent: { false }` until W22), so nothing of this branch reaches a
  rider's data before W22. Ticket 0048 has to be decided before W22 opens that gate.

What stays open is outside this branch: the NI-4 span of SPEC.md and the model (ticket 0047) and three notes on
how the app runs the filter (ticket 0048).

### All findings

| No | Was | Severity | What | State |
|---|---|---|---|---|
| 1 | S2-1 | should-fix, tests of this branch | Nothing on iOS pinned that Sn moves inward after F7 named it, nor that the 300 m test is asked then. Failing input: `farFromTheZone` under mutants 2 and 3, which passed all 850 stored cases, the 360 recordings and every unit test | **Closed** (e6dcf4b `F7StationTests`, 4245ea8 stored case `e-stationclip-far-before-the-zone-arrive`, ticket 0046 done). Checked in S3 by reading and by the model's own check; the mutants were not run again by me |
| 2 | S1-5 | should-fix for SPEC.md and the model's NI-4, not for this branch | NI-4 does not hold where a departure stretch ends at the previous leg's arrival extension. Failing input: `w920322`, in the model exactly as in the port. Not a leak of a place: both versions hold only samples on the train | Open, ticket 0047 |
| 3 | S2-4 | note, app, before W22 | A trap inside the filter would end the app at every start for up to 7 days. No failing input is known | Open, ticket 0048 |
| 4 | S2-3 | note, app, not from this diff | A filter error is shown as "Too short, nothing to upload" and is final for the recording | Open, ticket 0048 |
| 5 | S2-5 | note, app, not from this diff | The geometry is made twice on the main thread at every process start (12 ms on Linux, no phone measured) | Open, ticket 0048 |
| 6 | S2-2 | note | The price of ticket 0041: a wake 4 to 5 s late costs the slot after it as well (row K) | Open, nothing owed |
| 7 | S1-2 | note, not from this diff | `RideWriter.round` rounds a half away from zero, the model to even. Inside the pass rule, no rule reads the value | Open, nothing owed, no ticket |
| 8 | S1-3 | note, not from this diff | `TickClassifier.check` accepts a `fix_t_ms` or `wall_ms_at_t0` that is not a whole number. The app's adapter stores whole milliseconds | Open, nothing owed, no ticket |
| 9 | S1-4 | note | F7 step 2: the model adds every underground station to the graph, the port only the one it asks for. No result changes on any geometry so far | Open, nothing owed, no ticket |
| 10 | S1-1 | note | Nothing to fix in the filter for S1 | Nothing to close |

## S1. The Swift filter against SPEC.md

### Verdict on S1

**No difference from SPEC.md found, by reading or by run.** Nothing in the filter's product code must change
for S1. On 360 whole recordings of my own the Swift filter gives the model's
result every time. One of them fails NI-4, in the model exactly as in the port: a gap in SPEC.md's NI-4 span,
not a port mistake (S1-5).

### What was read, line by line

Every file under `ios/ReceptionCore/Sources/ReceptionPrivacy/Rules`, `Geometry` and `Output/RideWriter.swift`,
`PrivacyFilter.swift` and `Input/FilterParams.swift`, in their state at da62ccf, against the text of SPEC.md and
against the model (`tools/privacy_ref/privacy_ref/legs.py`, `ends.py`, `geo.py`, `classify.py`, `model.py`).

| Rule | Swift | What was compared | Result |
|---|---|---|---|
| F8a | `RunBuilder.place` | nearest track unless the previous line is less than 15 m farther; a new run has no previous line; the order of the F3 tests | equal |
| Progress P | `ProgressCounter`, `JunctionSigns` | visits of 0 m counted, the sign per junction at the latitude of `a_m` on line a for both ways, the later entry of a junction listed twice, the three turn-off tests on line positions, the time of the whole step | equal |
| F4 | `LegBuilder.groups` | slow fix closes, off fix or more than 15,000 ms starts anew, the turning fix in both candidates, direction from the first non zero change | equal |
| F5 rule 1 | `LegBuilder.reversal` | strict `>` keeps the earliest of the farthest fixes, the tick before a fix of H only, then never before G's last fix | equal |
| F5 rule 2 | `LegBuilder.stationStop` | stations in the order met (an array, no dictionary), whole milliseconds in `Int64`, `2 * t_ms` against `t(s1) + t(s2)`, `min(by:)` keeps the earliest of equals | equal |
| F5 step 3 | `TrainStretchCutter` | same group first, then train steps (they add nothing to the sum), then the track stop: sum with the pair, reset at any fix in a zone from a to b and after a cut, direction of the last group of a and the first of b, every tick F1 accepts is an on fix, on a's line, `nearest.d` against `min(20 + acc, 40)`, zones on that line with ends | equal |
| F5 drop | `LegBuilder.makeLeg` | no moving fix or less than 2,000 m is `no_progress`, then `no_peak` | equal |
| F7 | `UndergroundExtender` | outer stretch only, the group of G, chain inside the split range, gap, off fix and speed of each chain fix (reported or derived), heading `o(F) * d`, every `on` entry of every underground station (carried ones too), the nearer station and bundle order on a tie, near stations over the leg's fixes and the chain, the stretch and the previous leg's last extension tick, the mean as a plain sum in tick order, profile or fit, `tau <= D`, the profile by the time left with the 0 | equal |
| F8 | `LegPlacer` | fraction of the stored step by `t_ms`, extension ticks at their profile position | equal |
| F6 | `StationClipper.clip`, `touchedByF7` | interpolated ticks never name a station, `a` and `b` over every placed tick, F7 only names S1 or Sn when none of its ticks lies in the station and the outermost is within 300 m, the 300 m loop also after F7 named the station, S1 = Sn | equal to the amended model (`ends.py`, `clip`) |
| F10 | `RideWriter.write` | more than 3,600 first, then fewer than 60, then less than 5,000 m | equal |
| Track graph | `TrackGraph.path`, `Step` | nodes, edge lengths, settling by distance, then line, then chainage, only a shorter path replaces, the heading filter at the start node, no path of no length with a heading, the length from node to node | equal |
| Same place | `TrackGeometry.samePlace` | first listed id that the bundle has, place of the earliest member, zones of all members in bundle order, underground when a member is | equal |

The Swift traps the brief names, each looked for in these files:

- **Integer division.** One place: `Int((ticks[p.tick].tMs - t0) / 1000)` in `RideWriter`, on `Int64` and never
  negative, so it is the floor F9 asks for. Every other time is turned into a `Double` before it is divided
  (`Double(b.tMs - a.tMs) / 1000`), as the model does with whole numbers.
- **`rounded()` on .5.** Only in `RideWriter.round` (the output's `lat`, `lon`, `m` and the lateral values) and in
  the nearest rank (`rounded(.up)`, the same expression as the model's `ceil`). No rule reads a rounded value.
  See note S1-2.
- **Sums in another order.** P, the path length, the tunnel lengths and the F7 mean are each one running sum in
  the order SPEC.md names. `Step.length` of a path is Dijkstra's own sum, not the sum of the stretches.
- **Sorting that is not stable.** Every `sorted` sorts values that cannot be equal (tick numbers, fix indices,
  chainages of distinct nodes) or plain doubles whose order among equals does not matter (the lateral values).
- **Dictionary order.** `byLine` in `TrackGraph.path` is walked in dictionary order, but it only fills the edge
  list of each node from its own line, and a relaxation replaces a path only by a shorter one, so the order
  cannot be seen. Every other dictionary and set is read by key or sorted first.
- **Optional speeds.** A speed below 0 or absent becomes `nil` once, in `TickClassifier.check`. F4, F5 and the
  peak read `speedOrZero`; F7's chain reads `speed ?? derived`; the output sends `speed` only when it is there.
- **A range with its ends the wrong way round** (a crash in Swift, not an error result): every `a...b` and
  `a..<b` in the rules has `a <= b` by construction (groups in run order, splits rising, `a + 1 < n` and
  `b - 1 > a` tested before the slices in `clip`). Reasoned, and no crash in the runs below.

### Whole recordings of my own

`gen_w19.py` (this review's own generator, not the model's): a vehicle on one of ten routes of the real bundle
with its own motion (acceleration, stops, stays), ticks every 5 s with jitter up to 0.9 s, fixes off the
centerline, old and repeated fixes, no fix deep in tunnels, and per family:

| Family | Cases | What it draws |
|---|---|---|
| `f7-airport` | 60 | to, from and through Ben Gurion Airport with no fix for the last 300 to 3,300 m: Stop early, Stop on arrival, a stand, a walk off, the rider seen again, ticks missed before the stop; Start late, a walk in, ticks missed after the start |
| `f7-navon` | 30 | the same to and from Jerusalem Navon through the tunnels |
| `f7-modiin` | 30 | the same to and from Modiin Center past Paatei Modiin |
| `turn-terminus` | 60 | a turn at Nahariya, Beer Sheva Center, Beit Shean, Karmiel, Navon or Modiin Center: a stand of 0 to 1,500 s, a run on to the line's end, fixes 30 to 400 m past the end, no fix or no tick around the turn, then in 4 of 10 a home of 300 or 1,800 s in the zone of the last station |
| `turn-mid` | 30 | a turn at a station on the way or on open track, with and without a crawl |
| `track-stop` | 60 | 1 to 3 stops or crawls of 40 to 700 s on open track (236, 242, 470, 478, 484 among them), 18 to 60 m beside the track with accuracy 4 to 35 m, a fix in the band or off, a gap of 8 to 30 s, speeds missing, a stop 290 or 320 m from a station |
| `station-stay` | 60 | stays of 150 to 420 s in a station on the way (176, 181, 186 among them), with speeds, fixes or ticks missing around them or 30 m beside the track |
| `junction` | 30 | any route 12 to 34 m beside the track, so the line a fix is placed on changes where two lines run together |

On every family: speeds all there, all -1, all absent, missing in windows or at random; 0 to 2 gaps of 7 to
1,260 s without ticks or without a fix; a walk off the track at the end in half of them.

360 recordings (seeds 920000 to 920359), the model's result as `expected`: 600 legs (211 kept, 130
`no_progress`, 99 `no_peak`, 87 `one_station`, 73 `too_short`), 211 rides, 37 leg ends with F7 (30 at Navon, 6 at
the airport, 1 at Modiin Center; 4 of them `fit`). The model's own output passes its invariants on all 360.

One Swift run (the command below, 120 s of tests, with `FixtureTests` in the same run):

| Check, by the package's own tests | Result |
|---|---|
| The model's `expected` against the Swift result (`PrivacyCases.mismatch`) | 360 of 360 equal |
| Invariants 1 to 9 on the Swift result (`Properties.invariants`) | 0 failures |
| Determinism, a second run of each recording | 0 differences |
| NI-4 on the 211 rides, with the port's own span | **1 failure, `w920322`** |
| `FixtureTests.everySharedFixtureMatches`, the 850 stored cases | pass |

So there is no difference to explain between the port and the model. The one failure is the same in both:

`w920322` (`turn-terminus` on the route to Navon, no fix around the turn, 0 s of stand; 716 ticks). Legs: 14 to
141 kept, 209 to 228 `one_station` with `f7_end` Navon `profile`, 376 to 594 kept with `f7_start` Navon `fit`.
The ride back has 333 samples from tick 257. Its NI-4 span is 217 to 594, in the port and in the model. Cut to
that span, the leg before it loses its first ticks, is `no_progress` and gets no F7. The ride back then has
`f7_start` `profile` and 338 samples from tick 252. Why: F7 step 3 ends a departure stretch at "the last tick
taken by the previous leg's arrival extension", so the ride depends on whether the leg before it reached Navon
by F7, and that leg lies outside the span. Run with the model's own `ni4` on the same recording: the same
failure, the same span. What changes is five extrapolated samples at the start and `fit` or `profile`; no sample
of either result comes from off the train.

### Findings of S1

- **S1-1, note.** Nothing to fix in the filter for S1.
- **S1-2, note (not from this diff).** `RideWriter.round` rounds a half away from zero (`(x * f).rounded() / f`);
  the model's `round` rounds the decimal value to even. On a value that ends exactly in 5 the two differ by one
  step: 0.1 m in `lateral_p50_m` or `lateral_p90_m`, 0.00001 degrees in `lat` or `lon`. Both are inside the pass
  rule of SPEC.md section 5, no rule reads them, and no sample moves. Failing input: a ride whose median `d` is
  exactly 12.25 m (possible only on the equator bundles) gives 12.3 here and 12.2 in the model.
- **S1-3, note (not from this diff).** `TickClassifier.check` accepts a `fix_t_ms` or `wall_ms_at_t0` that is
  not a whole number; the model answers `bad_fix` and `bad_wall_clock`. The app's adapter stores whole
  milliseconds, so the filter never sees one. Read only, not run.
- **S1-4, note.** In F7 step 2 the model adds every underground station's `(line, m)` to the graph as a node
  before it searches, the port only the one it asks for (as SPEC.md's "add them as nodes" says). A path that
  runs through another target then has one more term in its sum and can differ in the last bit. Such a path
  lies in the other station's zone and is refused by both, and the two `on` entries of one station are on
  different lines, so no result changes on any geometry so far. Reasoned, not shown by a run.

- **S1-5, should-fix for SPEC.md and the model's NI-4, not for this branch.** NI-4 does not hold where a
  departure stretch ends at the previous leg's arrival extension: the span leaves out the leg that set that
  limit. Failing input: `w920322` (`gen_w19.py <dir> 360 920000`, then `privacy_ref.properties.ni4`, or the Swift
  run below). Smallest fix: in SPEC.md's NI-4 item 3, and in `_cut_span` and `PrivacyFilter.span`, when the
  departure stretch stops at that limit the span starts at the first tick of the previous leg's own span. The
  model's generated sets never drew it (a turn at an underground terminus with F7 both ways and no stand).
  Until then a nightly run of generated cases can fail on both platforms without any port mistake.

### How to run S1 again

```
V=/home/razamit/Projects/.worktrees/ReceptionMonitor/fix3-w02-geometry/tools/privacy_ref/.venv/bin/python
cd docs/reviews/W19-leg-port-tests
$V -B gen_w19.py /tmp/w19rev/set1 360 920000     # the recordings, the model's result, per tick the phase
cd ../../..
flock /tmp/rm-heavy.lock docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -e PRIVACY_PROPERTY_DIR=/cases \
  -v /tmp/w19rev/set1:/cases:ro -v "$PWD":/src -w /src swift:6.4 swift test --package-path ios/ReceptionCore \
  --jobs 4 --filter 'PropertyTests/generatedPropertyCases|FixtureTests'
```

## S2. The recorder change, the 5 hour limit, threads, the tests, mutants

Second reviewer (Fable 5.2, high), on ae42399. Read: `git show e99b532 -- ios`, the whole
`RecordingManager.swift`, `RecorderClock.swift`, `RecordingAdapter.swift`, `RidePackager.swift`,
`RideUploadManager.swift`, `UploadCycle.swift`, `UploadQueue.enqueue`, `FileRideStore.swift`, the app's
`AppCoordinator.swift` and `UploadCoordinator.swift`, and `git diff main...HEAD -- ios/ReceptionCore/Tests`.

### Verdict on S2

**Nothing in the product code of the diff has to change.** The recorder change is sound, a stored recording
cannot be refused for its length, and no test got weaker. One should-fix for the tests of this branch (S2-1:
nothing on iOS pins that Sn moves inward after F7 named it) and four notes, three of them for the app and not
from this diff.

### 1. e99b532 (ticket 0041) in `RecordingManager.tickLoop`

The rule: after the wake and after the jump to the newest due slot, a slot is skipped (counted as missed, the
loop goes to sleep for the next one) when the wake is less than 1,000 ms after the last stored tick. Both
times are whole milliseconds made by the expression `RecordingAdapter` uses (`(monoS * 1000).rounded()`), and
the tick is stored with that same `now`, so the recorder compares exactly what the filter gets. Two stored
ticks at least 1,000 whole ms apart cannot share a `t_offset_s` (`RideWriter`: `Int64` division by 1,000 from
the ride's first tick).

- **Can a stall end a recording wrongly? No.** The skip leaves the pass before the end rules, so on a skipped
  slot no rule is asked at all: low battery and the two no-fix rules come one slot (5 s) later, never earlier.
  The 5 hour test stands above the skip and is asked first. The tick that is stored late after a stall is
  judged by the end rules exactly as before the change.
- **Can it count missed ticks wrongly? No.** At the top of every pass, stored plus missed equals `index`. A
  late wake adds `due - index`, a skip adds 1 and raises `index` by 1, the limit adds `maxTicks - index`, and
  `index` cannot pass `maxTicks` because `due` is at most `maxTicks - 1` while the limit is not reached. In
  the run every recording that ended at the limit has ticks plus missed equal to 3,600.
- **Can it skip slots without end? No.** A stored tick stamped at `t` has slot `floor(t / 5)`, because a sleep
  returns at or after its deadline. The next slot starts after `t`, and after one skip the loop sleeps for a
  slot that starts at least 5 s after `t`. So never two skips in a row, and the gap between two stored ticks
  is at most 10 s plus the lateness and reading time that fell between them. The run checks that for every
  pair of stored ticks of every recording. It rests on `RecorderClock.sleep` never returning early, which is
  the protocol's own contract and what `SystemRecorderClock` does.
- **The price** (the iOS form of note 10 of the Android review): when a wake comes 4 to 5 s late and the next
  one on time, that next slot is lost too. Row K: every second wake 4.5 s late gives a tick every 10 s. Slow
  readings do not cause it here as they do on Android, because iOS stamps the tick before the readings (row
  I: every radio read takes 4.5 s, 3,600 ticks). Nothing to fix.
- The screen's count of missed ticks (`RecorderStatus.missedTicks`) shows a skipped slot only with the next
  stored tick, 5 s later. The summary and the stored end are right. Not a finding.
- The four tests of `TickGapTests` were read: a skip, a wake exactly 1,000 ms before a slot (kept), a late
  radio read, and the count at the limit. They assert the stored times, the slot numbers and both counts.

### 2. The 5 hour limit

**Can a stored recording be refused by the filter for its length? No.** Android had the fault because it
tested the limit before the tick and stamped the tick after the readings. iOS reads the clock once per pass
(`now`), tests the limit on it and stores the tick with it; the readings come after and do not move the
stamp. So the last stamp is less than 18,000 s after the start, and the first tick is never before the start.
Rounded to whole milliseconds the span is at most exactly 18,000,000 (a span of 18,000,001 would need the
first stamp to round down by more than half a millisecond), and the filter refuses only more than that. There
is nothing of ffd0eac to port.

Run (`W19RecorderProbe.swift`: the real `RecordingManager`, a clock that runs by itself and wakes late as a
script says, a radio read that can take time, a fresh fix at every wake, the times as `RecordingAdapter` gives
them, then `RidePackager.filterAndPackage` with the bundled geometry):

| Recording | End | Ticks | Missed | Last tick, ms | Span, ms | Least gap, ms | Filter |
|---|---|---|---|---|---|---|---|
| A on time | `max_duration` | 3,600 | 0 | 17,995,000 | 17,995,000 | 5,000 | accepts |
| B the radio read of the last tick takes 5.1 s (Android row 5) | `max_duration` | 3,600 | 0 | 17,995,000 | 17,995,000 | 5,000 | accepts |
| C the last slot wakes 4.95 s late (Android row 6) | `max_duration` | 3,600 | 0 | 17,999,950 | 17,999,950 | 5,000 | accepts |
| D a stall of 10 min that ends 150 ms before 5 h (Android row 7) | `max_duration` | 3,481 | 119 | 17,999,850 | 17,999,850 | 5,000 | accepts |
| E the last slot wakes 4.9996 s late | `max_duration` | 3,600 | 0 | 18,000,000 | 18,000,000 | 5,000 | accepts |
| F the last slot wakes 5.0 s late | `max_duration` | 3,599 | 1 | 17,990,000 | 17,990,000 | 5,000 | accepts |
| G the last slot wakes 4.9999999 s late | `max_duration` | 3,600 | 0 | 18,000,000 | 18,000,000 | 5,000 | accepts |
| H as G, with the start at 10,000.0004996 s (the first stamp rounds down) | `max_duration` | 3,600 | 0 | 18,000,000 | 18,000,000 | 5,000 | accepts |
| I every radio read takes 4.5 s | `max_duration` | 3,600 | 0 | 17,995,000 | 17,995,000 | 5,000 | accepts |
| J every wake is 4.5 s late | `max_duration` | 3,600 | 0 | 17,999,500 | 17,999,500 | 5,000 | accepts |
| K every second wake is 4.5 s late | `max_duration` | 1,801 | 1,799 | 17,999,500 | 17,999,500 | 9,500 | accepts |
| L one wake 4.5 s late (slot 100) | `max_duration` | 3,599 | 1 | 17,995,000 | 17,995,000 | 5,000 | accepts |
| M the radio read of tick 0 takes 4.5 s | `max_duration` | 3,600 | 0 | 17,995,000 | 17,995,000 | 5,000 | accepts |
| N every radio read takes 9.5 s | `max_duration` | 1,895 | 1,705 | 17,993,000 | 17,993,000 | 9,500 | accepts |
| O the radio read of tick 0 takes 5 h | `max_duration` | 1 | 3,599 | 0 | 0 | | accepts |
| P every wake 4.2 s late and every read 0.5 s | `max_duration` | 3,600 | 0 | 17,999,200 | 17,999,200 | 5,000 | accepts |
| R 40 recordings, wakes late by up to 800 s and reads of up to 10.2 s drawn at random | all `max_duration` | 759 at least | 2,841 at most | 17,996,170 at most | 17,996,170 at most | 1,000 | accepts, all 40 |
| S one more random recording on `FileRideStore` | `max_duration` | 3,091 | 509 | 17,989,171 | 17,989,171 | 1,010 | accepts |

On every one of them: ticks plus missed is 3,600, no two stored ticks are less than 1,000 ms apart, no gap
is longer than 10 s plus the stall between, the slot numbers rise, the store holds as many ticks as the
summary says. Row S read from the file store has the same times as the same script in memory (the times
survive JSON).

The filter's own limit, recording A with only its last tick moved: spans of 17,995,000, 17,999,999 and
18,000,000 ms are `ok`; 18,000,001 and 18,005,100 ms are `too_long_recording`.

**What the rider would be told, if the filter ever refused a recording** (read, not seen on a device):
`RideUploadManager.submit` throws the filter's result away and keeps only the rides. With no rides the queue
gets a `too_short` entry, My rides says "Too short, nothing to upload", and the recording is marked as
submitted and never filtered again. That holds for every filter error, also `computation`. Nothing is uploaded
that should not be. Note S2-3.

### 3. Thread, and what is left after a kill half way

The filter has one caller in the app and the package: `RideUploadManager.submit` (an actor), which calls
`RidePackager.filterAndPackage` as a plain call inside the actor. So **the filter runs on a thread of Swift's
cooperative pool, never on the main thread.** It is reached from `UploadCycle.runOnce`, which
`UploadCoordinator` (main actor, but it only awaits) starts at launch, when the app becomes active, when a
recording starts or ends, after a rider action, when a retry is due, and from the background refresh task.

- The gate (`uploadsAllowed`: consent, the switch, no recording running) is asked once, before
  `submitPending` walks all recordings that wait. A recording that starts meanwhile does not stop the walk.
  The tick loop is another actor and the pool has a thread per core, so a tick would be late at worst, not
  lost. The longest stored case (`g0007`, 3,600 ticks) took 634 ms here in a debug build.
- **In today's app the filter never runs:** `AppCoordinator` passes `consent: { false }` until W22, so the
  gate is closed and `submitPending` is not reached. Nothing of this branch reaches a rider's data before
  W22.
- On the main thread at every process start, also a start in the background: `AppCoordinator.init` makes the
  geometry twice (`UploadCoordinator.init` for the filter, `CorridorFixJudge.bundled` for the end rules), each
  time decoding the 72 kB bundle; the diff adds the same place merge to `PrivacyFilter.init`. Both together
  took 12 ms here (debug build, Linux), not measured on a phone. Note S2-5.

A kill half way (read in the code, not run):

- The filter is pure and writes nothing. Until `UploadQueue.enqueue` nothing of the recording is in the
  queue. `enqueue` writes the bodies of all rides first and then the queue state in one atomic write, which
  holds the new entries and the mark that the recording was submitted.
- A kill before that write leaves body folders the state does not know; `removeOrphans` deletes them when the
  queue is opened next. The recording is not marked, so the next run filters it again, with new ride IDs, and
  the same recording gives the same rides (invariant 6). Nothing is doubled and nothing half is sent.
- A kill after that write leaves the complete rides and the mark.
- **A trap inside the filter is worse than on Android.** Swift cannot catch an index out of range, a range
  with its ends the wrong way round or a forced unwrap of nil; `PrivacyFilter.run` catches only thrown errors.
  The process ends, the recording is not marked, and `launch()` kicks the upload flow at every start: the app
  would filter the same recording and end again at each start until its raw ticks are purged after 7 days.
  No recording is known that traps: none of the 850 stored cases or my 360 did, the author reports none on 5,000 generated
  cases, and S1 reasoned through the ranges. Note S2-4.

### 4. Did a test get weaker? No.

| Test | Change | Weaker? |
|---|---|---|
| `FixtureTests` | 607 to 850 cases, the count is asserted | no, more |
| `Properties.invariants` | invariants 7 to 9 added (`RideShape.swift`); 1 to 5 untouched; `try!` on `RunBuilder.runs`, which now throws | no: a throw there ends the test run loudly |
| `RideShape.swift` (new) | invariant 7 ends a slow stretch at a fast `gps` sample; 8 with 0.05 m and 9 with 0.01 m to spare | this is SPEC.md's own wording of 7, 8 and 9 |
| `PropertyTests` | the geometry version of the header in the contract check, `.2` to `.3` | no |
| `OnlyFilterOutputTests` | 300 to 320 cases, 118 to 140 with rides | no, more |
| `ChunkBuilderTests` | the geometry version of a made up ride, `.2` to `.3` | no |
| `GeometryRuleTests`, `TurnTieTests`, `RideLimitTests`, `TickGapTests` (new) | 91, 39, 38 and 64 lines added, none removed | no |
| `Rig` | takes `params` | no |

The pass rule (`PrivacyCases.mismatch`) and the NI tests are not in the diff.

### 5. Mutants

Eight of my own where the author's 25 do not reach, each behind a switch in a copy under `/tmp`
(`mutants_s2.py`, one build, one process per switch). Each ran against the 850 stored cases and my 360
recordings (the package's pass rule and `Properties.invariants`, in `W19MutantProbe.swift`), against
`TurnTieTests`, `GeometryRuleTests` and `RideLimitTests`, and against `F7StationTest` of the Android port
written in Swift (six recordings, in the same probe file; iOS has no such test). With every switch off: 850
of 850 and 360 of 360 equal, no invariant broken, the unit tests pass, and all six station recordings give
what the Android test expects.

| Mutant | Mistake | Stored cases that fail (of 850) | My recordings that fail (of 360) | Package unit test that fails | Station recordings that fail (of 6) |
|---|---|---|---|---|---|
| 1 | F6 start: S1 named by F7 does not move inward when the tick after it is over 300 m from it (`one_station` instead) | 1 (`e-stationclip-seed-600061-f7-at-both-ends`) | 0 | none | 1 (`theFirstStationMovesInwardWhenTheTickAfterItIsFar`) |
| 2 | F6 end: the same for Sn | **0** | **0** | **none** | 1 (`theLastStationMovesInwardWhenTheTickBeforeItIsFar`: `one_station`, no ride) |
| 3 | F6 end: once F7 named Sn the 300 m test is not asked | **0** | **0** | **none** | 1 (the same recording: a ride Herzliya to the airport, ticks 5 to 184, where Herzliya to Tel Aviv HaHagana, ticks 5 to 99, is right) |
| 4 | F7 step 3: a departure stretch runs back over the previous leg's arrival extension | 1 (`e-f7-departure_after_arrival_extension-over`, which also breaks an invariant) | 2 (`w920052`, `w920322`) | none | 0 |
| 5 | F7 step 1: the chain does not look for an off fix between two of its fixes | 1 (`e-f7-chain_off_fix_between-over`) | 0 | none | 0 |
| 6 | F5 track stop without the limit on the gap between its on fixes | 6 | 8 | none | 0 |
| 7 | F5 track stop without the test that every on fix is on one line | 1 (`e-trackstop-netivot-beer-sheva-crawl-over-junction-splits`) | 0 | none | 0 |
| 8 | shortest path: a path of equal length replaces the one found first | 1 (`e-mutant-two-paths-of-equal-length`) | 0 | none | 0 |

- Mutants 2 and 3 live on everything the branch has. Only the station recordings of my probe catch them.
  This is finding 9 of the Android review seen from iOS, where no unit test stands in for the missing stored
  case.
- Mutant 1 dies on one stored case, not two: `e-stationclip-seed-600206-f7-at-the-start` passes under it.
- Mutants 4, 5, 7 and 8 each hang on a single stored case. That is enough, and it is said here so that nobody
  drops those cases.
- The unit tests of the package (`TurnTieTests`, `GeometryRuleTests`, `RideLimitTests`) catch none of the
  eight. They were not written for these rules.

### Findings of S2

- **S2-1, should-fix (tests of this branch).** Nothing on iOS pins that Sn moves inward after F7 named it,
  nor that the 300 m test is asked then: mutants 2 and 3 pass all 850 stored cases, my 360 recordings and
  every unit test of the package. Mutant 3 publishes more than the rule allows (the ride runs on over a gap
  of 15 s to the airport). The product code is right: the real filter gives the expected rides. Failing
  input: `farFromTheZone` in `docs/reviews/W19-leg-port-tests/W19MutantProbe.swift` (Herzliya to the airport,
  no tick for 15 s from 352 m before its zone, a last fix back out of it), under switch 2 or 3 of
  `mutants_s2.py`. Smallest fix: take the six recordings of `stationCases` in that file into
  `ReceptionPrivacyTests` as a unit test with `#expect` on the rides (it is the Android `F7StationTest` in
  Swift, about 100 lines). The stored case that finding 9 of the Android review asks the model for would do
  the same for both platforms. The start side hangs on the one stored case named above; the same unit test
  holds it too.
- **S2-2, note.** The price of ticket 0041 on iOS: a wake 4 to 5 s late costs the slot after it as well (row
  K). Slow readings do not, unlike Android. Nothing to fix.
- **S2-3, note (app, not from this diff).** A filter error is shown as "Too short, nothing to upload" and is
  final for the recording: `RideUploadManager.submit` drops `FilterResult.error`. No recording of the
  recorder can get `too_long_recording` (section 2), so today this is about `computation` and a bundle that
  does not match. For W22: keep the error and say it in words. The same as S2a-2 of the Android review.
- **S2-4, note (app, not from this diff, before W22 opens the gate).** A trap inside the filter would end the
  app at every start until the raw ticks are purged (up to 7 days). No failing input is known. Smallest fix:
  in `submit`, write the recording's id to a small file before `filterAndPackage` and remove it after; a run
  that finds an id noted there marks that recording as submitted with no rides and does not filter it.
- **S2-5, note (app, not from this diff).** The geometry is made twice on the main thread at every process
  start. 12 ms here; measure it once on a phone. If it shows, make it once and hand it to both users, off the
  main actor.

### How to run S2 again

```
mkdir -p /tmp/w19s2/src /tmp/w19s2/out
git archive HEAD ios/ReceptionCore schema | tar -x -C /tmp/w19s2/src && cp ios/project.yml /tmp/w19s2/src/ios/
flock /tmp/rm-heavy.lock bash docs/reviews/W19-leg-port-tests/run_s2.sh    # needs /tmp/w19rev/set1 of S1
```

Results in `/tmp/w19s2/out`: `full.log` (the whole package as it is at HEAD), `recorder.txt`,
`mut-<n>-cases.txt`, `mut-<n>-station.txt` and `mut-<n>.log` (n = 0: every switch off). My own run needed
`run_s2b.sh` for the second half, because the first build of the probe failed on a lock call in an async
function; the files here are the ones that ran (two label texts of `W19MutantProbe.swift` were corrected
after the run, no check).

The whole package once, on the copy as it is at HEAD: 275 tests, 274 pass. The one failure,
`UploadCycleTests.noAddressMeansNoUploadAndNoTransport`, reads `ios/project.yml`, which my copy did not have;
with the file in the copy it passes (second run).

## S3. The fix of S2-1, and the merge of main

Third reviewer (Fable 5.2), on d6a335e. Only the fix of S2-1 was looked at; S1 and S2 stand as written.

### Verdict on S3

**The fix holds and nothing else moved.** No Swift and no Gradle run was needed.

### What was checked

- **Product code since the S2 commit.** `git diff 3063c07 HEAD -- ios` names two files, both tests:
  `F7StationTests.swift` (new, 129 lines) and `FixtureTests.swift` (the count, 850 to 851). The merge of main
  alone (`git diff 3063c07 c75520b -- ios`) is empty. So the filter that S1 and S2 read is the filter at
  d6a335e.
- **The six tests (e6dcf4b) are the review's cases.** The recordings `backOut`, `loop` and `farFromTheZone` and
  the helpers `ride`, `missedStop` and `backwards` are the text of `stationCases` in `W19MutantProbe.swift`
  (compared by script; comments, line breaks and one parameter name apart). The filter is made the same way (the bundled
  geometry, the shared parameters, accuracy 8 m, 25 m/s).
- **The expected values are right.** They are those of the probe and of Android's `F7StationTest`:

  | Test | Expected |
  |---|---|
  | `aRideThatSawTheStationIsCutThere` | one ride Tel Aviv HaHagana to the airport, ticks 4 to 83; one leg, `f7End` the airport |
  | `theSameForADeparture` | one ride the airport to Tel Aviv HaHagana, ticks 5 to 84; one leg, `f7Start` the airport |
  | `aLegFromAndToTheSameStationIsNotPublished` | one leg `one_station`, no ride |
  | `theSameLegBackwardsIsNotPublished` | one leg `one_station`, no ride |
  | `theLastStationMovesInwardWhenTheTickBeforeItIsFar` | one ride Herzliya to Tel Aviv HaHagana, ticks 5 to 99; one leg, `f7End` the airport |
  | `theFirstStationMovesInwardWhenTheTickAfterItIsFar` | one ride Tel Aviv HaHagana to Herzliya, ticks 90 to 184; one leg, `f7Start` the airport |

- **Not weakened.** Each `#expect` compares a whole list (`rides.map(Summary.init) == [...]`,
  `legs.map { ... } == [...]`), so the number of rides and legs, both stations and the first and last tick are
  all pinned, as in the probe. Android has the two loop recordings in one test, iOS in two.
- **Mutants 2 and 3 against it, reasoned from the S2 run, not run again.** On this same recording mutant 2 gave
  `one_station` and no ride, mutant 3 a ride Herzliya to the airport over ticks 5 to 184. Neither equals the
  ride Herzliya to Tel Aviv HaHagana over ticks 5 to 99 that the test and the stored case ask for. The author
  reports both fail on the unit test and on the new case (`docs/reports/W19-leg-port.md`, last section).
- **The stored case 851 (4245ea8) comes from the model.** `far_before_the_zone` in
  `tools/privacy_ref/gen/edge_station_clip.py` has the numbers of `farFromTheZone`. The file has 190 ticks, a gap
  of 15 s before tick 185 and no fix on ticks 188 and 189; expected is one kept leg 0 to 187 with `f7_end` the
  airport (`profile`) and one ride Herzliya to Tel Aviv HaHagana, ticks 5 to 99, 95 samples. One run of the
  model's own check on this branch, which makes every case anew and compares the bytes:
  `python -B -m gen.make_fixtures --check` in `tools/privacy_ref` gave "fixtures match: 868 files" (851 cases,
  16 geometries, the manifest). `git diff 34f5dab HEAD -- schema tools` names the new case, the manifest (530 to
  531 edge cases, one id), the README and the generator, so the 850 older cases did not change.
- The count is 851 in `FixtureTests` (Swift) and in Android's `FixtureTest` and `PropertyTest`. Both Android
  files are tests.

## Not checked

- S3 ran no Swift and no Gradle. That the six tests compile and pass, that the whole package passes (281 tests)
  and that mutants 2 and 3 now fail are the author's runs, not mine. Android was not run on the new case by me
  (the author reports `FixtureTest` with 851 cases; `PropertyTest` not run by the author either).
- The merge of main was looked at only under `ios/`. Its Android and server changes are not part of this review.
- No Xcode and no device: the Apple-only code, the app (`ios/App` cannot be built here), the run time on a
  phone. Section 3 of S2 (threads, the main thread at a start, a kill half way, a trap) is read from the code,
  not run.
- The recorder probe uses a script clock, not real time: whether `Task.sleep` and `CLOCK_MONOTONIC` on an
  iPhone keep the contract of `RecorderClock` (a sleep never returns early, the clock counts time asleep) was
  not run.
- The whole package ran once, on a copy with `ios/ReceptionCore` and `schema` only.
- My eight mutants did not run against the NI tests of `PropertyTests`, `OnlyFilterOutputTests` or the upload
  tests. The author's numbers (4,000 and 1,000 generated cases, 25 mutants) were not run again.
- The Swift results were compared by the package's own pass rule (`PrivacyCases.mismatch`: legs, F7 station
  and mode, station pair, hour, duration, per sample tick, offset, source, `lat` and `lon` within 0.00001
  degrees, accuracy and speed), not `line` and `m` of the samples.
- My set has few F7 ends at the airport (6) and none where F7 names a station that the leg has fixes in; the
  author's airport set (500 cases, 54 that the old cut answers otherwise) and the eight `e-stationclip-*`
  cases cover that, and I did not run the airport set again. The six station recordings of S2 are of that
  kind.
- No recording of mine is on a synthetic bundle: equal paths, a junction listed twice, zones that meet at one
  point and an underground station with two `on` entries were read, not run, beyond the stored cases.
