# Review of W11-leg-port: the leg rule, the F7 profile and geometry 2026-12-20.3 on Android

Reviewer: fresh helper (Fable 5.2, high), 2026-12-24. Branch `port-legs-android` at 9d8872a,
diff `git diff main...HEAD` (android/core-privacy, android/core-upload). Sources: `schema/privacy/SPEC.md`,
decisions 30 and 34, the port list in `docs/reports/W04.md`, the author's report `docs/reports/W11-leg-port.md`.

Status: **S1 to S3 done.** S1 was written by the first reviewer, S2a and S2b by a second fresh helper (Fable 5.2)
from the handoff, S3 by a third (Fable 5.2, high) on the branch at 7a6f463, after the author's fixes.

No product code was changed. Scripts are in `docs/reviews/W11-leg-port-tests/`. All runs of the port were made in
a copy in `/tmp/w11rev` with one added test class (`ProbeTest.kt`, which only writes the port's results to files).

## Verdict

**Merge.** No blocker and no should-fix is open on this branch, and a field APK may be built from it.

- The two should-fix findings are fixed and I ran both fixes: the recorder no longer stores a tick at or after
  5 hours (ffd0eac), and the two rules that had no test now have one each (e99cab4; mutants 1 and 2 fail).
- The blocker of the reference model (S1-1) is fixed in SPEC.md and in the model (92303de, merged here), in the
  words S1 asked for. The Android filter needed no change for it and follows every changed sentence.
- One run on the merged branch: 850 of 850 stored cases, 641 of 641 generated airport recordings equal to the
  fixed model, 0 property failures on both sets (invariants 1 to 9, NI-1 to NI-4).

What stays open is outside this branch: the same check of F6 step 2 on iOS (W19), one stored case that the model's
set lacks (finding 9), and the app notes of ticket 0045.

### All findings

| No | Was | Severity | What | State |
|---|---|---|---|---|
| 1 | S1-1 | blocker for the model and for iOS, not for this branch | The model's `clip` published a leg's own ticks inside the zone of the end station that F7 named. Failing input: `h2-stand` (39 samples in the airport zone). Fix: F7 only names the station, the leg's ticks set the cut | **Closed** for SPEC.md and the model (92303de, 8 stored cases `e-stationclip-*`, invariant 9). **Open for iOS (W19)**, not looked at here |
| 2 | S1-2, S2b-1 | should-fix, tests of this branch | Nothing pinned that S1 or Sn moves inward after F7 named it. Failing input: mutants 1 and 2 passed every test | **Closed** (e99cab4). Run in S3: mutant 1 fails `theFirstStationMovesInwardWhenTheTickAfterItIsFar` and the stored case `e-stationclip-seed-600061-f7-at-both-ends`; mutant 2 fails `theLastStationMovesInwardWhenTheTickBeforeItIsFar` |
| 3 | S2a-1 | should-fix, recorder, not from the diff | A last tick stamped after 18,000 s made the filter refuse the whole recording. Failing input: rows 5 to 7 of the S2a table | **Closed** (ffd0eac). The same three recordings are now accepted, see S3 |
| 4 | S1-3 | note | A leg over a gap without ticks can run through its own end station. For the spec's list of what is still published | Open, not for this branch |
| 5 | S1-4 | note | The report said the port "publishes less" than the model | Moot: the model now equals the port. The sentence still stands in the report's older section (line 70), as history |
| 6 | S2a-2, S2a-3, S2a-4 | note, app | A filter error is final and shown as a raw code; `PhonePrivacy.load()` on the main thread; summaries share `Dispatchers.Default` with the tick loop | Open, in ticket 0045 |
| 7 | S2b-2 | note | The direction test of the track stop cannot fail as the code stands | Open, nothing owed |
| 8 | S2b-3 | note | F10's order had no test | **Closed** by the stored case `e-f10-too_long_and_too_short-over` (it matches in my run; the author's mutant 9 against it was not run by me) |
| 9 | new in S3 | note, the model's stored cases | No stored case has Sn moving inward after F7 named it: mutant 2 passes all 850 stored cases, only the Android unit test catches it, so nothing shared pins it for iOS. Failing input: mutant 2. Smallest fix: store `farFromTheZone` of `F7StationTest` (Herzliya to the airport, 15 s without a tick before the zone) as a case made by the model | Open, a ticket for the model, not for this branch |
| 10 | new in S3 | note, recorder, ticket 0041's rule and not ffd0eac | When the readings of every tick block for more than 4 s and less than 5 s, each next slot comes within 1,000 ms of the stored tick and is skipped: a tick every 10 s (probe E, 1,800 ticks in 5 hours). A block of 5 s or more loses the slot anyway. Nothing to fix; it is the price ticket 0041 chose | Open, nothing owed |

## S1. F6 step 2 together with F7

### Verdict on this question

**Yes, the Android app may ship with the port's rule as it is.** The port is the only one of the three readings
that keeps both sentences of SPEC.md, it never published a sample inside a zone of a ride's own end stations in
3,185 whole recordings, and every ride it keeps where the model has none is clean. Nothing must change in the port.
What must change:

1. **SPEC.md, F6 step 2** (text, the sentence below). Today's sentence can be read three ways.
2. **The reference model** (`ends.py`, `clip`): it publishes samples inside the end station's zone (finding S1-1,
   a blocker for the model and for any platform ported from it, not for this branch). `amended.py` in the tests
   folder is a working replacement.
3. **iOS** (W19): the same check. If it follows the model, it has S1-1.
4. Stored cases for it: none of the 836 has a leg tick in F7's station without an extension tick in it. The four
   recordings of `F7StationTest`, `h2-stand` below and one seed of each family in c should become stored cases
   once the model is changed.

### a. Is the port right by SPEC.md's text?

Yes. Two sentences are in play:

- F6 step 2: "`b` the first positioned tick in Sn, and the last kept tick is the last positioned tick before `b`",
  and for the start "so nothing inside S1's zone is kept". Then: "When F7 applied at the end and no tick lies in
  its station, `b` is the tick after the last extension tick and Sn is that station, but only when that last
  extension tick is at most 300 short of the station's zone."
- F7, last paragraph: "When F7 applies, the station counts as touched (F6) even if no extension tick lands in its
  zone, provided the outermost extension tick is at most 300 from that zone."

The case the text does not settle: a tick of the leg lies in F7's station, no extension tick does, and the outermost
extension tick is within 300 m.

| Reading | What it does there | Against the text |
|---|---|---|
| Model | Sn is F7's station, `b` is the tick after the last extension tick | Reads "no tick" as "no extension tick". Keeps the leg's own ticks inside Sn's zone, against "the last kept tick is the last positioned tick before `b`, the first positioned tick in Sn" |
| Port before | F7 names nothing, Sn is the station of the last gps tick in a zone | Against F7's last paragraph: the station does not count as touched |
| Port now | Sn is F7's station (the last touch of the leg), `b` is the first positioned tick in it after `a`, and the 300 m test of the general rule runs on the tick before `b` | Keeps both sentences |

One more argument for the port's reading, from the model itself: when an extension tick does land in the zone, the
model runs the general rule and cuts at the leg's first tick in the station. So in the model a phone that misses
ticks before the stop publishes more than one that has them (`h2-stand` against `h3-stand-full` below). The port
gives the same ride both ways.

I wrote F6 again in Python from the text with the amended sentence (`amended.py`, not from the Kotlin) and put it
into the model. The port equals it on all 3,182 generated recordings of c (220 of them differ from the model as it
is) and on the three hand-made ones.

### b. Does the model publish samples inside a station zone that it should not?

**Yes (finding S1-1, blocker for the model).** Concrete recordings, `hand_s1.py`, line a1, 25 m/s, a fix every 5 s
exactly on the centerline. The airport zone is 10,554 to 11,413 m.

| Recording | Model | Port |
|---|---|---|
| `h1-back-fix`: HaHagana to the airport, fixes at 10,600 and 10,725 m, the last fix back at 10,400 m, one tick without a fix, 120 s without a tick, one tick (the author's case, built again) | ride HaHagana to airport, ticks 4 to 87, 2 gps samples inside the airport zone | ticks 4 to 83, none inside |
| `h2-stand`: HaHagana to the airport, **160 s at the platform at 0 m/s with a fix every 5 s**, on to 14,000 m, 600 s without a tick, from 3,000 m to 10,400 m, one tick without a fix, 120 s without a tick, one tick | ride HaHagana to airport, ticks 4 to 204, 201 samples, **39 inside the airport zone, 32 of them the stand at the platform** | ticks 4 to 83, 80 samples, none inside |
| `h3-stand-full`: `h2-stand` with a tick every 5 s up to the stop | ticks 4 to 83, none inside | the same |

`h2-stand` is a rider who gets off at the airport, stands 160 s on the platform, and whose later train fixes join
the leg over a gap without ticks. The model publishes the stand inside the zone of the very station the ride ends
at. A stay of up to 180 s in a station on the way is a known residual (F5 step 3, "what is still published", 3);
inside the end station's zone it is what F6 exists to cut. On the generated recordings of c the model has 120
rides of 770 with samples inside a zone of their own end station (1,135 samples); the port has none.

### c. The rides the port keeps where the model has none

**Keeping them is safe.** The author found 128 of 60,000 layouts of F6 alone. In whole recordings the family the
author describes cannot be drawn freely: a leg with F7 to one station at both ends has moving fixes on both
sides of the station, each within F7's 3,000 m of open track, so it needs at least 2,000 m between them (F5, or it
is `no_progress`: 206 of 300 draws of the first version of the generator, which did not aim the missed ticks) and the ticks around the outermost extension tick must fall just
short of the zone. It also needs the leg to run through the station in between, which on the real bundle only a
gap without ticks gives (a train step back at 8 m/s or more, same direction after it). Ben Gurion Airport is the
only underground station of the bundle where a leg can have a fix in the zone and run through it (Navon's zone is
deep in the tunnel, Modiin Center is a terminus), so the generator works there.

Generator: `gen_s1.py`, my own (not the model's): passes along ayalon from Savidor, a1, and the modiin line to
Paatei Modiin, gaps without ticks between passes, ticks missed before a stop or after a start (placed by F7's
profile so that the outermost one lands just short of the zone, or all ticks, or none), ticks dropped after a
zone, a fix that jumps 200 to 420 m, walks at the ends. Every tick has a label and the train's true position.

| Set | Recordings | Port rides | Port keeps, model drops (legs) |
|---|---|---|---|
| `family`, seeds 500000 to 500199 | 200 | 55 | 3 |
| `family`, seeds 600000 to 601499 | 1,500 | 418 | 21 |
| `free`, seeds 700000 to 701499 | 1,482 | 231 | 0 |

The 24 legs (`family.py`):

- 13 with F7 at both ends, the author's family: S1 is the airport by F7, the leg's last tick in the airport zone is
  followed by a tick more than 300 m past it, so S1 moves inward to the next station touched, and Sn is the airport
  by F7. Rides HaHagana, HaShalom, Savidor or Paatei Modiin to the airport (for example seed 600061).
- 11 with F7 at the start only, **a family the report does not name**: S1 is the airport by F7 and `a` is the leg's
  last tick in its zone, from a later pass, so the ride is the part after it. The model counts from the first
  extension tick, finds Sn's first tick early and ends with `one_station` (7, seed 600206) or `too_short` (4,
  seed 600168).

Checks on every port ride of the three sets (704 rides, `check_s1.py`), and the port's own property tests
(`Invariants.check` and `NonInterference.check`, invariants 1 to 8 and NI-1 to NI-4) on all 3,182 recordings:

| Check | Port | Model |
|---|---|---|
| Property tests of the port | 0 failures | not run |
| Z: no sample in a zone of the ride's own from or to station | 0 | 1,135 samples in 120 rides |
| I3: first sample at most 300 m past from_station, last at most 300 m short of to_station, two stations | 0 | 0 |
| J: the train was in from_station before the first sample and reaches to_station after the last | 0 | 0 |
| G: a gps sample within 40 m of the train's true position | 0 | 0 |
| T: a gps sample from a tick off the train | 48 samples, 1 ride | the same 48 |
| Equal to F6 written from the amended text | 3,182 of 3,182 | 2,962 of 3,182 |

T, seed 701107: a walk of 240 s exactly on the centerline between two fast passes, outside every zone. That is a
track stop (F5 step 3, "what is still published", 1: a stay or a walk within 20 m plus accuracy of the track, at
most 480 s). The model publishes the same samples. Not from this diff.

Why a kept ride of the two families is no worse than what the model already publishes: every sample is a tick of
a train stretch (F5), the first kept tick follows a tick placed in S1's zone or is an extension tick within 300 m
of it, and the last one is followed by a tick in Sn's zone or is the last extension tick.
Run for two legs of the first family (seeds 500121 and 600061): the model as it is, on the recording cut to start at
the last gap of more than 15 s before the ride (ticks 224 and 192, so without the passes before it), gives exactly
the port's ride, HaHagana to the airport with the same ticks. So the port publishes there what the model publishes
for a rider who pressed Start one pass later.

What these rides look like is not new with this diff but worth knowing: a leg can hold a jump of up to 1,200 s
without ticks (a train step by its average speed), so a "ride" can run on past its from_station, jump, and come to
its to_station from the other side. Both filters publish such legs wherever F7 is not involved (note S1-3).

### The sentence SPEC.md needs

The author's sentence is right. Two additions: the 300 m test still runs on the tick before `b`, and F7's touch is
the last (first) touch of the leg. Proposed, F6 step 2:

> When F7 applied at the end, none of its extension ticks lies in its station and the last of them is at most
> `f6_max_overshoot_m` [300] short of the station's zone, F7's station is the last touch of the leg: Sn is that
> station, whichever stations other ticks touch, and `b` is the first positioned tick after `a` that lies in it, or
> the tick after the last extension tick when none does. The 300 m test above then runs on the tick before `b` as
> for any Sn, and can move Sn inward. When the last extension tick is farther (a tick gap before the profile ends),
> F7 does not set Sn and this step runs as written above, over all positioned ticks. Same for the start: S1 is
> F7's station, `a` is the last positioned tick of the leg that lies in it, or the tick before the first extension
> tick when none does.

And in F7's last paragraph: "counts as touched (F6), after every tick of the leg at the end and before every tick
at the start".

### Findings of S1

- **S1-1, blocker for the reference model and for iOS if ported from it, not for this branch.** `ends.py`, `clip`:
  with F7 at an end and no extension tick in the zone, `a` or `b` is put outside the whole leg, so the leg's own
  ticks inside the station's zone are published. Failing input: `h2-stand` (39 samples inside the airport zone, 32
  at 0 m/s). Smallest fix: `clip_amended` in `amended.py`: F7 only names the station, `a` and `b` come from the
  general rule. On the 836 stored cases the amended model gives the stored result for all 836
  (`fixtures_amended.py`: 0 changed), so the fix changes no fixture.
- **S1-2, should-fix (tests of this branch).** `F7StationTest` has no recording in which S1 moves inward after F7
  named it, and none for the second family. Until the model is changed and stored cases exist, nothing pins the 24
  legs above. Smallest fix: two unit tests from seeds 600061 and 600206 (`gen_s1.py <dir> 1 600061 family`).
- **S1-3, note.** A leg over a gap without ticks can run through its own end station; see above. For the spec's
  list of what is still published, not for this branch.
- **S1-4, note.** The report says the port "publishes less" than the model. True for its rows 1 and 2; in the two
  families it publishes a ride where the model has none. The report's 128 layouts are the first family only.

## S2. The rest of the diff (started, not finished)

Read line by line against SPEC.md and the model, no fault injection yet, **no difference found so far** beyond the
three the report names:

- `LegSplitter.kt`: F4, F5 rule 1 (tie for the earliest, tick before a fix of H only, never before G's last) and
  rule 2 (order of stations as met, whole milliseconds, the earliest tick on a tie).
- `TrainStretches.kt`: train steps, the track stop (sum, reset at any fix in a station and after a cut, direction
  of the last group of a and the first of b, every usable fix an on fix on a's line, `d` to the nearest track,
  zones on that line), progress and peak, the group that gives F7 its heading.
- `UndergroundExtension.kt`: chain, stretch, speed, profile or fit, extension ticks, the nearer station on a tie,
  no path to F itself.
- `TrackGraph.kt`: nodes, the leaving direction, sums from node to node, the order of settling, visits of 0 m.
- `ProgressCounter.kt`: the junction table, the turn-off test (side, both ends apart, speed), P and o per visit.
- `RunBuilder.kt` (F3, F8a), `GeometryBundle.samePlace`, `FilterParams` (the three track stop values, the list).
- `StationClipper.kt`: see S1.

The rest of S2 is in S2a and S2b below.

## S2a. What a rider would feel first

None of this code is in the diff (the recorder, the app and `TickClassifier.validate` are as on main). The
findings here are for the app, not against the port.

### 1. A recording at and over `max_recording_s` (18,000 s)

**Can a stored recording be longer than the filter accepts? Yes, but only after a stall at its very end.**

How the two sides count:

- Recorder (`RecordingSession.loop` and `tick`): before each tick it asks whether 18,000,000 ms have passed since
  the start and ends with `MAX_DURATION` if so. It does **not** ask again after the tick's readings. The tick's
  time is the clock after `radio.sample()` (limit 2 s), `netTests.takeFinished()` and `device.read()`.
- Filter (`TickClassifier.validate`): `too_long_recording` when the last tick's time minus the first tick's time
  is more than 18,000,000 ms. Exactly 18,000,000 passes.

On time, the last tick is slot 3,599 at 17,995,000 ms, so there are 5 s of room, and a slow radio call can use at
most 2 of them. The room is lost when the check passes just under the limit and the tick is stamped after it:

- a call inside the last tick that blocks its thread for more than 5 s. `withTimeoutOrNull(2 s)` cannot cut it:
  `TelephonyRadioSampler.sample` runs binder calls inside `withContext(io)`, and `device.read()` is a plain call;
- a late wake of the tick loop (no free thread, a frozen process) that ends within the last tick's own reading
  time of the limit. A stall in the middle of the recording is harmless, because the loop skips to the next
  slot; only where the stall ends matters.

In both cases the last tick's reading time must also be longer than the first tick's, because the span is counted
from the first tick.

Run (`MaxDurationProbeTest`, the real `RecordingSession` with the test fakes and a clock that can jump):

| Recording | End | Ticks | Last minus first tick, ms | Filter |
|---|---|---|---|---|
| on time, radio answers at once | `MAX_DURATION` | 3,600 | 17,995,000 | accepts |
| radio hangs at every tick (2 s limit) | `MAX_DURATION` | 3,600 | 17,995,000 | accepts |
| radio hangs at the last tick only | `MAX_DURATION` | 3,600 | 17,997,000 | accepts |
| a blocking call of 4.9 s inside the last tick | `MAX_DURATION` | 3,600 | 17,999,900 | accepts |
| **a blocking call of 5.1 s inside the last tick** | `MAX_DURATION` | 3,600 | 18,000,100 | **refuses** |
| **the last tick wakes 4.95 s late, its radio call takes 200 ms (the first tick's 100 ms)** | `MAX_DURATION` | 3,600 | 18,000,050 | **refuses** |
| **a stall of 10 min that ends 150 ms before 5 h, radio 200 ms** | `MAX_DURATION` | 3,481 | 18,000,050 | **refuses** |

And the filter on the longest real stored case (`S2aProbeTest`, `g0007`, 3,600 ticks, one ride Kiryat Gat to
Beer Sheva Center with 317 samples), with only the last tick's time moved:

| Last tick | `filter` | `keepForUpload` |
|---|---|---|
| as stored (span 17,995,149 ms) | ok, 1 ride, 317 samples | 1 ride |
| span exactly 18,000,000 ms | ok, 1 ride, 317 samples | 1 ride |
| span 18,000,001 ms | `too_long_recording`, 0 rides | error, 0 rides |
| 5,100 ms late | `too_long_recording`, 0 rides | error, 0 rides |

So one late tick at the end drops every ride of the 5 hours, also rides that ended hours earlier.

How likely: low. It needs a recording that runs the full 5 hours (a rider who never presses Stop while the phone
keeps seeing fixes on the track) and a stall of about 5 s in one given tick. I could not measure how often a
telephony or battery binder call blocks that long on a phone.

**What the rider is told** (read in the code, not seen on a device):

- The notification at the end and the row in My rides say "5 hour limit" (`end_max_duration`), as for every full
  recording.
- The same row says "Privacy filter stopped (too_long_recording), nothing would be uploaded"
  (`filter_failed` with the raw code; Hebrew text likewise with the English code inside).
- The list of uploads shows nothing for the recording: `UploadManager.prepare` gets no rides, makes no entry and
  marks the recording as prepared. It is never filtered again, also not by a later app version, and the raw ticks
  go after 7 days.

Nothing is uploaded that should not be: the failure is closed.

### 2. Thread, process state, a kill half way

Where the filter runs (every caller of `PrivacyFilter.filter`, `filterTraced` and `keepForUpload` in `app` and
`core-upload`):

| Caller | Thread | Process state |
|---|---|---|
| `UploadCoordinator.prepareFinished`, from `UploadCycle.runOnce`, from `UploadWorker.doWork` only | `CoroutineWorker`'s default, `Dispatchers.Default` | a WorkManager job with a network constraint: the app may be in the background, the job can be stopped and the process killed at any time. Not while a recording runs (the gate is asked before `prepareFinished`) |
| `RideSummaryManager.summarize`, from `MainActivity` by `container.scope.launch` | `Dispatchers.Default` (the container's scope) | the app is open on My rides. One job per finished recording that has no summary yet, all started at once; summaries are kept in memory only, so again after every process start |
| `ExportFilterStep` (debug builds only) | `Dispatchers.IO` | not in a release build |

**The filter run never blocks the main thread.** Two things near it can:

- `PhonePrivacy.load()` (the bundle, the params and the filter's tables: the same place merge, `TrackGraph`,
  `ProgressCounter`, `NearStations`) runs inside `AppContainer.privacy by lazy`. Its first reader on a start with
  a screen is `MainActivity`'s `RecorderViewModel` factory, on the main thread; on a start of the service alone it
  is `trackJudge()` inside `RecordingManager.start`, which `RecorderService` calls from `lifecycleScope` (main).
  Measured here: 104 ms for the first call in a new JVM, 9 to 15 ms after. Not measured on a phone. The diff adds
  the merge and `ProgressCounter` to this work (the author: the filter is made in 32 ms).
- The tick loop of a recording also runs on `Dispatchers.Default` (the same scope). Opening My rides during a
  recording starts one filter run per finished recording; with as many of them as cores, a tick waits until one
  ends. One run on the longest real case took 490 to 600 ms here and allocated 3 to 15 MB; a phone is slower by a
  factor I did not measure. Ticks would be late, not lost (the loop skips slots only after 5 s).

**A kill half way** (read in the code; the test named below was not run again by me):

- The filter is pure and keeps nothing between calls. A kill during a run leaves the raw ticks in the recorder's
  database and nothing in the queue; the recording is not marked, so the next `UploadWorker` run filters it again.
  The same recording gives the same rides in the same order (invariant 6).
- `UploadManager.prepare` then queues each ride with its bodies in one Room transaction (`insertWithBodies`) and
  marks the recording last. A kill between two rides leaves whole rides only; the next run skips the leg numbers
  already queued (`UploadManagerTest.aRecordingIsPreparedOnceAndALegIsNeverDoubled`).
- A stopped worker: the filter call itself is not cancellable, it ends within its run time and the cancel takes
  effect at the next store call.
- `OutOfMemoryError` is not caught by `filterTraced` (only `Exception` and `StackOverflowError`); it would end the
  worker and the recording would be tried again. At 3 to 15 MB per run I do not expect it.

### Findings of S2a

- **S2a-1, should-fix (recorder, not from this diff).** `RecordingSession.tick` can store a last tick stamped
  after the 5 hour limit, and the filter then refuses the whole recording. Failing input: rows 5 to 7 of the first
  table. Smallest fix: in `tick()`, after `nowElapsed` is read and before `store.appendTick`,
  `if (stopPolicy.reachedMaxDuration(startElapsedMs, nowElapsed)) return EndReason.MAX_DURATION`. The first tick
  is never before the start, so a last tick under 18,000,000 ms keeps the span under it. Rare, but it costs the
  rider all rides of the recording.
- **S2a-2, note (app).** A filter error is final for a recording (`markPrepared` also when `kept.error` is set)
  and the rider sees only a raw code. For `too_long_recording` and for `internal` a sentence in words would help,
  and for `internal` a later app version cannot try again.
- **S2a-3, note (app).** `PhonePrivacy.load()` runs on the main thread at a cold start. Measure it once on a slow
  phone; if it shows, read `container.privacy` first from `container.scope`.
- **S2a-4, note (app).** Filter summaries and the tick loop share `Dispatchers.Default`. A limit of one summary at
  a time (or `Dispatchers.Default.limitedParallelism(1)` for them) would keep ticks on time.

## S2b. The rest of the diff, the test changes, mutants

### Read

- `TickClassifier` (not in the diff): `nearest` is set exactly when F1 accepts the fix (`classify`), also for an
  off fix and for a fix above a deep tunnel. So `nearest != null` in `TrainStretches.trackStop`, `nearest == null`
  in F7's stretch and `FilterTrace.usable` all mean "F1 accepts". No difference from SPEC.md found.
- `KeptRides`, `PhonePrivacy` (not in the diff): a sample gets the readings of `ticks[s.tick]`; the adapter maps
  the raw ticks one to one, so the number is right. An error gives no rides. The versions come from the merged
  bundle, and `samePlace` keeps `geomVersion`.
- `PrivacyFilter` (11 lines): the merge and the junction table are made once per filter. F10 now says `too_long`
  before `too_short`; no stored case and no unit test has a leg with both, and the leg is dropped either way.
- `GeometryBundle.samePlace`: applied to its own result it returns the same object, so the invariant test, which
  hands the merged bundle to a fresh filter, merges twice without harm.

### Did a test get weaker? No.

| Test | Change | Weaker? |
|---|---|---|
| `FixtureTest`, `PropertyTest` | 607 to 836 cases | no, more |
| `Invariants` | zones from the merged bundle; invariants 7 and 8 added | no: a merged station has the zones of all its members, so 3 is at least as strict; 6 now also runs a fresh filter on the merged bundle |
| `RideMotion` (new) | invariant 7 ends a slow stretch at a fast gps sample | this is SPEC.md's own invariant 7 ("do not test plain C7 on random traces") |
| `CaseFiles` | reads `c7_max_slow_stretch_s` | no |
| `ChunkBuilderTest`, `LocalStackE2eTest`, `TestRides` | the geometry version comes from the case, not the text "2026-12-20.2" | no: the same assertions, also the count of 2 rides |

### Mutants

Eight of my own, in places the author's 41 do not touch, each behind a switch in a copy in `/tmp`
(`mutants_s2b.py`), all in one Gradle run. Each ran against the 836 stored cases and the unit tests (17 tests;
not `PropertyTest`). With every switch off: 836 of 836, 17 tests pass.

| Mutant | Mistake | Stored cases that fail | Unit test that fails |
|---|---|---|---|
| 1 | F6 start: S1 named by F7 does not move inward when the next tick is over 300 m from it (`one_station` instead) | **0** | **none** |
| 2 | F6 end: the same for Sn | **0** | **none** |
| 3 | shortest path: a path of equal length replaces the one found first | 1 (`e-mutant-two-paths-of-equal-length`) | |
| 4 | track stop without the test that the groups on both sides have one direction | **0** | **none** |
| 5 | track stop without the limit on the gap between its on fixes | 6 | |
| 6 | track stop without the test that every on fix is on one line | 1 | |
| 7 | train step inside a station without the F4 fix gap limit | 6 | |
| 8 | the two moving fixes as one train step, not every step between them | 169 | `PhonePrivacyTest` |

- Mutants 1 and 2 live. This is S1-2 with a run behind it: nothing in the branch pins that S1 or Sn moves inward
  after F7 named it. The 24 legs of S1 c depend on exactly that (13 of them on the start).
- Mutant 4 lives, and I think no recording can catch it: rule 1 splits a run between any two consecutive moving
  groups of different direction, at a tick from G's last fix to H's first, so all moving fixes of one split range
  lie in groups of one direction and the test is always true. Reasoned from `LegSplitter.legs` and
  `reversalSplit`, not shown by a run.

### Findings of S2b

- **S2b-1, should-fix (tests of this branch), the same as S1-2.** Mutants 1 and 2 pass every test. Smallest fix:
  the two unit tests S1-2 names (seeds 600061 and 600206 of `gen_s1.py`), and one where Sn moves inward.
- **S2b-2, note.** The direction test of the track stop (`TrainStretches.cut`) cannot fail as the code stands.
  Keep it, it is in SPEC.md; no test is owed.
- **S2b-3, note.** F10's order (`too_long` before `too_short`) has no test. The leg is dropped either way.

## S3. The fixes, the model and spec fix, one run

On 7a6f463. One Gradle run in a copy (`/tmp/w11s3`, made with `git archive HEAD android schema`), with the S2b
switches for mutants 1 and 2 and one probe class for the recorder (`S3ProbeTest.kt`, in the copy only: it asserts
nothing and writes `/tmp/w11s3/out/recorder.txt`).

### 1. ffd0eac: the 5 hour limit asked again on the time that is stored

`RecordingSession.tick` now returns `MAX_DURATION` without storing when the tick's own time is 18,000,000 ms or
more after the start. Read together with the 1,000 ms rule of ticket 0041 in `loop`:

- **Can a stall end a recording wrongly? No.** The new return needs the stamp to be at or past 5 hours. Before the
  fix the same tick was stored and `StopPolicy.check` ended the recording on the same value with the same reason
  (its first test). So the end and its reason are as before, with one tick fewer. A stall anywhere else changes
  nothing. The longest span the filter can now see is 17,999,999 ms (the first tick is never before the start).
- **Can it store no tick at all? Only when the first tick's own readings block for 5 hours** (probe A): 0 ticks,
  `MAX_DURATION`. A recording without ticks existed before (a Stop before the first tick); `validate` accepts an
  empty list and there are no rides. The 1,000 ms rule cannot starve the loop: a slot's time is never before the
  stored time of the tick before it, so after one skipped slot the next one is at least 5,000 ms after that tick.
  Never two skips in a row.
- **Can it loop without end? No.** Each pass of the loop waits for a later slot, returns, or raises `slot`, and the
  test at the top ends the loop at 18,000,000 ms. All 15 probe recordings ended with `MAX_DURATION`.
- A tick that is not stored drops the finished net test results it took (`takeFinished`). The recording ends
  there, so nothing is lost that would have been uploaded.
- The fix stops at `>=` where the filter refuses at `>`: a tick at exactly 18,000,000 ms is not stored. Harmless.

Probe, the real `RecordingSession` with the test fakes and a clock that can jump (stamps in ms from the start):

| Recording | Ticks | Last tick | Span | Least gap | Filter |
|---|---|---|---|---|---|
| S2a row 5: a blocking call of 5.1 s inside the last tick | 3,599 | 17,990,000 | 17,990,000 | 5,000 | accepts (was refused) |
| S2a row 6: the last tick wakes 4.95 s late, radio 200 ms | 3,599 | 17,990,000 | 17,989,900 | 4,900 | accepts (was refused) |
| S2a row 7: a stall of 10 min that ends 150 ms before 5 h | 3,480 | 17,395,200 | 17,395,200 | 5,000 | accepts (was refused) |
| A: the first tick blocks for 5 h | 0 | | | | no ticks, no rides |
| B: the tick of slot 100 blocks for 5 h | 100 | 495,000 | 495,000 | 5,000 | accepts |
| C: slot 3,598 blocks 4.5 s, so slot 3,599 is skipped by the 1,000 ms rule | 3,599 | 17,994,500 | 17,994,500 | 5,000 | accepts |
| D: slot 3,598 blocks 9.5 s | 3,599 | 17,999,500 | 17,999,500 | 5,000 | accepts |
| E: every tick blocks 4.5 s | 1,800 | 17,994,500 | 17,990,000 | 10,000 | accepts |
| F: every tick blocks 5.0 s | 1,800 | 17,995,000 | 17,990,000 | 10,000 | accepts |
| G: every tick blocks 6.0 s | 1,800 | 17,996,000 | 17,990,000 | 10,000 | accepts |
| H: every tick blocks 4.0 s (a gap of exactly 1,000 ms to the next slot) | 3,600 | 17,999,000 | 17,995,000 | 5,000 | accepts |
| I: the radio hangs at every tick (2 s limit), then a block of 2.5 s | 1,800 | 17,994,500 | 17,990,000 | 10,000 | accepts |
| J: the last slot wakes 4,999 ms late | 3,600 | 17,999,999 | 17,999,999 | 5,000 | accepts |
| K: the last slot wakes 5,000 ms late | 3,599 | 17,990,000 | 17,990,000 | 5,000 | accepts |
| L: the first tick blocks 4.5 s (slot 1 is skipped) | 3,599 | 17,995,000 | 17,990,500 | 5,000 | accepts |

`RecordingSessionTest` in the same run: 16 tests, 0 failures, the two new ones among them. That the first new test
failed before the fix is the author's run, not mine; rows 5 to 7 of S2a showed the fault on the old code.

### 2. e99cab4 and e19cf25: the tests

- `F7StationTest` has two new recordings of one ride, Herzliya to the airport with 15 s without a tick from 352 m
  before the airport zone, forwards and backwards. Sn (S1) is the airport by F7 and moves inward to HaHagana.
  With the S2b switches on the merged code: mutant 1 fails the backwards test and one stored case, mutant 2 fails
  the forwards test and no stored case (finding 9). Both were live in S2b.
- Invariant 9 in `Invariants.check` is SPEC.md's new invariant: no sample in a zone of the ride's own from or to
  station, on the port's own unrounded positions and the merged bundle. `PropertyTest` runs it on every case.
- The count of stored cases is 850 in `FixtureTest` and `PropertyTest`. No assertion got weaker.

### 3. 92303de: SPEC.md and the model

**Does it say what S1-1 asked for? Yes.** F6 step 2 is the sentence S1 proposed, word for word, with one closing
clause added (invariants 3 and 9), and F7's last paragraph has "after every tick of the leg at the end and before
every tick at the start". `ends.py`, `clip`: `f7_touch` only names S1 or Sn, `a` is the leg's last tick in S1 and
`b` its first tick after `a` in Sn over all placed ticks, the 300 m test runs on the tick beside the cut and
moves the station inward. That is `StationClipper.clip` line for line.

The Android filter against every changed sentence (read; the last column is the stored case that holds it, all
of them match in my run):

| SPEC.md | Android | Follows | Stored case |
|---|---|---|---|
| F6 step 2 and F7's last paragraph | `StationClipper.clip`, `touchedByF7` | yes | `e-stationclip-*` (8) |
| Section 2: a path's length is added up in doubles from node to node, from its start | `TrackGraph.shortestPath`: `dist[v] = du + w`, the step gets `dist[dst]` | yes | `e-mutant-two-paths-of-equal-length` |
| Junction sign: the latitude of `a_m` on line a for both ways of travel | `ProgressCounter.junctionSign`: scale at `(j.a, j.aM)`, one value stored under both orders | yes | `e-f5-junction_sign_*` (2) |
| A junction listed twice: the later entry counts (the author's own sentence) | the table is filled in bundle order and a later entry overwrites both keys, as in the model's `junction_sign` | yes | none, and none can exist yet: no geometry lists a junction twice. Read only |
| F7 step 2: tunnel lengths in one plain sum, stretches in travel order, tunnel ranges in bundle order (the author's own sentence) | `TrackGraph.openLength`: one running `tunnel` over `step.stretches` and each line's `tunnels` as read, then `length - tunnel`; used by `UndergroundExtension` and `NearStations` | yes | `e-f7-tunnel_lengths_added_in_bundle_order-over` |
| F7 step 4: the speeds in tick order in a plain sum | `speeds.sum()` on the moving fixes in tick order, a plain loop in Kotlin | yes | `e-f7-mean_speed_added_in_tick_order_*` (2) |
| F10: too long and too short is `too_long` | `PrivacyFilter.minimum`: the `too_long` test first | yes | `e-f10-too_long_and_too_short-over` |
| Invariant 9 | `Invariants.check` | yes | every case |

### 4. The run

`PRIVACY_CASES_DIR=/tmp/legsios-gen/airport/cases`, tasks `:core-privacy:test` (`PropertyTest`, `FixtureTest`,
`F7StationTest`), `:core-privacy:mut1`, `:core-privacy:mut2`, `:core-recorder:testDebugUnitTest`
(`RecordingSessionTest`, `S3ProbeTest`). BUILD SUCCESSFUL in 10 min 54 s.

| What | Result |
|---|---|
| Stored cases | 850 of 850 match |
| Generated airport set (500 recordings and 141 variants of them, every one with an airport end; 475 with F7 at one end, 67 at both) | **641 of 641 match the fixed model**, 283 with rides |
| Properties on the generated set (invariants 1 to 9, NI-1 to NI-4) | 0 failures |
| Properties on the stored cases | 0 failures, 603 with rides |
| `F7StationTest` | 5 tests, 0 failures |
| Mutant 1 | 2 of 6 tests fail: the new unit test and `FixtureTest` (1 stored case) |
| Mutant 2 | 1 of 6 tests fails: the new unit test. 850 of 850 stored cases still match |
| `RecordingSessionTest` | 16 tests, 0 failures |

By `/tmp/legsios-gen/cmp.log` (not my run) the model before 92303de differs on 54 of the 500 recordings and the
fixed model on none, so this set does tell the two rules apart.

## How to run the S1 checks again

```
V=/home/razamit/Projects/.worktrees/ReceptionMonitor/fix3-w02-geometry/tools/privacy_ref/.venv/bin/python
cd docs/reviews/W11-leg-port-tests
$V -B gen_s1.py /tmp/x/fam 1500 600000 family      # recordings, the model's result, the truth
$V -B hand_s1.py /tmp/x/hand                        # h1, h2, h3 and what the model publishes
# the port: copy android/ and schema/ to /tmp, add ProbeTest.kt to core-privacy's tests and to its
# build.gradle.kts the line  System.getenv("PROBE_DIR")?.let { systemProperty("probeDir", it) }  then
PROBE_DIR=/tmp/x/fam flock /tmp/rm-heavy.lock ./gradlew --no-daemon --max-workers=2 :core-privacy:test --tests '*ProbeTest*'
$V -B check_s1.py /tmp/x/fam                        # T, Z, I3, J, G for both filters, the differences
$V -B family.py /tmp/x/fam                          # the legs the port keeps and the model drops
$V -B compare_amended.py /tmp/x/fam                 # the port against F6 from the amended text
$V -B show_leg.py /tmp/x/fam/s600061.json           # the F6 view of one case
$V -B fixtures_amended.py                           # the amended model on the 836 stored cases: 0 changed
```

The copy with the results of this review is `/tmp/w11rev` (cases in `cases/`, logs beside them).

The S2a probes (they assert nothing and write `/tmp/w11rev/s2a/recorder.txt` and `privacy.txt`): copy
`MaxDurationProbeTest.kt` to core-recorder's `src/test/kotlin/.../recorder/session/` and `S2aProbeTest.kt` to
core-privacy's tests in the copy, then

```
flock /tmp/rm-heavy.lock ./gradlew --no-daemon --max-workers=2 :core-privacy:test --tests '*S2aProbeTest*' \
  :core-recorder:testDebugUnitTest --tests '*MaxDurationProbeTest*'
```

The S2b mutants: `python3 mutants_s2b.py apply <copy of android>`, the Gradle line in that file's head, then
`python3 mutants_s2b.py report <copy of android>`.

The S3 run, in a copy with the mutants applied (the recorder probe is `/tmp/w11s3/android/core-recorder/src/test/kotlin/.../recorder/session/S3ProbeTest.kt`,
`MaxDurationProbeTest.kt` with twelve more recordings; results in `/tmp/w11s3/out`):

```
PRIVACY_CASES_DIR=/tmp/legsios-gen/airport/cases flock /tmp/rm-heavy.lock ./gradlew --no-daemon --max-workers=2 --continue \
  :core-privacy:test --tests '*PropertyTest*' --tests '*FixtureTest*' --tests '*F7StationTest*' \
  :core-privacy:mut1 --tests '*F7StationTest*' --tests '*FixtureTest*' \
  :core-privacy:mut2 --tests '*F7StationTest*' --tests '*FixtureTest*' \
  :core-recorder:testDebugUnitTest --tests '*RecordingSessionTest*' --tests '*S3ProbeTest*'
```

## Not checked

- No phone: the time of `PhonePrivacy.load()` and of a filter run, and how long a binder call can block, are
  from a server JVM or from reading.
- What the rider sees was read in the strings and the Compose code, not on a screen.
- Mutant 4 as equivalent: an argument, no run on generated recordings.
- The mutants did not run against `PropertyTest` or the generated sets.
- `core-upload` and `app` tests were not run by the reviewers (the author ran `core-upload`).

- The author's numbers: 836 of 836, the 5,710 generated cases, the 41 mutants and the timing were not run again.
- The two families on a synthetic bundle (a station with two `on` entries, a loop in the track). Only the real
  bundle and the airport were drawn.

From S3:

- iOS (W19) against the new F6 step 2. The author read its tick loop for S2a-1 (no fault there); I read neither.
- The author's last run of the six modules (7a6f463: 440 tests, 0 failures) was not repeated. From it I ran
  three classes of core-privacy and `RecordingSessionTest`. `app`, `core-upload`, `core-model` and `core-nettest`
  were not run by any reviewer.
- The field APK itself: no release build, no release unit tests, no phone.
- That the airport set holds the fixed model's answers is from its manifest and `cmp.log`; I did not run the model.
  The model's own tests (`tools/privacy_ref/tests`) and its other changed files (`synth.py`, `properties.py`,
  `edge_round6.py`, the generators) were not read or run.
- The author's mutants 9 and 10, and mutants 3 to 8 on the merged code.
- "The later entry counts" for a junction listed twice: read in both codes, no geometry has one, so no run.
- `aTickThatAStallCarriesTo5HoursIsNotStored` on the code before the fix (the author's run).
