# Review of the zone edge fix of the server re-check (ticket 0050)

Full review of a risky unit (privacy), by a fresh helper (Fable 5.2 High) that wrote none of it. Reviewed: the diff
`a60c0c8..c00f69f` of `supabase/migrations` and `tools/ingest_ref/ingest_ref`, against
`docs/plans/2026-12-24-server-recheck-zone-edge.md` ("the plan"), section 1 of `docs/plans/2026-12-23-server-recheck.md`
("the old plan") and `schema/privacy/SPEC.md` F4 to F9 with invariant 9. Own database: a local stack of this worktree at
`c00f69f`, all migrations applied.

Two bars: no ride that the unchanged filter can publish is refused, and the three gaps (zone edge, S1, J) are closed as far as
the plan says.

**State: stopping point F1 (points 1 and 4) is written. F2 (points 2 and 3) is started, not finished. There is no verdict yet.**
The context guard of the helper spoke during F1; the handoff names what is left.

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

## F2, started: points 2 and 3

### Seen so far
- **No phone position keeps one line in a zone and another outside it.** (seen) `W0025-review-tests/fix/` holds no file for
  this yet; the scan was a throwaway script. On each of the three accepted geometry versions I placed 5,110 positions on the
  bundle's own lines every 0.25 m around the five places where two lines of the server's track run within 12 m of each other,
  rounded them to 5 decimals and asked `app.ride_positions` and `app.position_places`. 601 keep two lines. All of them lie
  either outside every zone, grown or not (after the switches at `coast` km 76.368 and `a1` km 6.814, up to 42.0 m apart by
  track), or inside Tel Aviv HaHagana on both lines and more than 3 m from its edges (`a1` 389 to 424 m with the zone to
  476 m, `ayalon` 6,167 to 6,209 m with the zone to 6,260 m). At the line ends of Lod and Ashkelon no position on the bundle
  line keeps two lines. So the case the brief names, a stand with one kept line in a zone and the other outside, cannot come
  from a position on the bundle line in these versions. It can come from a hostile upload up to 10 m off the track, and from
  a later geometry.

### Not done in F2
- No recording was built and run through the unchanged filter in `tools/privacy_ref` and then through the database.
- No search for a stand that still passes was run. Two leads from reading, neither run:
  1. The sum starts again at a gps sample within 3 m before a zone that lies in no stop, such as a sample of a moving group.
     The filter starts it again only when the fix is placed in the zone. Two stops of 470 s with such a group between them
     may pass C and D. It follows from the same 3 m as point 1 of the plan's section 2, but the plan does not list it.
  2. A hostile position between two lines of which only one has a zone (at a junction with a gap, up to 10 m from both)
     touches the station and is never held by it. A stand there may count as a track stop of 480 s on the other line.

## What I found right
See "What matches the plan" above. In short: the SQL says what the plan says in every sentence I compared, the three rules
are separate and each has its own tests, and the changed assertions follow the plan.

## What I did not check
- Point 2 and point 3 beyond the scan above: no honest recording, no hostile search, no verdict.
- The Python model beyond reading `recheck_legs.py` and `recheck_track.py` beside the SQL. The comparison of model and SQL
  on random rides is another helper's work and was not repeated.
- The judges of the harness (`supabase/harness`, `run_mutants.py`) and the model's own tests.
- What `rpc.finish_ride` does when `app.finish_check` raises. Nothing in the new code raises on the inputs I tried by reading.
- The numbers 3.78 m, 0.97 m and 7.07 m of the plan were taken as measured by the first review, not measured again.
