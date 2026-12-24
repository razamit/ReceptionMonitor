# Review of W19-leg-port: the leg rule, the F7 profile, geometry 2026-12-20.3 and the F6 station clip on iOS

Reviewer: fresh helper (Fable 5.2, high), 2026-12-24. Branch `port-legs-ios` at da62ccf, diff
`git diff main...HEAD -- ios`. Sources: `schema/privacy/SPEC.md` of this branch, decisions 30 and 34, the port
lists in `docs/reports/W04.md`, the author's report `docs/reports/W19-leg-port.md`, and the Android review
`docs/reviews/W11-leg-port-review.md` (branch `port-legs-android`) for where such ports go wrong.

Status: **S1 done. S2 (recorder change of ticket 0041, the 5 hour limit, weaker tests, mutants) and S3 (overall
verdict) not started.** The first reviewer stopped after S1 at the context guard; the handoff names the next step.

No product code was changed. Scripts are in `docs/reviews/W19-leg-port-tests/`.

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

## Not checked (so far)

- S2 and S3: the recorder change e99b532, the 5 hour limit, whether a test got weaker, mutants of my own, the
  overall verdict.
- The Swift results were compared by the package's own pass rule (`PrivacyCases.mismatch`: legs, F7 station
  and mode, station pair, hour, duration, per sample tick, offset, source, `lat` and `lon` within 0.00001
  degrees, accuracy and speed), not `line` and `m` of the samples.
- My set has few F7 ends at the airport (6) and none where F7 names a station that the leg has fixes in; the
  author's airport set (500 cases, 54 that the old cut answers otherwise) and the six `e-stationclip-*` cases
  cover that, and I did not run the airport set again.
- No recording of mine is on a synthetic bundle: equal paths, a junction listed twice, zones that meet at one
  point and an underground station with two `on` entries were read, not run, beyond the stored cases.
- The author's numbers (4,000 and 1,000 generated cases, 25 mutants) were not run again.
- No Xcode and no device: the Apple-only code, the app and the run time on a phone.
