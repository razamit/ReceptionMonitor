# W19 leg port: the third W04 fix round on the iOS filter

Branch `port-legs-ios`, from 7510af9. The iOS filter (`ios/ReceptionCore/Sources/ReceptionPrivacy`)
now follows `schema/privacy/SPEC.md` with items 1 to 12 of "Changes the platform filters must
follow (Android W11, iOS W19), third round" in `docs/reports/W04.md`, and ships geometry
2026-12-20.3. Written from the spec, with the Python model for the open points below. The
Kotlin port was not read. No fixture, model, SPEC.md or params.json changed.

Status: done. S1 is the port, S2 the generated sets, the mutants and F10.

## Items

Paths are under `Sources/ReceptionPrivacy/`.

| Item | Where | What was unclear |
|---|---|---|
| 1 params | `Input/FilterParams.swift`: `f5TrackStop*`, `f6SamePlace` (`[[String]]`), split 180 | nothing. `c7_max_slow_stretch_s` is not a filter value; only the invariant test reads it |
| 2 track stop | `Rules/TrainStretchCutter.swift`: `pieces`, `trackStop` | nothing |
| 3 rule 1, split tick | `Rules/LegBuilder.swift`: `reversal` | nothing, but see the note below |
| 4 rule 2, station stop | `Rules/LegBuilder.swift`: `stationStop` | nothing |
| 5 progress P | `Rules/ProgressCounter.swift`: `advance`, `crossingSign`; `Geometry/JunctionSigns.swift`; `Geometry/TrackGraph.swift`: `Step.visits`, `path`; the F7 heading in `UndergroundExtender.extend` | see 1 and 2 below |
| 6 same place | `Geometry/SamePlace.swift`: `samePlace`, called once in `PrivacyFilter.init` | see 3 |
| 7 invariant 7 | `Tests/ReceptionPrivacyTests/RideShape.swift`: `slowStretchS` | nothing |
| 8 fixtures | `FixtureTests` expects 826 cases (836 since the merge of main) | nothing |
| 9 NI-4 span | no change | nothing |
| 10 time of a fix | no change: every rule but F1 already used `RunFix.tMs`, the tick's time | nothing |
| 11 past a line's end | `TrackGeometry.Line.point(at:)` clamps the point only; it did before, now it says so | nothing |
| 12 F7 profile | `Rules/UndergroundExtender.swift`: `profileM`; invariant 8 in `RideShape.swift`: `extensionSteps` | nothing |

Item 3: the loop keeps the earliest of the farthest fixes (`>`), then takes the later of that
tick and G's last fix. With "the latest wins" (`>=`) a tied fix of the way back would win, and all
826 stored cases of that time still pass (run as a mutant: 826 pass, the new test fails with (6,181)
and (182,437)). `TurnTieTests.theEarliestOfTheFarthestFixesWins` holds it:
`e-turntie-nahariya` with two slow and two fast fixes past the line's end before the way back. The legs are (6,178) and (181,437).

Geometry .3: the bundle is copied to `Resources/phone_bundle.json`, and `PropertyTests` and
`ReceptionUploadTests/ChunkBuilderTests` name .3 as the header value.

`LegBuilder.legs` and `UndergroundExtender.extend` take the classified ticks as one value
(`ClassifiedTicks`), because the track stop needs F1's verdict per tick too.

## Where the text was open, and what the model does

1. **Equal distances in the path search.** SPEC.md says which of two equal paths wins, not in which
   order nodes at one distance are settled. The model takes line order, then chainage. The port
   now does the same (before: the order in which the nodes were made).
2. **A path "that leaves F along L in its heading" when F lies exactly at a junction or at the
   station's `m`.** The model does not cross the junction at once and does not count a path of no
   length. The old port allowed both in some headings. It follows the model now
   (`GeometryRuleTests.aHeadingLeavesAlongTheLineAlsoFromAJunction`). No stored case has it.
3. **Carried zones as an F7 goal.** SPEC.md step 2 says "the station's `(line, m)`", and F6 says a
   carried zone is a zone "like any other". The model aims at every `on` entry; the old port left
   out the carried ones. Now it takes all. No underground station of .3 has a carried zone, so
   nothing changes today.
4. **Junction sign, travelling from b to a.** SPEC.md takes `kx` and `ky` at the point on a, the
   bundle's first line. The model takes them at the line the train comes from. The port follows
   the text. The two points lie at one place, so only a dot product of almost 0 could tell.

## Differences from the model

- **F10, more than 3,600 samples and ends under 5 km apart: changed in S2.** The port said
  `too_short`, the model says `too_long`. SPEC.md gives both outcomes and lists `too_short` first,
  without saying which wins. `Output/RideWriter.swift` now asks for `too_long` first, as the model
  does. No ride comes out either way, only the note in `legs` differs, and no stored case has it.
  `RideLimitTests.tooManySamplesComeBeforeTooLittleTrack` holds it: 3,601 and 3,600 samples over
  4,999 m and over 5,100 m give `too_long`, `too_short`, `too_long`, `kept`, the same four outcomes
  the model gave on the same recordings.
- **The latitude in the junction sign (open point 4): left as it is.** It is decided elsewhere.

## Tests

- **Before the port** (7510af9 with the .3 bundle and the count set to 826, in a copy):
  `everySharedFixtureMatches` fails 200 of 826: 71 generated, 29 `e-stationstay`, 24 `e-f7`,
  23 `e-f5`, 18 `e-trackstop`, 10 `e-f7run`, 8 `e-junction`, 7 `e-mutant`, 5 `e-turntie`,
  2 `e-zone-end`, 2 `e-f6`, 1 `e-recheck`.
- **After it**: 826 of 826 on the first run.
- **Whole Swift package, S1**: 108 + 37 + 19 + 69 + 35 = 268 tests pass. In the privacy target:
  invariants 1 to 8 and determinism on all 826 cases, NI-1 to NI-3 on the generated cases with a
  ride, NI-4 on 669 rides with 0 failures, the app path and the upload bytes.
- The first full run in S1 had one failure outside the privacy target:
  `OnlyFilterOutputTests.fixtureSetIsLoaded` counts the generated cases (300, 118 with a ride). The
  fixture files hold 320 and 140 (item 8), so the two numbers moved.
- `TurnTieTests` (1), for item 3: see "Items".
- New unit tests, `GeometryRuleTests` (3): what `samePlace` does with ids the bundle lacks, with an
  underground member and with bundle order (today's one group shows none of these); the heading at
  a junction (open point 2); the junction sign in both directions.

The command, through `flock /tmp/rm-heavy.lock`:
`docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v "$PWD":/src -w /src swift:6.4 swift test --package-path ios/ReceptionCore --jobs 4`

## S2: generated sets

The eight sets in `/tmp/rm-seeds/<base>/`, mounted read only, made with the model and `filter`
params of this branch (compared by diff in S1). Each run checks the expected result, invariants 1
to 8, determinism, NI-1 to NI-3 on the changed recordings and NI-4 on every ride. Run after the
F10 change, with `PRIVACY_PROPERTY_DIR` and `--filter PropertyTests/generatedPropertyCases`.

| Base | Cases | Changed recordings (NI-1 to 3) | Rides (all with NI-4) | Failures |
|---|---|---|---|---|
| 102300000 | 500 | 225 | 249 | 0 |
| 113900000 | 500 | 198 | 219 | 0 |
| 127400000 | 500 | 216 | 248 | 0 |
| 135800000 | 500 | 213 | 242 | 0 |
| 146200000 | 500 | 216 | 244 | 0 |
| 158700000 | 500 | 216 | 245 | 0 |
| 164900000 | 500 | 219 | 246 | 0 |
| 179500000 | 500 | 207 | 232 | 0 |
| **Sum** | 4000 | 1710 | 1925 | 0 |

## S2: mutants

`docs/reports/W19-tests/mutants.py` puts one port mistake at a time into a copy and runs the 826
stored cases and the small unit tests. 20 mutants: 18 fail at least one stored case. The other two
pass all 826 and fail a unit test. None survives.

After the merge of main `i3-latest-wins` ran again: of the 836 it fails the two new cases
`e-turntie-nahariya-second-visit-past-the-end` and `-way-back-starts-past-the-end`, and the unit test.

| Mutant | Stored cases that fail | Unit test that fails |
|---|---|---|
| i2-sum-not-reset-in-station | 2, such as `e-f5-track_stop_sum_starts_again_at_a_station-over` | none |
| i2-train-steps-add-to-sum | 1, such as `e-mutant-fix-without-speed-before-a-long-stop` | none |
| i2-no-ceiling-40m | 1, such as `e-f5-track_stop_40m-over` | none |
| i2-off-fixes-not-seen | 2, such as `e-f5-track_stop_band_fix-over` | none |
| i3-no-tick-before | 5, such as `e-f5-reversal_turn_without_fix-over` | none |
| i3-no-floor-at-g-last | 8, such as `e-f5-track_stop_other_direction-over` | `theEarliestOfTheFarthestFixesWins` |
| i3-latest-wins | none | `theEarliestOfTheFarthestFixesWins` |
| i4-old-rule-all-in-one-station | 39, such as `e-f5-station_stay_180s_last_fix_3s_old-over` | none |
| i4-180s-splits | 5, such as `e-f5-station_stay_180s_last_fix_3s_old-at` | none |
| i4-last-station-wins | 1, such as `e-mutant-two-long-stays-split-in-the-first` | none |
| i5-no-turn-off | 14, such as `e-f5-turn_off_100m_from_the_new_line-over` | none |
| i5-step-without-0m-lines | 1, such as `e-trackstop-recheck2-seed-14488000` | none |
| i5-sign-always-plus | 28, such as `e-junction-change-hamifratz` | `junctionSignFollowsTheTwoLines`, `theEarliestOfTheFarthestFixesWins` |
| i5-heading-from-g | 1, such as `e-mutant-turn-off-before-the-airport` | none |
| i6-no-merge | 8, such as `e-junction-change-hamifratz` | none |
| i6-last-id | 11, such as `e-junction-change-hamifratz` | `samePlaceMergesAGroup` |
| i11-position-clamped | 1, such as `e-line-end-tick-before-the-junction` | none |
| f10-short-first | none | `tooManySamplesComeBeforeTooLittleTrack` |
| i12-lesser-of-two | 80, such as `e-f6-f7_end_within_300m-under` | none |
| i12-no-zero | 2, such as `e-f7run-shorter-than-braking-arrive` | none |

`i2-sum-not-reset-in-station` leaves out the reset of the track stop sum, `i4-180s-splits` lets a
stay of exactly 180 s split, `i12-no-zero` drops the 0 of a run shorter than the braking distance;
the script holds the exact text of each.

## Whole Swift package, at the end

Run once, on this branch after the merge of main at c7e9ea4 (ten new stored cases, no rule
changed, three sentences in SPEC.md that the port already follows; `schema/`, `tools/` and
`docs/reviews/` are those of main). `FixtureTests` expects 836 now. No change to the filter was
needed.

- 836 of 836 stored cases, the ten new ones included, on the first run.
- 108 + 37 + 20 + 69 + 35 = 269 tests pass, exit 0. NI-4 on 678 rides, 0 failures.

The generated sets and the 20 mutants ran just before the merge, on the same filter code and with
the 826 cases of that time.

## Left

Nothing in this package. SPEC.md F10 does not say which outcome wins when both apply; one sentence
there and a stored case would hold it for both platforms.

# F6 with F7: F7 only names the end station (2026-12-24)

Branch `port-legs-ios`, after the merge of `w04-f6-station-clip` (35126e0). The sections above are
from before it. The fault: when F7 applied at an end and none of its ticks lay in its station, the
filter cut beside the extension tick and published the leg's own ticks inside that station's zone.

| Port list item | Where | Change |
|---|---|---|
| 1 cut | `Rules/LegPlacer.swift`, `StationClipper.clip` | F7 only names S1 or Sn (`touchedByF7`). The cut is the leg's own ticks in that station's zone, and the 300 m loop runs as for any station. `aTick` and `bTick` are gone: nothing read them, NI-4 takes its span from `PrivacyFilter.span` |
| 2 junction sign | none | read again: the latitude is that of `a_m` on line a both ways, and a later entry of the same junction overwrites the earlier one |
| 3 path length | `Geometry/TrackGraph.swift`, `Step.length` | the path's sum from node to node; on one line `abs(m2 - m1)` |
| 4 plain sums | `Geometry/NearStations.swift`, `withinReach`; `TrackGeometry.tunnelLengths` | one running sum of tunnel lengths. The speeds were a plain sum in tick order already |
| 5 F10 | none | `too_long` came first already |
| Tests | `RideShape.swift`, `inOwnEndZone`; `FixtureTests` | invariant 9 with 0.01 m to spare at the zone ends; 850 cases |

Two unit tests in `GeometryRuleTests` hold items 3 and 4, on lengths whose last bit differs:
`aPathIsAddedUpFromNodeToNode` and `tunnelLengthsAreOneRunningSum`.

**S1 results**

- Old filter on the 850 cases: 6 fail, all `e-stationclip-*`: `fix-back-out` and `stand-at-the-stop`,
  each with its mirror, `seed-600061` and `seed-600206`. The other 8 new cases pass on it.
- New filter: 850 of 850 on the first run.
- Whole Swift package, the command under "Tests": 108 + 41 + 22 + 69 + 35 = 275 tests pass, exit 0. NI-4 on 689
  rides, 0 failures.

**S2: generated sets, made with the fixed model** (in `/tmp/legsios-gen`, not kept in git). The eight
sets in `/tmp/rm-seeds` are from the old model and were not run again. Same checks per case as above, now
with invariant 9.

| Set | Cases | Changed recordings (NI-1 to 3) | Rides (all with NI-4) | Differences and failures |
|---|---|---|---|---|
| `gen.platform_cases --count 500 --seed-base 231700000` | 500 | 213 | 245 | 0 |
| `W19-tests/airport_set.py write OUT 500 947300000` | 500 | 141 | 158 | 0 |

The airport set holds only recordings in which F7 applied: 475 legs at one end, 67 at both, 120 kept rides
with F7. The model of e99b532 answers 54 of these 500 otherwise, and none of the 500 of
`platform_cases`: the ordinary set does not show this fault, the airport set does.

**S2: mutants** (`mutants.py`, on the 850 cases and the unit tests; the three `f6-` ones also on the invariants).
None of the 5 survives. The 20 older mutants were not run again.

| Mutant | Stored cases that fail | Test that fails besides |
|---|---|---|
| f6-start-cut-at-extension (the old cut) | 4, such as `e-stationclip-stand-at-the-stop-leave` | invariants, on the shared cases |
| f6-end-cut-at-extension (the old cut) | 2, such as `e-stationclip-stand-at-the-stop-arrive` | invariants, on the shared cases |
| f6-f7-named-last (a tick of the leg names S1 before F7) | 2, such as `e-stationclip-through-and-back-leave` | none |
| f7-tunnel-sum-per-stretch | none | `tunnelLengthsAreOneRunningSum` |
| step-length-of-stretches | none | `aPathIsAddedUpFromNodeToNode` |

The filter did not change after the whole package ran in S1. Left: nothing in this package.

# Review finding S2-1 and ticket 0046: Sn moves inward (2026-12-24)

After the merge of main (Android port, fixed model; no conflicts). Tests only, no product code changed.

- `F7StationTests` (6): the review's `stationCases` as real tests, with the rides the model gives.
- Stored case `e-stationclip-far-before-the-zone-arrive` (the review's `farFromTheZone`), written by
  `gen.make_fixtures`. 850 to 851 cases (320 generated, 531 edge). In git only the new file and the manifest
  changed. The count is 851 in `FixtureTests` (Swift), `FixtureTest` and `PropertyTest` (Android). The model
  asserts no fixed count. `schema/fixtures/ingest` is not touched.

The reviewer's switches (`mutants_s2.py`), in a copy under /tmp, on the 851 cases and the six tests. With every
switch off all pass.

| Mutant | Unit test that fails | Stored case that fails |
|---|---|---|
| 1, S1 does not move inward | `theFirstStationMovesInwardWhenTheTickAfterItIsFar` | `e-stationclip-seed-600061-f7-at-both-ends` |
| 2, Sn does not move inward | `theLastStationMovesInwardWhenTheTickBeforeItIsFar` | the new case |
| 3, no 300 m test once F7 named Sn | `theLastStationMovesInwardWhenTheTickBeforeItIsFar` | the new case |

One run each: `make_fixtures --check` "fixtures match: 868 files"; `pytest -q tests/test_fixtures.py` 552 passed, and
`test_station_clip` 25 passed (the other model tests were not run); whole Swift package 108 + 41 + 28 + 69 + 35 = 281
passed, NI-4 on 690 rides with 0 failures; Android `:core-privacy:test --tests '*FixtureTest*'` 1 passed, 851 cases.
Not run: Android's `PropertyTest`, where only the count changed.
