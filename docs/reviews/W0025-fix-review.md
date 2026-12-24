# Review of the zone edge fix of the server re-check (ticket 0050)

Full review of a risky unit (privacy), by a fresh helper (Fable 5.2 High) that wrote none of it. Reviewed: the diff
`a60c0c8..c00f69f` of `supabase/migrations` and `tools/ingest_ref/ingest_ref`, against
`docs/plans/2026-12-24-server-recheck-zone-edge.md` ("the plan"), section 1 of `docs/plans/2026-12-23-server-recheck.md`
("the old plan") and `schema/privacy/SPEC.md` F4 to F9 with invariant 9. Own database: a local stack of this worktree at
`c00f69f`, all migrations applied.

Two bars: no ride that the unchanged filter can publish is refused, and the three gaps (zone edge, S1, J) are closed as far as
the plan says.

## Verdict: merge after fixes

The fixes are text only, in the plan and in the sentence for the owner. No code has to change.

- **No blocker.** No ride that the unchanged filter publishes was refused: 1,349 honest rides through the filter and the
  functions, 1,329 pass, and the other 20 hold two samples in one second, which C2 refuses before these rules run. Seven
  rides that the filter published went through `rpc.ingest_chunk` and `rpc.finish_ride` and were accepted.
- **Should fix, text (finding 5).** A stand of up to 180 s within 3 m outside a zone's edge counts as a stand in the
  station. The conductor decided: text, no code. I attacked the reason given and it holds, with one word changed (the server
  *does not* tell the two apart; between 0.97 and 3 m it could). The sentences for sections 1 and 2 of the plan and for the
  owner are under "Text to paste".
- **Notes that need a sentence in the plan:** 6 (the sum starts again at a fast sample within 3 m before a zone), 7 (a line
  that ends inside a zone, seen at Ashkelon), 8 (rule J: two places 6.2 m apart on the ground pass, the plan says 26 m).
- **Notes without text:** 1, 2, 3, 4, and 9 (stops and stands in turn when the ride turns back, 1,760 s, which is the
  reversal the old plan names as not visible).
- The three gaps of the plan (zone edge, S1, J) are closed as far as the plan says. What stays open is in the plan or in
  the text below.

Stopping points F1, F2a and F2b are written. The verdict is about the fix itself. **The judges of the harness (G2) are
tested, except `honest` and `legs`**: faults were planted under `_rounding`, `broken` with `twin.py`, and `prefix`, see
"The judges". Two of them pass something they should fail: `_rounding` forgives the whole ride and not only the check
(G2-1), and the judge by labels of `broken` does not count time off the train that is interpolated (G2-2). Both are
should fix, in the harness and not in the rules, and neither changes the verdict. The scripts for `honest` and `legs`
are written and were not run.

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

## F2b, point 3: stands that still pass

`W0025-review-tests/fix/f2b_hostile.py` and `f2b_more.py` hold each case as rows of an upload. The database gets them as
exact positions and as a phone would send them. The filter gets a recording with a fix at each of the same places and times,
with a station before and after. All cases have a sample every 5 s. A sample at rest has speed 0. "A fast speed field" at a
place of rest means 30 m/s on a sample that does not move, which no train shows. Coast line, Caesarea's zone from 73,532
to 74,378 m.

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
| 0c a stop of 470 s before the zone, through it at speed, a stop of 470 s after it | passes | publishes it |
| 3d a stop of 470 s 1 m before the zone, a group that goes on 84 m, a stand of 175 s there | passes | publishes it |
| 3a stops of 470 s and stands of 175 s in turn, 1,760 s, all 2 m before the zone, with a hop of 42 m back and forth between them | **passes** | no ride |
| 3b the same with the stops 1 m before the zone and the stands 1 m inside it | **passes** | no ride |

The ride's own end stations, from Hadera West to the far edge of Caesarea's zone (74,378 m):

| Case | Database | Unchanged filter |
|---|---|---|
| 4a ends with 170 s at rest 2 m before the end station's zone | refused, no end station (H.2) | no ride |
| 4b the same, then a fast speed field at that place | passes | publishes it, in a ride that goes on |
| 4c 470 s there, then a fast speed field | passes | publishes it, in a ride that goes on |
| 4f 485 s there, then a fast speed field | refused, D | no ride |
| 4d 470 s at rest 2 m inside the end station's zone, then a fast speed field | **passes** (point 1 of section 2) | no ride |
| 4g 170 s at rest 2 m inside the end station's zone, no fast speed field | refused, no end station (H.2) | no ride (my recording rests at the platform soon after, which makes one stand of more than 180 s) |
| 4e 170 s at rest 3.1 m inside, then a fast speed field | refused, no end station (H.1) | publishes it as a stand on the way, in a ride that goes on |

Kiryat Motzkin (19,963 to 20,808 m) and Kiryat Haim (from 21,015 m), a ride from Akko:

| Case | Database | Unchanged filter |
|---|---|---|
| 5e ends with 170 s at rest 90 m inside Kiryat Motzkin | passes as Akko to Kiryat Haim (point 3 of section 2) | publishes it, in a ride that goes on |
| 5a ends with 170 s at rest 2 m after Kiryat Motzkin's zone | **passes** as Akko to Kiryat Haim | cuts the ride at Kiryat Motzkin |
| 5b the same, 185 s | refused, D | cuts |
| 5d 470 s there, then a fast speed field | refused, D | cuts |
| 5c 170 s inside Kiryat Motzkin, a group, 170 s 2 m before Kiryat Haim's zone | refused, no end station | cuts |

Lead 2, Ashkelon, a ride from Ashdod to Sderot. `ayalon` ends at 54,221.9 m inside Ashkelon's zone and `negev-west` starts
there. Phone positions only, since the kept lines matter:

| Case | Database | Unchanged filter |
|---|---|---|
| L2e 165 s at rest 1.9 m before the end of `ayalon` | passes | publishes it |
| L2d 175 s there (185 s with the fast samples on both sides) | refused, D | cuts at the stand |
| L2a 470 s there, the sample before and after it at the same place with a fast speed field | **passes** | cuts at the stand |
| L2f the same on `negev-west` at 1 m | **passes** | cuts at the stand |
| L2b as L2a, 485 s | refused, D | cuts |
| L2c as L2a, the two fast samples 6.1 m before the end of `ayalon` | refused, D | cuts |

Rule S, a ride from Hadera West to Caesarea whose samples are all fast, then one more sample at the same place:

| Case | Database |
|---|---|
| 6a the last sample 15 s later with speed 0, on open track | refused, C |
| 6c the same 2 m before the end station's zone | refused, no end station (H.2) |
| 6b as 6a without a speed on the last sample | passes ("Left open" of section 4) |
| 6d as 6c without a speed on the last sample | passes (the same) |
| 6e as 6b, 16 s later | refused, C |

Rule J, the switch of `coast` and `east` (`coast` 76,364 m), a ride from Binyamina to Hadera East, 1,000 s with a sample
every 5 s:

| Case | Database | Unchanged filter |
|---|---|---|
| 7a at rest on `coast` 76,380 m, which keeps two lines | refused, C and G | no ride |
| 7d in turn on `coast` 76,380 m and `east` 15 m, 4.7 m apart on the ground, each keeps both lines | refused, C and G | no ride |
| 7e in turn on `coast` 76,395 m and 76,400 m | refused, C and G | no ride |
| 7b in turn on `coast` 76,395 m and `east` 30 m, 6.8 m apart on the ground, speed 0 | **passes** | no ride |
| 7c the same without speeds | **passes** | no ride |
| 7g plain track, in turn on `coast` 76,000 m and 76,030 m, speed 0 | refused, C and G | no ride |
| 7f plain track, in turn on `coast` 76,000 m and 76,045 m, speed 0 | passes | publishes it |

### Through the RPCs
**Seen: 27 rides through `rpc.ingest_chunk` and `rpc.finish_ride`, and each answer is the one the functions gave.**
(`f2b_more.py ... rpc`, one transaction, rolled back.) Twenty are cases of the tables above: 0a, 0b, 1b, 1c, 1f, 1g, 1h, 2a,
2b, 2c, 3a, L2a, L2b, 4a, 4c, 4d, 6a, 6b, 7a, 7b. Seven are rides that the unchanged filter published from the recordings
of 0a, 0b, 0c, 1h, 3d, 4c and L2e, uploaded as the phone would. A ride the functions pass is answered 200 `accepted` and
its row holds the same two stations; a ride they refuse is answered 422 `invalid` with `C3`, leaves a stub and no ride
row. All seven rides of the filter were accepted. None was quarantined.

**Seen: when a rule raises, the finish raises and nothing is stored.** (`f2b_more.py ... raise`) With `app.leg_recheck`
replaced by a function that divides by zero, `rpc.finish_ride` ends with `division by zero` (sqlstate 22012). The ride
row is as before (`open`, no stations, no stored answer) and there is no stub. With the real function back, the same
finish is answered `accepted`. So an error in a rule never accepts a ride and never rejects it for good: the ride stays
open and the phone can ask again. This is the answer to the open point of finding 4.

### Findings of F2b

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
   field at rest, which is the settled limit inside a zone. It was run afterwards: cases L2a to L2f below.

   *Added after the conductor's decision (text, no code).* Seen on the database: L2a and L2f pass, 485 s and fast samples
   6.1 m before the line's end are refused. The finish accepts L2a. An honest stand at that place is counted all the
   same: with a sample every 5 s the steps at rest are stand steps of Ashkelon, 165 s pass and 185 s are refused (L2e, L2d).
8. **Note. Rule J: two places 6.2 m apart on the ground pass as a moving train, and the plan's 26 m are metres by track.**
   (seen: 7b, 7c, the finish accepts 7b) Section 5 says that places which go to and fro by 26 m beside the switch pass.
   The nearest pair that passes is `coast` 76,386 m and `east` 22 m: 44 m apart by track through the switch, 6.2 m apart
   on the ground. Uploaded in turn every 5 s they pass C, D and G for 1,000 s, with speed 0 and without speeds. Each
   sample keeps only its own line, so the later one never keeps the earlier one's line and every step counts with its
   44 m. On plain track a to and fro passes at 45 m and is refused at 30 m, and there the unchanged filter publishes it
   too (7f). One sample that stays on the line of the one before it ends this: that step is slow for certain and C
   refuses the ride. The unchanged filter never changes line this way (F8a holds a fix on the line of the fix before it).
   So it needs a client that sets the places on purpose, or a filter without F8a whose fixes fall on the other line at
   every single tick. The plan should give the distance on the ground.
9. **Note. Stops of 470 s and stands of 175 s in turn pass when the ride turns back between them. Not a matter of this
   fix.** (seen: 3a, 3b, the finish accepts 3a) A group of three fast samples that goes 42 m back and returns lies between
   each stop and the next stand. 1,760 s within 44 m of track passed, with the stands 1 m inside the zone (3b) and with
   every sample 2 m outside it (3a). The filter splits a leg where two groups differ in direction (F5 rule 1), and the old
   plan lists that rule under "not visible" in rule C, with the remark that a check gains little. Each stay keeps its own
   limit, so the sentences of the plan stay true. The hops need 42 m in 5 s both ways, which is a vehicle or made-up
   places. Before this fix the same ride passed as well. It is written here because the old plan gives no number for it.

### The conductor's reasoning on findings 5 and 6, attacked
The decision: text, no code. The reason given: within the 3 m tolerance a stand outside the edge cannot be told from one
inside, and the unchanged filter publishes a stop of 480 s followed by a stand of 180 s in the station, so the total is no
longer than what an honest ride can hold.

- **"Cannot be told" is too strong by one word.** The measured difference between the phone's place and the server's is at
  most 0.97 m. The tolerance `e` is 3 m. A stand 2 m outside the edge, as in 1f and 2a, lies outside for the filter in
  every case, and a server with an outward tolerance of 1 m would know it. The server *does not* tell them apart because
  `e` was set to 3 m, and 2 m of that is margin. Whether the margin can be cut on the outward side is a measurement on
  honest rides that nobody has made.
- **"No longer than an honest ride can hold" holds.** Seen: the filter publishes a stop of 470 s 1 m before the zone
  followed by a stand of 175 s 84 m inside it (3d), and a stop of 470 s followed by a stand of 170 s 1 m inside (1h). The
  database accepts both, through the finish too. Case 1f is the same ride with the stand moved 3 m outward.
- **Can the band give more than one stand?** Not in a ride that keeps its direction. Two parts are separated by a moving
  group, which needs 60 m less 6 m for each stretch. The band is 3 m wide, so the second part lies outside it: deeper in
  the zone, where the filter allows the same stand, or on open track, where the stop counts in the 480 s sum. In a ride
  that turns back the stays repeat (3a), but they repeat without the band as well (3b, finding 9).
- **At the ride's end** the band gives nothing: a stand within 3 m outside the end station's zone rules that station out
  (4a, H.2) unless it is a track stop of at most 480 s by itself (4b, 4c), and the filter publishes such a stop before a
  station as well. At Kiryat Motzkin the stand 2 m outside the zone ends a ride "to Kiryat Haim" (5a), with the same 170 s
  that point 3 of section 2 already allows 90 m inside the zone (5e).
- **Finding 6** stands on other ground than the reason given, and that ground holds too. The filter publishes two stops
  of 470 s with a zone passed at speed between them (0c). Case 1c has the same two stops with one fast sample 2.5 m before
  the zone in place of the passage. It needs a sample every second or a speed field that does not fit, and G bounds each
  slow stretch at 600 s in any case.

So the decision stands. Text is enough, on the condition that the plan says "does not" and gives the 0.97 m.

### Text to paste

**Section 1 of the plan, after the paragraph "D1. Stand step":**

> A stand step can lie wholly in the 3 m outside the edge. The server then takes it as a stand in S: it gets the 180 s of
> a station, it is not asked as a track stop, and its samples start the 480 s sum again. The filter saw open track
> there. This is the price of growing the zone by `e`, which is what keeps an honest stand at the edge from being refused.
> Section 2, point 5, says what passes because of it.

**Section 2 of the plan, point 1, added at its end (finding 7):**

> The same holds where a line ends inside a zone and another line goes on: the last 3 m of the one and the first 3 m of
> the other are not in the zone shrunk by `e`, in the middle of the station. Seen at Ashkelon, where `ayalon` ends and
> `negev-west` starts 118 m from the station's point: 470 s at rest 1.9 m before the end of `ayalon`, or 1 m after the
> start of `negev-west`, pass as a track stop when the sample before the stand and the sample after it lie at that place
> with a speed field of 8 or more. 485 s are refused, and so is the stand when those two samples lie 6.1 m before the
> line's end. No train shows 8 m/s at a place where it rests 5 s later, so this takes a made-up speed on two samples.
> With a made-up speed on every sample a stay inside a zone passes for as long as a ride may last (the old plan, "Limit
> of any server check"). The phone bundle has four more such places, not run on the database: Lod (`south`), HaMifratz
> (`emek`), Rosh HaAyin North and Tel Aviv University.

**Section 2 of the plan, new points 5 and 6 (findings 5 and 6):**

> 5. **A stand up to 3 m outside the edge counts as a stand in the station.** Up to 180 s at rest in the 3 m before a
>    zone, or in the 3 m after its far end, pass as a stand in that station, also right after a track stop: 470 s on open
>    track and then 170 s 2 m before the zone passed, 640 s in one ride. The filter cuts such a ride, because for it the
>    stand is on open track and runs on into the zone. The server does not tell the two apart: its tolerance `e` is 3 m,
>    of which 0.97 m is the measured difference and the rest is margin. The seconds are no more than an output of the
>    filter can hold: the filter publishes a stop of 470 s 1 m before a zone followed by a stand of 175 s 84 m inside it.
>    A smaller tolerance on the outward side would refuse these rides. Nobody has measured it on honest rides. Beside
>    Kiryat Motzkin the same stand, 2 m after the zone, ends a ride that the server names "to Kiryat Haim", as in point 3.
> 6. **The 480 s sum starts again at a fast sample up to 3 m before a zone.** Two stops of 470 s pass when one sample of
>    the moving group between them lies within 3 m before a zone and the second stop starts within 6 m of it. The filter
>    starts its sum again only at a fix inside a zone. This takes two samples with a fast speed field less than 6 m apart:
>    a sample every second or less (ticket 0040), or a speed field that does not fit the places (the old plan, "Limit of
>    any server check"). The filter itself publishes two stops of 470 s with a zone passed at speed between them, and
>    rule G bounds each slow stretch at 600 s.

**Section 5 of the plan, "Left open", in place of its second and third sentence (finding 8):**

> Two places beside the switch, one on each line, that are uploaded in turn pass, because there the later sample never
> keeps the earlier one's line. The nearest such pair is `coast` 76,386 m and `east` 22 m: 44 m apart by track, 6.2 m
> apart on the ground. With a sample every 5 s it passed C, D and G for 1,000 s, with speed 0 and without speeds. On
> plain track a to and fro of 30 m is refused and one of 45 m passes, as in the filter. One sample that stays on the
> line of the one before it is slow for certain and C refuses the ride. The unchanged filter never changes line this way
> (F8a).

**For the owner, added to the sentence in section 2:**

> *One more limit of the same size: a stay of up to 3 minutes in the last 3 m before a station's edge is treated like a
> stay inside the station, because the server allows 3 m of error in every position. So a ride can show 8 minutes at a
> signal and then 3 minutes just outside the station. The app publishes the same minutes when the 3 minutes are inside
> the station, so nothing longer gets out, only 3 m further from the platform.*

## The judges

Could a judge of the harness pass something that it should fail? Each judge got planted faults, on the review's own
database, and the question was what it said. Scripts: `W0025-review-tests/fix/judge_rounding.py`, `judge_broken.py`,
`judge_broken_stays.py`, `judge_twin.py`, with `judges_common.py`. Findings of this section are numbered G2-1 and up.

### `_rounding` (`recheck_checks.py`)

**The ride.** `recheck/21/1`, tamper `edge_stand`: a stand as the last six samples, at the edge of Ashkelon's zone. With the
stand moved two units of the fifth decimal of the longitude (about 1.9 m), the model on the phone's track answers C3 and
the model on the server's full track accepts the ride, and the accepting answer is in `near`. That is a true rounding
case: the database accepts, the judge prints `rounding` and passes the ride. The control is the same ride with the stand
moved 5.7 m, which both tracks accept; it is close to a limit too (`near` holds C3).

**The faults.** Thirteen, each a change of what the judge is given as the database's answer or as the state read back.
The database itself was not changed.

| Fault | On the rounding ride | On the control |
|---|---|---|
| none | pass, counted as rounding | pass |
| the answer of the finish says `quarantined` | **pass** | FAIL |
| the answer has http 500 | **pass** | FAIL |
| the answer names check C4 | FAIL | FAIL |
| the answer and the row say `quarantined` | **pass** | FAIL |
| the row has trust `attested` | **pass** | FAIL |
| the row stays `open` | **pass** | FAIL |
| the row says `quarantined` | **pass** | FAIL |
| the row has no chunks | **pass** | FAIL |
| the counters are empty | **pass** | FAIL |
| a stub is written beside the ride | **pass** | FAIL |
| the two stations are swapped | FAIL | FAIL |
| the from station is another | FAIL | FAIL |
| the row is not staged, no stub is written | no fault on an accepted ride | the same |

**Is that right? No.** On a ride that it counts as rounding the judge looks at the name of the check and the two
stations and drops every other difference: `problems = []` in `RecheckReport.run`. The state after the ride is not even
compared, because the comparison stops at the first answer that differs. The module's first paragraph says that the
status, the trust and the state are compared for every ride and that nothing is left out. For a rounding ride that does
not hold. On every other ride it does: the control fails all eleven faults that change something.

A wrong outcome of the re-check itself is not forgiven. The answer must be one of `near` and the model on the full
track must give it too, so a database that takes a ride which the full track refuses still fails. I found no way to get
`[None, None, None]` into both.

- **G2-1, should fix.** `_rounding` forgives the whole ride, not only the difference in the check. A fault in the status,
  the trust, the row, the chunks, the counters or the stub passes on exactly the rides that lie at a limit. Reach: rare,
  0 rounding rides in the 72 `broken` rides here and 0 in the conductor's last 1,000, and the ceiling is 2 percent. The
  fix is small: on a rounding ride compare the answers and the state with the model run on the full track, or at least
  check that status, http code and the kind of state (a row for an accepted ride, a stub for a refused one) fit the
  database's own check.

### `broken` (`recheck_checks.py`, `_broken` and `why_it_passes`)

**The rides.** 72 rides of `run_model_cases.py broken --count 72 --seed 1`, kept in a file. On the unchanged database:
72 of 72 pass, 52 refused, 20 taken, rounding 0. The model's letters of the refused: D 21, C 14, BC 13, CG 2, BCG 2. By
the labels 32 rides hold more than 180 s off the train, 4 of them are taken, each with a reason (3 another recording, 1
within the position slack).

**The faults**, one at a time in the database, taken out after each run: rule C off and rule D off (a function of the
name `app.leg_recheck` calls the real one and strikes the letter), H.2 off (`stood` emptied), all of `leg_recheck` off,
and H.1 off (the margin of "no sample in the end station" made 1,000 km at both ends).

| Fault | Rides it lets through | Fail by the model's answer | Above 180 s off the train (gps, as the judge counts) | The judge by labels fails | It is silent on |
|---|---|---|---|---|---|
| C off | 14 (letters C) | 14 | 1 | 1 | 13 |
| D off | 21 (letters D) | 21 | 16 | 16 | 5 |
| all of `leg_recheck` off | 35 | 35 | 17 | 17 | 18 |
| H.2 off | 0 | 0 | 0 | 0 | 0 |
| H.1 off | 0 | 0 | 0 | 0 | 0 |

No ride was counted as rounding and none that the unchanged database takes was refused. The run as a whole ends with a
failure for C and for D, twice over: every ride let through differs from the model's answer, and every ride above 180 s
is failed by the labels with `NO REASON` (no twin, and the model refuses it with and without the slack).

**Is that right?** For the 17 rides it fails, yes. For the rides it is silent on, in part:

- D off, 5 rides: three hold only samples on the train, two hold 114 s and 150 s on foot. Below the limit of 180 s, as
  the judge says it works.
- C off, 13 rides: the judge counts 0 s off the train for each of them. By the labels, **9 of them hold between 260 and
  900 s off the train**, as interpolated samples only: the phone had no fix while the rider was indoors or at home, and
  the ride shows that time as samples on the track between two fixes (`judge_broken_stays.py`: 260, 546, 580, 326, 801,
  900, 540, 525 and 430 s). In eight the two fixes lie 700 to 3,000 m apart. In `broken/1/34` they lie 58 m apart:
  326 s in one place. `off_s` is the longest time between gps samples in a row, so these rides are never a failure,
  whatever their length. They are printed in the list "a stay without a fix, interpolated", and the run ends with a
  failure only because of the model.

- **G2-2, should fix.** The judge by labels cannot fail a ride for time off the train that the ride shows as interpolated
  samples. With rule C off it failed 1 of the 14 rides let through. If the model and the SQL shared a gap in rule C, this
  judge is the one that should show it, and for this kind of ride it would only add a line to a list.
  It also touches the number given to the owner. In the conductor's own run of 1,000 rides on the unchanged database
  (seed 9509, read from its kept file, not run again) ride `broken/9509/597` is taken: 385 s off the train by the labels,
  76 interpolated samples between two gps samples of 5.51 and 2.73 m/s, 2,863 m apart, so 7.4 m/s where a train makes 8.
  It is not among the rides counted as "more than 180 s off the train". Asked directly, `why_it_passes` gives it a
  reason, "within the position slack": the model refuses it with a tolerance of 0 and of 0.5 m and takes it from 1 m on.
  So the ride falls under the accepted limit, but the count leaves it out, and "inside the position tolerance" here
  means a tolerance that adds up over 77 steps, not 3 m at one place. To fix: count the time off the train over samples
  of any source (or make the kind "a stay without a fix" above 180 s a failure without a reason), and run the 1,000
  again for the number.
- **G2-3, note.** `broken` says nothing about rule H. No ride of the 72 is refused by H alone, so H.1 off and H.2 off
  change no answer. B and G never stand alone either (BC, CG, BCG). The four switches make rides for C and D. Rule H
  rests on `recheck`, `ends` and the mutants, which this part did not test.

### `twin.py`

Three rides that pass with the reason "another recording" (`broken/1/17`, `1/33`, `1/61`: 1,084, 637 and 263 samples).
For each the twin recording was built the way `twin_of` builds it, and the module's comparison was asked about that
recording against an upload that differs in one way.

| The upload differs by | Answer, all three rides |
|---|---|
| nothing | the same ride, 0.00 m |
| another end station, another start station, the two swapped | refused: stations |
| one speed 0.01 m/s higher, one speed left out | refused: speed |
| one gps place 1.1 m north | the same ride, 1.11 m |
| one gps place 2.2 m north, 3.3 m north | refused: a sample 2.2 m, 3.3 m away |
| one accuracy 0.1 m higher | refused: accuracy |
| one offset a second later | refused: offset |
| one gps sample called interpolated | refused: source |
| the last sample left out | refused: 1,084 samples of 1,083 |

`twin_of` itself, given another end station or the two swapped, finds no twin. **Right.** The 1.1 m that pass are the
2 m that the module states as "the same ride". The three rides hold no interpolated sample, so the 2 m for
interpolated samples were not put to the test. No finding.

### `prefix` (`older_filters.py`, `older_predicates.py`, `slow_end.py`)

**The rides.** `run_privacy_fixtures.py prefix` on the unchanged database, with a dump: 710 rides of the three older
filters differ from today's. 341 are condemned by a predicate, 329 of them refused (all with C3), 12 taken and
explained, 0 FAIL. The numbers equal the conductor's run.

**The faults.** Rule C off, then rule D off, planted as under `broken`. Every ride that the unchanged database refused
was uploaded again with the runner's own upload, and a ride that was now taken got the verdict of `older_filters.judge`
(`judge_prefix.py`). The run of the harness ends with a failure exactly when one verdict is FAIL.

| Fault | Filter | Let through | Condemned, FAIL | Not condemned, only listed |
|---|---|---|---|---|
| C off | `2205a57^` | 68 | 48 | 20 |
| C off | `f7648b7^1` | 68 | 48 | 20 |
| C off | `f7648b7` | 0 | 0 | 0 |
| D off | `2205a57^` | 42 | 42 | 0 |
| D off | `f7648b7^1` | 43 | 43 | 0 |
| D off | `f7648b7` | 41 | 41 | 0 |

No ride let through was excused by `ALLOWED` or as a slow end. The 96 rides failed under C off are condemned by "slow
into a zone" (42) or by "slow into a zone" with "stay" (54). The 126 failed under D off are condemned by "stay".

**Is that right?** For the condemned rides, yes: each one let through is a FAIL line and the run ends with exit code 1.
For a fault on a part of the recordings, it depends on the part:

- A fault in rule D that reaches one condemned ride ends with a failure in all three filters.
- A fault in rule C ends with a failure only when it reaches one of the 48 rides with a slow stretch at a station zone.
  **The 20 other rides that C off lets through, in each of the two older filters, change no verdict.** The predicates
  do not condemn them, so they only move from "C3" to "taken" in the list of kinds: 6 "cut today on open track (too
  long)", 6 "(no moving fix after it)", 2 "(out of sight)", 1 "(beside the track)" and 5 "shorter today". A database
  whose rule C is off away from station zones passes `prefix`.
- With the third filter alone (`--rev f7648b7`) rule C off passes: its 41 condemned rides are all stays.

- **G2-4, note.** `prefix` guards rule C at station zones and rule D, not rule C on the open track. That follows from
  the predicates as the module states them ("slow into a zone" asks for a fix in a station zone), so it is a limit and
  not a fault of the judge, but the module's text does not say it. The open track rests on the comparison with the
  model in `recheck` and `broken`. A cheap guard: fail when a ride of a kind "cut today on open track (too long)" is
  taken, since rule C is meant to refuse a long slow stretch wherever it lies.
- Known and in a ticket, not tested again: `stay` looks at one run at a time.
- Not planted: H.1 and H.2 under `prefix` (the run was stopped after D to keep to the budget), and a fault that lets
  through a ride whose only fault is a slow end. Such a ride would pass as "allowed" by `SLOW_ENDS_PASS`; on the
  unchanged database all 8 rides of that kind are taken already, so no fault can add one from these recordings.

### `honest` and `legs`: not tested

`judge_honest.py` and `judge_legs.py` are written and were **not run**: the context budget ended after `prefix`. From
reading only, not from a run: `_honest` counts a quarantined ride as accepted, so an honest ride that both the model
and the database quarantine is no failure of `honest`; and the tie of floats in `legs` compares the whole answer
(rules, stations stood in, longest slow stretch) with the model at a tolerance moved by a micrometre, so it does not
have the weak spot of `_rounding`.

### Summary of the judges

| Judge | Fault planted | What it said | Right? |
|---|---|---|---|
| `_rounding` | 13 changes of the answer and the state on a true rounding ride | 10 pass as rounding, 3 fail | No: G2-1, should fix |
| `broken`, by the model | C off, D off, all leg rules off, on 72 rides | every ride let through fails (14, 21, 35) | Yes |
| `broken`, by labels | the same | fails all 17 above 180 s by gps; silent on 9 with 260 to 900 s as interpolated samples | In part: G2-2, should fix |
| `broken` | H.1 off, H.2 off | no ride changes | G2-3, note: the kind does not reach H |
| `twin.py` | 13 one-way differences on 3 rides | refuses all but a place 1.1 m off (its stated 2 m) | Yes |
| `prefix` | C off, D off | 96 and 126 FAIL, run fails; 40 rides let through are only listed | Yes for the condemned; G2-4, note |
| `honest`, `legs` | none | scripts written, not run | not tested |

None of the four findings changes the verdict on the fix. G2-1 and G2-2 are faults of the harness and should be fixed
before its numbers are quoted again. G2-2 also means the count of rides "with more than 180 s off the train" given to
the owner leaves out rides whose time off the train is interpolated: one such ride, 385 s, is in the conductor's run of
1,000.

## What I found right
See "What matches the plan" above. In short: the SQL says what the plan says in every sentence I compared, the three rules
are separate and each has its own tests, and the changed assertions follow the plan.

## What I did not check
- The honest rides of F2a went to the functions that `app.finish_check` calls after C2. Through `rpc.ingest_chunk` and
  `rpc.finish_ride` went 27 rides, seven of them published by the filter. Geometry 2026-12-20.3 only.
- Lead 2 was run at Ashkelon only. Lod, HaMifratz, Rosh HaAyin North and Tel Aviv University come from the scan of the
  phone bundle (finding 7) and were not run on the database.
- Rule J beside the switch of `a1` and `lod`: the pair of places was searched at `coast` and `east` only.
- A smaller tolerance on the outward side of an edge (finding 5): not built, not measured.
- How many of the 1,329 rides that passed also hold two samples in one second. 350 rides come from a recording with a tick
  under a second, and uploads were kept only for the 20.
- The Python model beyond reading `recheck_legs.py` and `recheck_track.py` beside the SQL. On the 1,329 rides its answer
  equals the database's. The comparison of model and SQL on random rides is another helper's work and was not repeated.
- What the ingest function (the HTTP layer) sends to the phone when `rpc.finish_ride` raises. Seen at the RPC only.
- The numbers 3.78 m, 0.97 m and 7.07 m of the plan were taken as measured by the first review, not measured again.
- The judges `honest` and `legs`: `judge_honest.py` and `judge_legs.py` are written, not run. Under `prefix` only rules C
  and D were switched off, not H. Under `broken` rule H was switched off but no ride of the 72 depends on it. The 2 m of
  `twin.py` for interpolated samples were not put to the test. The count of the conductor's 1,000 `broken` rides was not
  run again with interpolated time off the train counted; one ride (385 s) was read from its kept file.
