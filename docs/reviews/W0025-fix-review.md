# Review of the zone edge fix of the server re-check (ticket 0050)

Full review of a risky unit (privacy), by a fresh helper (Fable 5.2 High) that wrote none of it. Reviewed: the diff
`a60c0c8..c00f69f` of `supabase/migrations` and `tools/ingest_ref/ingest_ref`, against
`docs/plans/2026-12-24-server-recheck-zone-edge.md` ("the plan"), section 1 of `docs/plans/2026-12-23-server-recheck.md`
("the old plan") and `schema/privacy/SPEC.md` F4 to F9 with invariant 9. Own database: a local stack of this worktree at
`c00f69f`, all migrations applied.

Two bars: no ride that the unchanged filter can publish is refused, and the three gaps (zone edge, S1, J) are closed as far as
the plan says.

**State: stopping points F1 and F2a are written. F2b is started, not finished. There is no verdict yet.** So far: no
blocker, one should fix (finding 5, a stand within 3 m outside a zone's edge that the plan does not name), six notes.
Honest rides: 1,349 through the filter and the database, 1,329 pass. The other 20 hold two samples in one second, which C2
refuses before these rules run (finding 4); no ride whose offsets rise was refused. The context guard
spoke twice, once for each helper; the handoff names what is left.

## F1, point 1: the SQL against the plan's text

Read sentence by sentence, with the Python model beside it. "Seen" means run on the own database, "concluded" means read.

### Findings
None of the severity blocker or should fix in point 1.

1. **Note. The restart of the 480 s sum is written differently from the plan and the model, and is the same rule.** (concluded)
   `20261223300300_w0025_recheck_legs.sql` line 325: `if last_touch[part.a - 1] > stop_to`. The plan and
   `recheck_legs.py` look for the last gps sample in a grown zone before the part that lies in no earlier stop, and sum the
   stops that end after it. The SQL compares the last such sample of any kind with the end of the last stop only, and keeps a
   running sum. By induction over the stops both give the same sum: a touching sample after the last stop lies in no stop and
   empties the sum in both; one at or before the end of the last stop is either inside that stop or was already there when
   that stop was summed. `stop_to` null (no stop yet) and `last_touch[part.a - 1]` null (no touching sample before the part,
   or the part starts at the first gps sample) both give null, so no restart: the sum goes on, which is the strict side.
2. **Note. A stand step inside a visible moving group is never asked.** (concluded, as before this fix)
   `steps` keeps only steps with a part (`where k.p is not null`, line 274). A row of samples with a speed field of 8 or more
   that holds the first or last gps sample of the ride is a group of any length, so its steps are in no part: D1, D2 and H.2
   do not see them, and rule S does not either, because S is about a slow speed field. This needs a speed field that reads 8
   or more at rest, which no version of the filter invents. It is the known limit of ticket 0032, not a gap of this fix. It
   is written here because the plan's section 2 does not name it.

### What matches the plan
- **D1** (lines 167 to 169, 267 to 273): `only_station` is the one place that both samples touch (zones grown, any kept line),
  null with none or with two; `stand_in` asks `D <= max_gap`, not chain with a speed, and slow for certain by itself. A step
  without a path counts as slow, and the gap rule has refused the ride by then.
- **D2** (lines 285 to 298): the offsets of the gps samples held on every kept line in the shrunk zone, left out when the part
  is chain from end to end towards one end, and both offsets of every stand step. The greatest less the least per part and
  place, refused above `f5_station_stop_split_s`.
- **C and D, part 1 or part 2** (lines 302 to 337): only a part that is slow or held too long is tested as a track stop. A part
  that only has stand steps is not. A part that fails both is C when a row is slow, else D, and adds nothing to the sum. The
  loop no longer leaves at the first failure, so `stood` is filled for every part.
- **H.2** (lines 319 to 321): the places of a part's stand steps go to `stood` unless the part is a track stop with at most
  480 s of its own, without the sum. **H.1**: `filter_recheck_ends` now takes `position_tol_m` and not 10 m
  (`20261223300200_w0025_recheck_ends.sql` line 263).
- **S1** (`app.chain_length`, lines 57 to 59): step k has the outer sample k and the inner sample k + 1 of the arrays as
  given. From the start the arrays are in upload order, from the end both are reversed, and the speeds have one entry more
  than the steps (line 247). Checked by hand for the first and the last step in both directions: no off by one. `chain_end` is
  `m` less the count, so a count of 0 names no step.
- **J** (`app.position_step`, `20261223300150_w0025_ride_positions.sql` lines 86 to 87): a pair on two lines is skipped when
  both samples are gps and the later one keeps the line of the earlier one of that pair. Every caller gives the earlier sample
  first: the main query of `leg_recheck`, the gap rule at the ends, `slow_stretch_s`, and `filter_recheck_chain`, which walks
  inward and orders the two with `least` and `greatest`. Two gps samples are only ever given when they are next to each other.
  The filter's own pair is always among those that count: if the later fix were on another line while the server keeps the
  earlier fix's line for it, that line is at most 3.78 + 4 + 3 m farther from the raw fix than its own, below the 15 m of F8a,
  so the filter would have left it on the earlier line.
- **`finish_check`** (lines 433 to 443): the legs are asked first and `stood` goes to the ends. A ride that fails A0 gets an
  answer from the legs and is then refused by A0.
- **Null, empty array, error.** Concluded for each: a missing config value, no sample or a sample without an offset gives
  `failed = {C,D,F}` and `stood` null; `x.station_id <> all(null)` and `<> all('{a,null}')` are null, so no end station
  passes; `<> all('{}')` is true, which is the right answer for a ride that stood nowhere. `legs.failed = '{}'` is wrapped in
  `coalesce(..., false)`. A gps sample without a kept line gives a step without metres: C fails by the gap rule, and A0
  refuses the ride too. No division or array access in the new code can raise: `array_fill` runs only with two gps samples or
  more, and index 0 or `m` of an array gives null. I found no null, empty array or error that leads to acceptance.

## F1, point 4: the tests

### The changed assertions in 09, 16, 17, 18 and 19
None was loosened. Every change is a new signature or a stricter answer that the plan asks for:
- 09: a first sample 5 m inside the zone is now C3, and 2 m inside is added as the passing side.
- 16: H at 2.9 and 3 m in place of 9.9 and 10 m. Its helper hands the `stood` of `leg_recheck` to the ends and also to its own
  copy of rule H.
- 17: a slow first fix whose step was chain is now C (rule S), with the two cases without a speed added; a stay of 301 s
  2.9 m inside the zone is now D.
- 18: `chain_length` gets the speeds of the samples; four cases for the inner sample were added, at both ends of the arrays.
- 19: the two cases in which a stop's own fix near a zone started the sum again changed from passing to C.

### Does pgTAP 20 pass with the rule wrong?
By reading, each limit of the three rules has a passing and a refusing side in test 20, most of them both ways round: 180 and
181 s in four placements, 3.1 m before the zone, 480 and 481 s at the exit edge, 3 m inside for a track stop, 15 and 16 s for
a stand step, 25.9 and 26.1 m in 5 s, one or two stations, H.2 with the sum and without, S1 at 7.9 and 8 m/s and without a
speed, J in both orders of the two samples and for each mix of sources, and the wiring of `stood` through `rpc.finish_ride`.

**Seen: the six files pass on the own database** (`supabase test db`, one file at a time): 09 (30 assertions), 16, 17 (168),
18 (84), 19 (74) and 20 (145).

**Seen: five wrong rules of my own, each caught.** `W0025-review-tests/fix/pgtap_mutants.py` replaces one function inside a
transaction, runs the pgTAP files in it and rolls back. They are not the mutants of the plan's list. Without a change the
runner reports 0 failures in 20, 19 and 18.

| Wrong rule | Files run | Assertions that fail |
|---|---|---|
| the sum starts again at `last_touch[part.a]`, one sample late | 20, 19 | 20: 42, 59, 60. 19: 42 |
| `>=` in place of `>`: the last fix of a stop starts the sum again | 20, 19 | 20: 41. 19: 41 |
| H.2 asks the 480 s with the sum, not the part's own seconds | 20 | 59, 60 |
| every stand step gives its offsets, slow for certain or not | 20 | 29, 30, 44 |
| S1 takes an inner sample without a speed as slow | 20, 18 | 20: 55, 92, 93, 142. 18: 38, 39, 41, 42 |

3. **Note. One assertion of test 20 does not show what its comment says.** (seen) `20_recheck_zone_edge.test.sql` lines 83 to
   86, "D: 600 s to and fro over the edge without speeds at 8.8 m/s", with the comment "Fast steps at the edge add nothing".
   One sample of every step lies at 73,490 m, 39 m before the grown zone, so no step is a stand step by its place, fast or
   slow. With the fourth wrong rule above, in which a fast stand step counts, both directions of this assertion still pass.
   The rule is covered all the same, by assertions 29, 30 and 44. A to and fro inside the 6 m at the edge with a sample every
   2 s would test what the comment says.

## F2a, point 2: honest recordings at the places where the rules meet

`W0025-review-tests/fix/f2a_honest.py` builds recordings of a train, hands each to the unchanged filter
(`tools/privacy_ref`, no file of it changed in `a60c0c8..c00f69f`) and uploads every ride the filter publishes as a phone
would: 5 decimals, whole seconds, speed and accuracy on gps samples only. The database places the samples
(`app.ride_positions`) and answers with `app.leg_recheck`, `app.filter_recheck_ends` and `app.slow_stretch_s`, which is what
`app.finish_check` runs after C2. A ride counts as refused when a rule fails, when the ends find no pair of stations, or when
the pair is not the filter's. All three rules run on every ride.

**Seen: 1,349 published rides from 4,200 recordings, 1,329 pass. The other 20 all hold two samples in one second: 17 are
refused by rule F and 3 make `app.leg_recheck` raise (finding 4). No ride whose offsets rise was refused.** Seeds 11 and up, 200 recordings a run, geometry
2026-12-20.3. Every recording draws its own tick (250 ms to 15 s, with bursts of 250 to 900 ms in some, and another tick
during stands in three of ten), missing fixes, missing speeds on the way and in stands, noise along the track, a sideways
offset of up to 15 m and the direction of travel. A stand lasts, as the filter measures it, most often 0.5 to 14 s less
than 180 s in a zone or 480 s outside one, in 15 of 100 cases a little more, which the filter cuts.

The places:
- **hahagana**: Tel Aviv HaHagana, where `a1` (389 to 424 m) and `ayalon` (6,167 to 6,209 m) keep two lines inside the zone.
  A stand there between fast stretches, two stands in the zone, a stand beside the zone's edge, and rides that end or start
  at HaHagana after a long stand at the platform or in the two-line stretch. To and from Holon, the airport, Kfar Chabad
  and Lod Gane Aviv.
- **switch_a1**: the switch of `a1` and `lod` (`a1` 6,809 to 6,832 m with `lod` 0 to 18 m). A track stop before, in and
  after it, and in six of ten recordings a second stop in the same leg, together just under 480 s.
- **switch_coast**: the switch of `coast` and `east` (`coast` 76,364 to 76,386 m with `east` 0 to 21 m), the same, with the
  second stop also 0.3 to 4.5 m before the zones of Caesarea, Hadera West and Hadera East.
- **edges**: a station on the way on any line: a track stop that ends 1 m outside an edge, a stand 1 m inside one, both
  in one ride, two stands, two stops, and stops just outside the zones of the ride's own end stations. The distance to
  the edge is 1 m in two of three cases, else 0.2 to 4.5 m.
- **kiryat**: Kiryat Motzkin and Kiryat Haim: stands 1 m inside the facing edges, stops in the 207 m between them, and
  rides that end or start in one of the two with a stand in or before the other.

How many rides reached each rule. The counts come from the helpers of the Python model run on the positions the database
found; the answer itself is the database's.

| | edges | hahagana | kiryat | switch_a1 | switch_coast |
|---|---|---|---|---|---|
| rides | 241 | 312 | 290 | 245 | 261 |
| refused | 0 | 4 | 0 | 13 | 0 |
| model and database differ | 0 | 0 | 0 | 0 | 0 |
| model raises | 0 | 4 | 0 | 13 | 0 |
| database raises | 0 | 2 | 0 | 1 | 0 |
| tick under 1 s | 70 | 81 | 56 | 74 | 69 |
| tick 1 to 3 s | 78 | 124 | 98 | 102 | 90 |
| tick 5 to 7 s | 80 | 94 | 122 | 60 | 89 |
| tick 10 to 15 s | 13 | 13 | 14 | 9 | 13 |
| way as listed | 132 | 157 | 141 | 125 | 146 |
| the other way | 109 | 153 | 149 | 119 | 115 |
| J leaves out a pair | 6 | 164 | 0 | 143 | 204 |
| J makes a step slow for certain | 0 | 92 | 0 | 4 | 41 |
| J shortens a step | 5 | 160 | 0 | 140 | 178 |
| S ends the chain a step earlier | 107 | 146 | 93 | 186 | 220 |
| gps sample on two lines | 6 | 164 | 0 | 143 | 204 |
| held 150 s or more | 88 | 124 | 59 | 0 | 9 |
| held 170 s or more | 68 | 79 | 38 | 0 | 4 |
| part asked as a track stop (C.2) | 67 | 47 | 26 | 232 | 251 |
| part with a sample within 3 m of an edge | 124 | 34 | 86 | 12 | 37 |
| sample within 3 m of an end station's zone (H.1) | 65 | 60 | 47 | 46 | 55 |
| second stop in the sum | 0 | 0 | 0 | 109 | 98 |
| stand step (D1) | 97 | 118 | 73 | 0 | 22 |
| stand step with a sample within 3 m of an edge | 92 | 5 | 68 | 0 | 22 |
| stand steps left to a track stop (H.2) | 73 | 0 | 41 | 0 | 22 |
| stops of 400 s or more | 53 | 40 | 22 | 164 | 170 |
| stops of 460 s or more | 47 | 39 | 20 | 159 | 160 |
| sum started again after a zone | 7 | 0 | 0 | 0 | 0 |
| that step is slow for certain | 53 | 43 | 46 | 58 | 86 |
| track stop with a sample within 3 m before a zone | 53 | 1 | 8 | 0 | 11 |

Rides by kind of recording:
- edges kinds: ends 38, stand 50, stand then stop 19, stop 45, stop then stand 26, two stands 27, two stops 36
- hahagana kinds: edge 17, end 54, end at spot 55, two 60, way 124
- kiryat kinds: edges 49, ends haim 61, ends motzkin 50, gap 51, way 79
- switch_a1 kinds: a1 60, lod 184
- switch_coast kinds: coast 165, east 96

What the rows mean: "J leaves out a pair" is a step between two gps samples in which rule J drops a pair on two lines, "J
shortens a step" one that is shorter for it, and "J makes a step slow for certain" one that only now counts as a stand.
"S ends the chain a step earlier" is a ride in which the chain of C.1 is a step shorter with rule S than without.
"stand step (D1)" is a ride with a step that is a stand step of a station and slow for certain by itself, "held" the
longest held time of D2, "stops" the longest sum of C.2 that passed. "stand steps left to a track stop (H.2)" is a part
whose stand steps do not rule the station out because the part is a track stop of at most 480 s.

What the numbers do not show:
- **At the switches the filter itself publishes few stops on the branch.** A track stop needs every fix from a to b on a's
  line. Where the train leaves `coast` for `east` or `a1` for `lod`, the fixes of the stop lie on one line and the first
  moving fix after it on the other, so the filter cuts the leg. At `coast` and `east` 165 rides came from about 330
  recordings on the through line and 96 from about 670 on the branch. At `a1` and `lod` it was 60 from about 400 and 184
  from about 1,200: deep inside the tunnel of `a1` at its switch the filter takes a fix placed on `a1` as no fix, and
  one placed on `lod` as a fix, so stops there are cut on both ways out.
- **Rides with a tick under a second hold two samples with the same offset.** C2 refuses those at the finish (ticket
  0041, decided: the recorders take no tick less than 1,000 ms after the last one). My runs ask C3 and C7 only, so they
  show that the three rules refuse no such ride, not that the finish accepts it.

### Findings of F2a
None of the severity blocker or should fix.

4. **Note. With two samples in one second, rule F refuses 17 honest rides and `app.leg_recheck` raises on 3 more. A
   finish never gets that far.** (counts seen, cause concluded) All 20 come from recordings with a tick or a burst under
   one second, and each holds two samples with the same `t_offset_s`. 17 are refused by F alone: between two gps
   neighbours 1 s apart the tolerance is `w.l / nullif(w.d - 1, 0)`, which is null, so an interpolated sample between
   them fails. In 3 the two gps neighbours share one offset and `/ w.d` divides by zero
   (`20261223300300_w0025_recheck_legs.sql`, lines 364 and 366). The text of rule F is not part of this fix.
   `app.finish_check` asks C2 first, which refuses equal offsets and returns before the legs run, so neither shows at a
   finish, and ticket 0041 decided that the recorders take no tick less than 1,000 ms after the last one. It matters
   only if C2 is loosened or `leg_recheck` gets another caller. The Python model raises on all 20
   (`recheck_legs._even`, `seconds - 1` is 0) where the SQL answers F or raises.

### Seen before the runs
- **No phone position keeps one line in a zone and another outside it.** (seen) `W0025-review-tests/fix/two_line_places.py`. On each of the three accepted geometry versions I placed 5,110 positions on the
  bundle's own lines every 0.25 m around the five places where two lines of the server's track run within 12 m of each other,
  rounded them to 5 decimals and asked `app.ride_positions` and `app.position_places`. 601 keep two lines. All of them lie
  either outside every zone, grown or not (after the switches at `coast` km 76.368 and `a1` km 6.814, up to 42.0 m apart by
  track), or inside Tel Aviv HaHagana on both lines and more than 3 m from its edges (`a1` 389 to 424 m with the zone to
  476 m, `ayalon` 6,167 to 6,209 m with the zone to 6,260 m). At the line ends of Lod and Ashkelon no position on the bundle
  line keeps two lines. So the case the brief names, a stand with one kept line in a zone and the other outside, cannot come
  from a position on the bundle line in these versions. It can come from a hostile upload up to 10 m off the track, and from
  a later geometry.

## F2b, point 3: stands that still pass (started, not finished)

`W0025-review-tests/fix/f2b_hostile.py` holds each case as rows of an upload. The database gets them as exact positions
and as a phone would send them. The filter gets a recording with a fix at each of the same places and times, with a
station before and after. All cases have a sample every 5 s, and their speeds fit their positions unless said otherwise.
Coast line, Caesarea's zone from 73,532 to 74,378 m.

| Case | Database | Unchanged filter |
|---|---|---|
| 0a one stop of 470 s on open track | passes | publishes it |
| 0b 170 s at rest 1 m inside the zone | passes | publishes it |
| 1a two stops of 470 s, the group between them stays 130 m before the zone | refused, C | no ride |
| 1b the second stop 2 m before the zone, no sample between | refused, D | no ride |
| 1c the same with one sample of the moving group 2.5 m before the zone | **passes** | no ride |
| 1d that sample 3.1 m before the zone | refused, D (as sent by a phone it lies within 3 m and passes) | no ride |
| 1f a stop of 470 s, then 170 s at rest 2 m before the zone | **passes** | no ride |
| 1g the same 3.1 m before the zone | refused, C (as sent by a phone it lies within 3 m and passes) | no ride |
| 1h the same 1 m inside the zone | passes | publishes it |
| 2a 170 s at rest 2 m before the zone, no stop before | **passes** | no ride |
| 2b 170 s at rest 2 m after the zone's end, then a stop of 470 s | **passes** | no ride |
| 2c the same 3.1 m after the zone's end | refused, C | no ride |

### Findings of F2b so far

5. **Should fix. A stand of up to 180 s within 3 m outside a zone's edge counts as a stand in the station, and the plan
   does not name it.** (seen: 2a, 2b, 1f) Rule D1 takes a slow step as a stand step of S when both samples lie in the zone
   grown by 3 m. The filter places such a fix outside the zone, since the server's chainage differs from the phone's by at
   most 0.97 m, takes the stand as a slow stretch on open track, and cuts the leg there, because the stretch runs on into
   the zone. The server passes it under the 180 s of a station: it is not asked as a track stop, adds nothing to the
   480 s sum and starts that sum again. So 470 s on open track and 170 s more 2 m before the zone pass in one ride (640 s
   where the filter allows 480 s), and the same after the zone's far end. Nothing here needs a forged speed or a short
   tick: 5 s between samples, speeds that fit the positions. It is the outward half of the 3 m band whose inward half is
   point 1 of the plan's section 2 ("a track stop up to 3 m too far in"). The filter never publishes these rides, so by
   the plan's own measure they can be refused, with a tolerance on the outward side nearer to the measured 0.97 m. That
   needs a measurement on honest rides and is the planner's choice. The cheap fix is text: section 2 and the sentence for
   the owner name it, with the 640 s.
6. **Note. The 480 s sum starts again at a sample of a moving group within 3 m before a zone.** (seen: 1c; lead 1 of the
   handoff) Two stops of 470 s pass when one sample of the moving group between them lies 2.5 m before the zone, 1 s
   before the second stop starts. The filter starts its sum again only at a fix placed in a zone, and publishes no ride.
   Same root as finding 5. Unlike it, this needs two samples with a fast speed field less than 6 m apart, so a sample
   every second or less, or a speed field that does not fit the positions. Those means are named limits (ticket 0040, and
   "Limit of any server check" in the old plan); this result of them is not in section 2. It belongs in the same
   sentence as finding 5.
7. **Note. Lead 2 of the handoff, a place between two lines of which one has a zone: no such place on the phone bundle,
   but for the first 3 m of a line that starts in a zone.** (seen on the bundle with `W0025-review-tests/fix/lines_beside.py`, not run on the database) On each of the
   three geometry versions I walked every line in steps of 2 m and looked for a second line within 25 m where one of the
   two lies more than 3 m inside a zone and the other outside every zone shrunk by 3 m. All hits are where a line ends
   at a junction and the other line's nearest point is its own first or last point: Ashkelon (`negev-west` 0 m beside
   `ayalon` 54,194 to 54,218 m, 4.8 m apart), Lod (`south` 0 m beside `lod` 9,420 to 9,440 m), HaMifratz (`emek` 0 m),
   Rosh HaAyin North and Tel Aviv University. There the second line is in the same station's zone, but its first 3 m are
   not in the zone shrunk by 3 m, so `leg_recheck` may take a part that keeps that line as open track. For a track stop
   every sample of the part, the moving samples at both ends included, has to lie in those 3 m. That needs a fast speed
   field at rest, which is the settled limit inside a zone. Whether a stand there passes as a track stop of 480 s was not
   run.

### Left in F2b
- Lead 2 on the database: a stand at Ashkelon or Lod on a position that keeps both lines, with moving samples in the
  first 3 m of the second line.
- Own search beyond the 3 m band: the ride's own end stations with H.2, Kiryat Motzkin and Kiryat Haim beyond point 3 of
  section 2, rule S with a last sample at rest that has a speed, rule J with to and fro beside the switch.
- The verdict.

## What I found right
See "What matches the plan" above. In short: the SQL says what the plan says in every sentence I compared, the three rules
are separate and each has its own tests, and the changed assertions follow the plan.

## What I did not check
- F2b beyond the cases in its table: see "Left in F2b". No verdict.
- The honest rides went to the functions that `app.finish_check` calls after C2, not through `rpc.ingest_chunk` and
  `rpc.finish_ride`. Geometry 2026-12-20.3 only.
- How many of the 1,329 rides that passed also hold two samples in one second. 350 rides come from a recording with a tick
  under a second, and uploads were kept only for the 20.
- The Python model beyond reading `recheck_legs.py` and `recheck_track.py` beside the SQL. On the 1,329 rides its answer
  equals the database's. The comparison of model and SQL on random rides is another helper's work and was not repeated.
- The judges of the harness (`supabase/harness`, `run_mutants.py`) and the model's own tests.
- What `rpc.finish_ride` does when `app.finish_check` raises.
- The numbers 3.78 m, 0.97 m and 7.07 m of the plan were taken as measured by the first review, not measured again.
