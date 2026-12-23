# W19 leg port: the third W04 fix round on the iOS filter

Branch `port-legs-ios`, from 7510af9. The iOS filter (`ios/ReceptionCore/Sources/ReceptionPrivacy`)
now follows `schema/privacy/SPEC.md` with items 1 to 12 of "Changes the platform filters must
follow (Android W11, iOS W19), third round" in `docs/reports/W04.md`, and ships geometry
2026-12-20.3. Written from the spec, with the Python model for the open points below. The
Kotlin port was not read. No fixture, model, SPEC.md or params.json changed.

Status: S1 done. S2 (generated sets, mutants): see the end.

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
| 8 fixtures | `FixtureTests` expects 826 cases | nothing |
| 9 NI-4 span | no change | nothing |
| 10 time of a fix | no change: every rule but F1 already used `RunFix.tMs`, the tick's time | nothing |
| 11 past a line's end | `TrackGeometry.Line.point(at:)` clamps the point only; it did before, now it says so | nothing |
| 12 F7 profile | `Rules/UndergroundExtender.swift`: `profileM`; invariant 8 in `RideShape.swift`: `extensionSteps` | nothing |

Item 3: the loop keeps the earliest of the farthest fixes (`>`), then takes the later of that
tick and G's last fix. With "the latest wins" (`>=`) a tied fix of the way back would win, and all
826 stored cases still pass (run as a mutant: 826 pass, the new test fails with (6,181) and (182,437)). `TurnTieTests.theEarliestOfTheFarthestFixesWins` holds it
until a stored case does: `e-turntie-nahariya` with two slow and two fast fixes past the line's end
before the way back. The legs are (6,178) and (181,437).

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

## A difference from the model that is left

F10 on a leg with more than 3,600 samples whose ends are under 5 km apart: the port says
`too_short`, the model `too_long`. SPEC.md lists `too_short` first. No ride comes out either
way, only the note in `legs` differs, and no stored case has it. It is older than this port.

## Tests

- **Before the port** (7510af9 with the .3 bundle and the count set to 826, in a copy):
  `everySharedFixtureMatches` fails 200 of 826: 71 generated, 29 `e-stationstay`, 24 `e-f7`,
  23 `e-f5`, 18 `e-trackstop`, 10 `e-f7run`, 8 `e-junction`, 7 `e-mutant`, 5 `e-turntie`,
  2 `e-zone-end`, 2 `e-f6`, 1 `e-recheck`.
- **After it**: 826 of 826 on the first run.
- **Whole Swift package**: 108 + 37 + 19 + 69 + 35 = 268 tests pass. In the privacy target:
  invariants 1 to 8 and determinism on all 826 cases, NI-1 to NI-3 on the generated cases with a
  ride, NI-4 on 669 rides with 0 failures, the app path and the upload bytes.
- The first full run had one failure outside the privacy target:
  `OnlyFilterOutputTests.fixtureSetIsLoaded` counts the generated cases (300, 118 with a ride). The
  fixture files hold 320 and 140 (item 8), so the two numbers moved.
- `TurnTieTests` (1), for item 3: see below.
- New unit tests, `GeometryRuleTests` (3): what `samePlace` does with ids the bundle lacks, with an
  underground member and with bundle order (today's one group shows none of these); the heading at
  a junction (open point 2); the junction sign in both directions.

The command, through `flock /tmp/rm-heavy.lock`:
`docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v "$PWD":/src -w /src swift:6.4 swift test --package-path ios/ReceptionCore --jobs 4`

## Left

S2, not started except for the one mutant above:

- the eight generated sets in `/tmp/rm-seeds/<base>/`, one run each with
  `-e PRIVACY_PROPERTY_DIR=/props -v /tmp/rm-seeds/<base>:/props:ro` and
  `--filter PropertyTests/generatedPropertyCases`. They were made with the model and `filter` params
  of this branch (compared by diff);
- mutants for items 2 to 6, 11 and 12: 18 more are written in `/tmp/rm-ios-port/mutants.py`, not run.
