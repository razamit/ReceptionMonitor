# W11 report: port of the leg rule, the F7 profile and geometry 2026-12-20.3 (Android)

Branch port-legs-android, from 7510af9 (2026-12-23). Source: SPEC.md, the port list in
docs/reports/W04.md ("third round", items 1 to 12) and the adoption steps in
docs/reports/W02.md. How the filter and its tests are built: docs/reports/W11.md.

Status: S1 done. S2: done.

## Items

Paths are under `android/core-privacy/src/main/kotlin/com/rzailabs/receptionmonitor/privacy/`.

| Item | Where | Note |
|---|---|---|
| 1 params | `FilterParams.fromParamsJson` | the three track stop values and `f6SamePlace` (list of lists). `c7_max_slow_stretch_s` is read by the tests only (`CaseFiles.c7MaxSlowStretchS`), the filter does not use it |
| 2 track stop | `TrainStretches.cut`, `trackStop` | new file, F5 step 3 moved out of `LegSplitter`. The sum is set to 0 first, for every pair, then the train steps are tested, then the track stop |
| 3 reversal | `LegSplitter.reversalSplit` | tick before the turn when the turn is a fix of H only, and never before G's last fix. The earliest of tied fixes wins (`>`), then the later of it and G's last. `>=` instead passes all 826 stored cases; the unit test `ReversalTieTest` catches it |
| 4 station stop | `LegSplitter.stationStopSplit` | first and last fix per station from G's last to H's first; the station met first; compares `2 * t` with the sum |
| 5 progress | `ProgressCounter` (new), `RunBuilder.follow`, `TrackGraph.shortestPath`, `Step.visits` | orientation per fix (`OnFix.orientation`); the junction table is made once per filter; `Step.visits` holds the 0 m lines, `Step.stretches` does not. F7's heading is the orientation of F (`UndergroundExtension.extend`) |
| 6 same place | `GeometryBundle.samePlace`, called by `PrivacyFilter` | every rule gets the merged bundle. The invariant tests merge too |
| 7 invariant 7 | test `RideMotion.slowStretch` | with the end at a fast gps fix, not plain C7 |
| 8 fixtures | tests | 826 cases, 836 after the merge of main in S2; no change to the loader |
| 9 NI-4 span | none | as the list says |
| 10 time of a fix | none | every rule but F1 already used the tick's `t_ms` (`OnFix.tMs`) |
| 11 past a line's end | `GeometryBundle.pointAt` | the point was already clamped and the position not; now stated in the comment |
| 12 F7 profile | `profileDistance` in `UndergroundExtension.kt` | chosen by the time left. Invariant 8 is the test `RideMotion.f7Steps` |

Geometry: the build reads `schema/geometry/LATEST`, so it packs 2026-12-20.3 without a code change.
`ChunkBuilderTest` and `LocalStackE2eTest` now take the version from the stored case
(`TestRecording.toFilterInput`). `SplitTest` names 2026-12-20.2 as a header value only and stays.

New unit tests: `ReversalTieTest` (1), built from `e-turntie-nahariya` with two slow and two fast
fixes past the line's end before the way back. The rule gives the legs (6, 178) and (181, 353), the
`>=` mistake (6, 181) and (182, 353). A stored case for it is planned. `SamePlaceTest` (3), for what no stored case shows: the id, the place in the order
and the underground flag of a merged group whose first id is missing; a group the bundle knows under
one id; and that no F7 path leads from a position to itself.

## Where the text was unclear, and what I took from the model

- **F10, two outcomes at once**: the text does not say which wins for a leg with more than 3,600
  samples and less than 5,000 m. The old port said `too_short`, the model says `too_long`. Now as the
  model. Both drop the leg; no stored case has it.
- **F7 step 2, a station exactly at F**: the text asks for a path that leaves F. The old port gave a
  path of 0 m there, the model none. Now none.
- The rest of items 1 to 12 was clear. I read `legs.py`, `classify.py`, `geo.py`, `ends.py` and
  `properties.py` to confirm the reading of each, before writing.

## The three differences from the model (S2)

**1. Junction sign: the text and the port agree, the model does not, and no recording shows it.**
SPEC.md takes the scales at the latitude of `a_m` on line a. The model takes the line the step comes
from. The sign depends on the bundle only, so I computed it both ways for every junction of the three
real and all synthetic bundles: no sign flips. On the real bundles the cosine is at least 0.948 and
the two points are at most 0.00018 degrees of latitude apart, which moves the ratio of the scales by
about 2 in a million. Port unchanged.

**2. F6 with F7, "no tick lies in its station": both were wrong, the port now follows F7's last
paragraph.** It says that an applied F7 touches its station even when no extension tick lands in it,
if the outermost one is at most 300 m away. A phone that misses the ticks before the stop shows the
difference. Four recordings on line a1 and Ben Gurion Airport, now in `F7StationTest`:

| Recording | Model | Port before | Port now |
|---|---|---|---|
| Fixes in the airport zone, the last fix back outside it, then a gap in the ticks | keeps ticks 4 to 87, with samples inside the airport zone | 4 to 83, cut at the zone | as before |
| The same backwards (departure) | 1 to 84 | 5 to 84 | as before |
| Through the airport to Tel Aviv, 10 minutes without a tick, towards the airport again, a gap | `one_station`, no ride | a ride from the airport to Tel Aviv | as the model |
| The same backwards | `one_station`, no ride | a ride from Tel Aviv to the airport | as the model |

So F7 names S1 or Sn, and `a` and `b` stay the last and first tick in it when there is one. In the
first two rows the port still differs from the model on purpose: it publishes less, and the text asks
for that. On 60,000 random leg layouts of F6 alone (not whole recordings, a Python copy of the rule)
the new rule kept a ride where the model has none in 128. The one I read has F7 at both ends of a leg to
the same station and a jump of more than 300 m out of it in between: S1 then moves inward, as step 1
says. The old rule did it in 37.

**3. Path lengths: the text does not say how to add, the port now adds as the model does.** The
port added up the stretches, the model the edges from node to node. Of 120,000 random steps between lines
of the real bundle 9,061 had another last bit. It can only matter exactly at a limit. For the 5,000 m of
F10 208 of 151,697 random steps of 5,000 m differ, but a ride starts and ends within 300 m of a zone, and
of 6,894 such pairs of positions at 5,000 m none did. For the 300 m of F6, 151,674 random steps of 300 m: none. F7: of 1,229 qualifying paths
(a position every 25 m) none passes a node inside a stretch, so both sums are one difference. So I have
no recording on the real bundle where it shows. `Step.length` is now the model's sum; `StepLengthTest`
pins one step where the two sums differ.
"One target at a time" stays: a path to one target through the position of another lies in the zone of
that other station and does not qualify, and a second entry of the same station is farther than the first.

**Found on the way, not changed.** The model adds the speeds of F7 step 4 and the tunnel lengths with
Python's `sum`, which since Python 3.12 corrects its rounding. The port adds left to right. Of 20,000
random sets of 12 speeds 41 percent gave another last bit of v. It can matter only when D is within the last
bits of 1,200 s or of T. I did not find a recording for it (one setup tried).

### Sentences SPEC.md needs

- F6 step 2, instead of "When F7 applied at the end and no tick lies in its station, `b` is the tick
  after the last extension tick and Sn is that station, but only when": "When F7 applied at the end and
  none of its extension ticks lies in its station, Sn is that station, whichever stations other ticks
  touch, and `b` is the first positioned tick after `a` that lies in it, or the tick after the last
  extension tick when there is none, but only when". For the start: "S1 is that station and `a` is the last
  positioned tick that lies in it, or the tick before the first extension tick when there is none."
- Section 2, Step: "The length of a path is added up in doubles from node to node, from its start."
- F7 step 4: "Add the speeds in tick order, left to right, without a corrected sum." (The model must then
  change; or the text allows the last bit to differ.)

The model needs a change for 1 (the latitude) and for the first two rows of 2. iOS needs the same check for 2.

## Commands and results (S1)

`. ~/tools/env.sh`, from `android/`, each as
`flock /tmp/rm-heavy.lock ./gradlew --no-daemon --max-workers=2 ...`:

- Before the port (a copy of 7510af9 in /tmp, only the case count changed to 826),
  `:core-privacy:test --tests '*FixtureTest*'`: 200 of 826 cases fail: 71 generated, 29
  `e-stationstay`, 24 `e-f7-*`, 23 `e-f5-*`, 18 `e-trackstop`, 10 `e-f7run`, 8 `e-junction`, 7
  `e-mutant`, 5 `e-turntie`, 2 `e-zone-end`, 2 `e-f6-*`, 1 `e-recheck`.
- After it, first run: 826 of 826 match.
- `:core-privacy:test :core-upload:test --continue`: BUILD SUCCESSFUL. core-privacy 12 tests, 0
  failures, 1 skipped (generated cases, no `PRIVACY_CASES_DIR`): 826 of 826 stored cases match, and on
  the 826 cases (583 with rides) 0 property failures (invariants 1 to 8, NI-1 to NI-4), in 295 s.
  core-upload 74 tests, 0 failures, 2 skipped, `LocalStackE2eTest` among them, so its change is
  only compiled.
- `ReversalTieTest` was written after that run and ran alone with `SamePlaceTest`: 4 tests, 0 failures.
- The `>=` mistake in a copy in /tmp: 826 of 826 stored cases pass, `ReversalTieTest` fails.

Not run: the app module, core-model (its `Sample` tests are red here for ticket 0027), the end to end
test against a local stack.

## S2 results

**Generated sets.** All eight, 5,710 cases: 5,710 match the model, 3,433 with rides, 0 property failures
(725, 698, 716, 713, 716, 716, 719 and 707 cases for the bases 102300000 to 179500000). They ran in one
Gradle run in a copy in /tmp with the filter source of this branch plus the switches of the mutants, all off,
through the same `CaseComparison`, `Invariants` and `NonInterference` as `PropertyTest`.

**The ten new stored cases** of main (F5 rule 1, F4 and F7 gaps, the F7 profile over a junction): all pass
without a change to the port, 836 of 836.

**Mutants.** 41, each against the 836 stored cases and the unit tests. The number is the count of stored
cases that fail. 7a, 7b and 8 are the three readings of the section above.

| Mutant | Mistake | Stored cases | Unit test that fails |
|---|---|---|---|
| 2a | every pair of the leg adds to the track stop sum, train steps too | 1 |  |
| 2b | the sum is not reset at a station | 2 |  |
| 2c | the sum is reset only between two groups, not inside one | 1 |  |
| 2d | d to the line of F8a, not to the nearest track | 1 |  |
| 2e | no 40 m ceiling | 1 |  |
| 2f | each stop alone against the limit, no sum | 2 |  |
| 2g | a no fix tick with an accepted fix does not end the stop | 1 |  |
| 2h | the zones against a and b only, not all fixes between | 1 |  |
| 3a | no tick before when the turn is a fix of H | 5 |  |
| 3b | no max with G's last fix | 10 | `ReversalTieTest` |
| 3c | the latest of tied fixes | 2 | `ReversalTieTest` |
| 3d | tick before also for a fix that both groups hold | 0 | none: the same function, see below |
| 4a | the station met last | 1 |  |
| 4b | the middle tick by index | 0 | `StationStopTest` (new) |
| 4c | the later of two nearest ticks | 1 |  |
| 4d | >= 180 s | 5 |  |
| 4e | one unbroken visit only: a fix elsewhere starts it again | 6 |  |
| 4f | without G's last and H's first fix | 7 |  |
| 5a | no turn-off without a track | 14 |  |
| 5b | the turn-off without its speed test | 3 |  |
| 5c | the turn-off with only the first end off the other line | 2 |  |
| 5d | lines walked 0 m on are left out | 1 | `ReversalTieTest` |
| 5e | F7's heading with the orientation of G | 1 |  |
| 5f | every junction sign +1 | 30 | `ReversalTieTest` |
| 5g | the sign from the first 50 m of the two lines, not both sides | 0 | `JunctionSignTest` (new) |
| 5h | a step on the turn-off side test uses the wrong sign | 4 |  |
| 6a | no merge | 8 |  |
| 6b | the merged station has the zones of its first member only | 9 | `SamePlaceTest` |
| 6c | the merged station stands at the place of its first id | 0 | `SamePlaceTest` |
| 6d | underground only when the first member is | 0 | `SamePlaceTest` (new line) |
| 11a | the position clamped to its line's end, not only the point | 1 |  |
| 11b | an error for a position past the end | 1 | `ReversalTieTest`, `F7StationTest` |
| 11c | the zone against whole metres | 5 |  |
| 12a | the lesser of the two formulas | 85 |  |
| 12b | tau from the stretch's first tick | 103 |  |
| 12c | no 0 for the train that stands at F | 2 |  |
| 12d | departure: s counted from the station | 40 |  |
| 12e | v of step 4 in the profile of a fit | 11 |  |
| 7a | F7 sets no station when any tick of the leg lies in it (the port before) | 0 | `F7StationTest` |
| 7b | F7 sets the station and the cut by the extension ticks alone (the model) | 0 | `F7StationTest` |
| 8 | the length of a step is the sum of its stretches | 0 | `StepLengthTest` |

Five of the 38 for the items pass all stored cases. Four are caught by a unit test (4b, 5g and 6d by one
written for it now). 3d is the same function: a fix that G and H both hold is G's last fix, so "the tick before"
is raised to G's last fix by the maximum in the same rule. For 5g no junction of any stored bundle gives another sign.

**Timing** on this server (JVM 21, one thread, other work running), after the bundle was parsed; the filter
itself is made in 32 ms. No phone was measured.

| Recording | Ticks | First call | Median of the next 14 |
|---|---|---|---|
| `g0007`, real bundle, the longest there | 3,600 | 432 ms | 405 ms |
| `e-f10-max_ticks_3600-over`, synthetic bundle, the longest stored | 3,632 | 37 ms | 28 ms |
| made, 6 hours, params as shipped | 4,321 | 1 ms | under 1 ms |
| made, 6 hours, limit raised to 21,600 s | 4,321 | 506 ms | 490 ms |

A recording of 6 hours is over `max_recording_s` (18,000 s), so the shipped filter answers
`too_long_recording` and publishes nothing. With the limit raised in the test only it gives 6 rides, equal to
the model's.

**Last run**, on the merge of main: `:core-privacy:test :core-upload:test --continue`: BUILD SUCCESSFUL.
core-privacy 19 tests, 0 failures, 1 skipped (generated cases, no `PRIVACY_CASES_DIR`): 836 of 836 stored cases
match, 0 property failures on them (592 with rides). core-upload 74 tests, 0 failures, 2 skipped.

Not run in S2: the app module, core-model, the end to end test against a local stack, the model's own tests.

## Fixes after the review (2026-12-24)

Merged first, without a conflict: main (c574d09), then `w04-f6-station-clip` (35126e0). Findings are from
`docs/reviews/W11-leg-port-review.md`.

**S2a-1, the 5 hour recording that was lost.** `RecordingSession.tick` asks `reachedMaxDuration` again on the time it
is about to store. At 18,000,000 ms or later the tick is not stored and the recording ends with `MAX_DURATION`.

- The filter refuses a span of more than 18,000,000 ms (`>`, in ms, last tick minus first). The recorder stops at `>=`,
  counted from the start, which is never after the first tick. So the longest possible span is 17,999,999 ms.
- The server's 3,600 samples hold: slots 0 to 3,599 at most. Its `t_offset_s` limit of 18,000 holds too.
- Ticket 0041's rule is untouched. It runs before the tick; the new check only ends the loop.
- Two tests in `RecordingSessionTest`: a stall of 5.0 and 5.1 s inside the last tick, and one of 4.999 s, whose tick is
  stored at 17,999,999 ms. Before the fix (16 tests, 1 failed): the first failed at its 5.0 s step, with a last tick at
  18,000,000 ms; it did not reach the 5.1 s step. The second passed, as it should.
- **iOS does not have this fault** (`RecordingManager.tickLoop` on `port-legs-ios`, read, not run). It reads the clock once,
  checks that value against the limit and stores the same value; the radio is read after it.

**S1-2 and S2b-1, S1 or Sn moves inward.** The reviewer's switches on the 850 stored cases and the unit tests, in a
copy in /tmp. With every switch off all 850 match.

| Mutant | Stored cases that fail | Unit test that fails |
|---|---|---|
| 1, S1 named by F7 does not move inward | `e-stationclip-seed-600061-f7-at-both-ends` | `F7StationTest.theFirstStationMovesInwardWhenTheTickAfterItIsFar` (new) |
| 2, Sn named by F7 does not move inward | **none of the 850** | `F7StationTest.theLastStationMovesInwardWhenTheTickBeforeItIsFar` (new) |
| 9, F10 says too short before too long | `e-f10-too_long_and_too_short-over` | none |
| 10, the cut beside the outermost extension tick (the model's old rule) | 6 of the 8 `e-stationclip-*` | 4 in `F7StationTest`, and invariant 9 |

- The seeds could not give the Sn test: both move S1, and played backwards the model gives them `one_station`. The new
  recording is Herzliya to the airport with 15 s without a tick just before the airport zone. The model gives the
  same rides for it, both ways. A stored case for Sn is still missing, so no shared case pins it for iOS.

**Port list of W04.** The case count is 850. Invariant 9 is in `Invariants.check`, so `PropertyTest` runs it on every case.
With mutant 10 it reports 2 samples in each `fix-back-out` and 39 in `stand-at-the-stop-arrive`, as the review counted.

**S2b-3.** The stored case above holds F10's order, so no unit test was added.

**Last run**, on e19cf25 plus text, from `android/` under `flock /tmp/rm-heavy.lock`: `./gradlew --no-daemon
--max-workers=2 --continue :core-model:test :core-privacy:test :core-nettest:testDebugUnitTest
:core-recorder:testDebugUnitTest :core-upload:testDebugUnitTest :app:testDebugUnitTest`: BUILD SUCCESSFUL.

| Module | Tests | Failed | Skipped |
|---|---|---|---|
| core-model | 23 | 0 | 0 |
| core-privacy | 21 | 0 | 1 (generated cases, no `PRIVACY_CASES_DIR`) |
| core-nettest | 71 | 0 | 3 (`WorkerIntegrationTest`) |
| core-recorder | 130 | 0 | 0 |
| core-upload | 82 | 0 | 2 (`LocalStackE2eTest`, the generated client cases) |
| app | 113 | 0 | 0 |

850 of 850 stored cases match, 603 with rides, 0 property failures on them. Not run: release unit tests, the
generated sets, mutants 3 to 8, a phone.
