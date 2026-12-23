# W11 report: port of the leg rule, the F7 profile and geometry 2026-12-20.3 (Android)

Branch port-legs-android, from 7510af9 (2026-12-23). Source: SPEC.md, the port list in
docs/reports/W04.md ("third round", items 1 to 12) and the adoption steps in
docs/reports/W02.md. How the filter and its tests are built: docs/reports/W11.md.

Status: S1 done. S2 (generated sets, mutants, timing) is open, see "Left".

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
| 8 fixtures | tests | 826 cases; no change to the loader |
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

## What still differs from the model

- **Junction sign**: the text takes the scales at the latitude of `a_m` on line a, for both ways over
  the junction. The model takes the latitude on the line the step comes from. The lines run along
  each other at every junction (W04 asks for a cosine above 0.9), so the sign is the same.
- **F6 step 2 with F7**, "no tick lies in its station": all placed ticks of the leg here, the extension
  ticks only in the model. Known since the first port (docs/reports/W11.md); no stored case shows it.
- The lengths of a path are added up from node to node as in the model, but for one F7 target at a time,
  where the model puts all targets into one graph. That can move the last bit of a length.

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

## Left (S2)

- The eight generated sets, `/tmp/rm-seeds/<base>/cases`, 5,700 files or so with the NI variants. They
  were made with the same model files and filter params as this branch. At 0.36 s per case (the property run above) about 35
  minutes in all.
- Mutants for items 2 to 6, 11 and 12, each against the stored cases (item 3 has the one above, which
  the stored cases do not catch; it needs another that they do).
- Timing of the filter on the longest stored recording: `e-f10-max_ticks_3600-over` (3,632 ticks,
  synthetic bundle), and on the real bundle `g0007` (3,600 ticks, one ride).
