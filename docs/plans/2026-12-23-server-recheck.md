# Plan: the server re-check follows the current privacy filter

Tickets 0025 and 0032, server check C7. Written 2026-12-23 against f9c498d (SPEC.md after the third leg-rule round,
geometry 2026-12-20.3). Plan only, no code yet. A risky unit (privacy): a fresh helper checks this plan first, and the
finished work gets a full review.

**Goal.** A modified client must not get a walk, a taxi or a stay near a station published as a train ride. No ride
that the filter in `schema/privacy/SPEC.md` can produce from an honest recording may be refused beyond what the spec
already accepts.

**Limit of any server check.** The server sees positions, speeds and times that the client wrote. A client that
invents all of them consistently cannot be caught. What the checks stop is real movement sent with the filter off,
changed or old. Rules B, C and D below trust the uploaded speed. A, E, F, G and H do not, and G
(C7) bounds what a forged speed can gain.

## 0. Read this first: a fault in F7's profile blocks part of this
SPEC.md F7 step 6 places an extension tick at `min(v * tau, dist - (a/2) * (D - tau)^2)`. The second term is a
parabola that touches the line `v * tau` at the braking point and lies below it everywhere else, so the minimum is
always the parabola. The train then stands at F for `D - 2 * sqrt(dist)` seconds and covers the rest braking from
`sqrt(dist)` m/s. The text means "cruise at v, then brake". The model (`ends.py`) does what the formula says.

Measured with the model, Ben Gurion Airport to Jerusalem Navon, last fix before Tunnel 3 (about 17 km before the
platform):

| Speed before the tunnel | Slow stretch as C7 measures it | Fastest step in the run |
|---|---|---|
| 16 m/s | 840 s | 130 m/s |
| 17 m/s | 780 s | 130 m/s |
| 19 m/s | 670 s | 130 m/s |
| 22 m/s | 550 s | 129 m/s |

So C7 would refuse honest slow approaches to Navon (its cap is 600 s), and C4 (60 m/s) already quarantines every
approach longer than about 3.6 km. No stored case shows it: the 51 stored rides with an F7 run all have runs of under
1.8 km, and the fastest is under 60 m/s.

This is a filter fault: SPEC.md, the model, both ports and the fixtures change, not the server. It needs a ticket of
its own. This plan works either way:
- C7 leaves out steps with an extrapolated end (section 1, rule G), so it refuses no honest ride whether or not the
  profile is fixed.
- The rule "a run keeps train speed" (rule A5) is true only after the fix. It is a stage of its own (S5) and waits for
  it.

## 1. The checks
**Notation.** Samples in upload order. `D` is the difference of two `t_offset_s`. `L` is the track distance of two
samples on the ride's own geometry. `gps` samples next to each other in the upload are on fixes next to each other in
the leg, because the filter gives every tick between two of them a position.

**Slacks, used everywhere.**
- *Time.* Offsets are floored. If the true time is `x`, then `D < x + 1` and `D > x - 1`. For whole limits this is
  sharper than the "plus 1 s" of the ticket: a true time of at most 15 s always gives `D <= 15`, and `D > 180` proves
  a true time above 180 s. So "at most" limits need no slack. Only a speed uses `D - 1`.
- *Position.* The server projects a point with 5 decimals onto the full resolution track, the phone worked on the
  bundle simplified at 3 m. Measured over 137,361 samples of stored and fresh rides: at most 0.93 m of chainage. New
  value `position_tol_m` [3] in `server_checks` of `params.json`, called `e`. It replaces the 10 m that the F7 checks
  borrow from C1.
- *Line.* Near a junction another line can be as near as the phone's. A sample keeps every line within 1.5 m of its
  nearest distance (15 of the 137,361 samples have more than one; for 5 the nearest is not the phone's line).
- *Zones.* A rule that allows something because a sample is in a zone grows the zone by `e`; a rule that refuses
  because of it shrinks the zone by `e`.
- *Same place.* All rules see the merged stations of `f6_same_place`. Today a ride from `hamifratz-central` to
  `hamifratz-central-emek` passes C3; the filter never makes one.

**"Slow for certain"**: `L + 2e < f4_min_speed_mps * (D - 1)`. For a run of k steps taken together: `sum(L) + 2e * k <
8 * (D_total - 1)`. A train step of the filter is never slow for certain, because `|dP| <= L` and the true time is
above `D - 1`.

**Visible moving group**: gps samples in a row, each with `speed_mps >= 8`, each at most 15 s after the one before, at
least 3 of them, with a summed `L` of at least 60 m, less `2e` for each step. A row that holds the first or last gps
sample of the ride counts with any length, because F6 may have cut the rest. Every moving fix of the filter (F4) that
is in the ride is in such a group. The reverse is not true, which only makes the server milder.

All failures of rules A to F are `C3`, as the ticket says. Rule G is `C7`. A refusal is final (422).

### A. F7 target (item 1)
- *Changed since the ticket*: nothing in the rule. The open length limit was missing in the ticket; the server can see
  it, so it is added. The end station is now chosen among stations that pass, instead of choosing the nearest first
  and then failing it.

For a ride that ends with extrapolated samples (a start is the mirror image), with F the gps sample next to the run, a
candidate end station U must meet all of these:
1. U is underground, and the last sample is within 300 m + `2e` of its zone (C3).
2. The shortest path from F to U is at most `f7_max_track_m` [20000] + `2e`, with at most `f7_max_open_m` [3000] +
   `2e` outside tunnels.
3. The path from F to U meets no zone of another station (zones shrunk by `e`). This replaces `app.in_other_zone`,
   which looks at samples only and misses a zone between two samples.
4. The distance to U never grows from F outward by more than `2e` from one sample to the next.
5. *Only after the profile fix (S5)*: every run sample is at least `8 * (tau - 1 - hold) - 2e` from F, where `hold` is
   0 for a path of 3.6 km or more.
- *Why no output fails 1 to 4.* A run is kept only when F7 set U or an extension tick lies in U, and both need the 300
  m rule. Conditions 2 and 3 are F7 step 2. Positions along the profile never go back. F7 takes the shortest path that
  leaves F in its heading; the server takes the shortest path. They are the same path on the real network: 313
  qualifying positions of F (every 100 m, both headings), no difference. S2 turns this scan into a check per geometry
  version.
- *Exception for 5*: a mean speed above 60 m/s before the tunnel. C4 quarantines such a ride anyway.

### B. F7 chain gap (item 2)
- *Changed since the ticket*: the limit is 15 s, not 15 + 1 (see "Time").

F has `speed_mps >= 8`, or no speed and a step from the gps sample inward of it that is not slow for certain. When the
ride has that sample, `D <= f4_max_fix_gap_s` [15]. When F is the only gps sample the rule is silent: the fix before
it lay in the start station and F6 cut it.
- *Why no output fails.* F7 step 1 asks it of every chain fix, and G itself is in a moving group and not its first
  fix, so its neighbour inward is at most 15 s away. Largest gap in 111 rides: 15 s.

### C. Train steps and track stops (item 3)
- *Changed since the ticket*: this item is out of date and would refuse honest rides as written. Since the third round
  a leg may hold a **track stop** (up to 480 s slow on open track). Also, inside a moving group the filter goes by the
  speed field, not by positions, so a step can be slow by position in an honest ride. The `+10 m` slack also let a
  bike at 5 m/s through.

Walk the visible moving samples in order. For each pair a, b that are not in one group, and for the parts before the
first and after the last one, look at the gps steps in between. The part passes when one of these holds:
1. **Train steps.** Every step is one of:
   - not slow for certain, alone and together with its neighbours of this same kind;
   - both samples in one station (zone grown by `e`) and `D <= 15`;
   - part of the *F7 chain*: every gps step from here to the end of the ride has `D <= 15` and an outer sample with a
     speed of 8 or more, or no speed and a step not slow for certain. The mirror image counts at the start.
2. **Track stop.** a and b both exist; every step has `D <= 15`; one line holds all samples; the stretch between their
   smallest and largest chainage meets no station zone (shrunk by `e`); and the time from a to b, added to the earlier
   track stops since the last gps sample in a zone (grown by `e`), is at most `f5_track_stop_max_s` [480] plus 1 s for
   every earlier stop in the sum.

And for every step, moving or not: `D > 15` and slow for certain fails (the gap rule).
- *Why no output fails.* F5 step 3 keeps two moving fixes in one leg only for train steps or a track stop. The
  server's a and b lie inside the filter's pair, so the server's part is a part of the filter's, and each condition
  holds for a part when it holds for the whole. A track stop lies outside every zone, so F6 keeps all of it or none,
  and it never has only one end in the ride.
- *Not visible*: off fixes, the distance to the track before snapping (20 to 40 m), the direction of the groups, rule
  F5.1 (reversal), and the 2,000 m and 15 m/s limits of a leg, since the fixes that met them may lie before the start
  station.

### D. Stay in a station zone (F5 rule 2, not in the ticket)
The purpose names a stay near a station, and the ticket has no rule for it. The third round made the limit 180 s and
measures it from the first to the last fix in the zone.

Between two visible moving groups (their last and first samples included), the gps samples in one station's zone
(shrunk by `e`) span at most `f5_station_stop_split_s` [180] s. A part that is F7 chain is left out.
- *Why no output fails.* The filter splits the leg there, and the server's part lies inside the filter's. Longest stay
  seen in 787 rides: 175 s.
- *Still possible, as SPEC.md F5 says*: several stands under 180 s with fast fixes between them.

### E. Station before the target (item 4)
- *Changed since the ticket*: nothing. When a run ends (starts) at U, no gps sample of the ride lies in a zone (shrunk
  by `e`) of a station near U. The relation `app.station_near` is derived from the geometry at import; today it holds
  one row, Paatei Modiin near Modiin Center.
- *Why no output fails.* F7 step 2 asks it of all on fixes of the leg and the chain.

### F. Interpolated samples (F8, not in the ticket)
The ticket skips interpolated samples. Then a client could mark a real walk as `interpolated` and pass rules C and D.
An honest one lies on the path between its two gps neighbours x and y, at the share of the time. With `u` the offset
difference from x to the sample:
- `|L(x, s) - L(x, y) * u / D| <= L(x, y) / (D - 1) + 2e`, and the same measured from y.
- Before the first gps sample (after the last one) the ride's outer sample takes the place of the missing neighbour,
  and the gap rule of C applies to that stretch too.
- *Why no output fails.* The floors move the share by less than `1 / (D - 1)`. A cut end leaves a part of a straight,
  even movement, which is even as well. In 787 rides the error never passed `L / (D - 1)`, with nothing of `2e` used.

### G. C7, the longest slow stretch
As in SPEC.md section 5, by position only: steps between samples of any source with `L < 8 * D`, both outside every
zone; a run of them longer than `c7_max_slow_stretch_s` [600] s fails. One addition: a step with an extrapolated end
also ends the stretch (section 0). SPEC.md section 5 gets that sentence, and `slow_stretch_s` the same change, in S4
(invariant 7 of both ports uses it). Rules A and B bound a run instead: F at train speed, at most 1,200 s, always
towards an underground station.
- *Named exception*: ticket 0032, a crawl of more than 600 s whose speed field reads 8 or more. Rules C and D let
  those rides pass (the samples form moving groups), so C7 stays the only check that refuses them.

**Ticket 0032: this plan is compatible with all five options.** Options 1 to 4 change nothing here. Option 3 or 4
makes the filter stricter, so every rule here still holds. Option 5 is a config value (a higher cap) or a small change
in one function (use of speeds), and rule C already limits rides with honest speeds to 480 s. The choice stays with
the owner.

### H. C3 as it stands
- The 300 m limit gets `2e`, since exactly 300 m is allowed on the phone.
- `app.in_station_zone` (no sample inside the end stations) stays, on merged stations. `from_station` and
  `to_station` then hold the merged id, as on the phone; S2 checks that `app.ride_route` (W24) still finds the route.
- The F7 span check (1,200 + 1 s) stays.

## 2. What the prototype showed
A throwaway Python version of rules A to H ran on the server's full resolution track (scratch, not committed; S1
writes the real model from this text, not from it).

- Honest rides: 465 stored expected rides and 322 fresh ones (seeds 91000000 on, 700 recordings, drawn without the
  generator's margin check). None refused, C7 included, with a slack of 10 m on each distance, nor with
  2 m; this plan takes 6 m (`2e`). Rule A5 was off (it failed 12 stored rides because of section
  0), C7 at most 465 s.
- Older filters on the stored recordings (rides that differ from today's expected ones):

| Filter | Differ | Refused |
|---|---|---|
| before the first fix round (2205a57^) | 262 | 186 |
| before the second round (f7648b7^1) | 200 | 146 |
| before the third round (f7648b7) | 66 | 36, all by rule D |

The rest were looked at by case name only: mostly honest rides that the older filter cut differently. S4 must sort
them with the predicates of section 5.

- Tampered rides, Binyamina to Hadera West: 10 minutes at 1 m/s on open track, a walk marked interpolated, 300 s in
  Caesarea's zone, a bike into that zone, a 600 s gap, and an F7 run to Hadera West are all refused; so is a run to
  Modiin Center from a ride through Paatei Modiin.
- The same walk with the speed field forged to 9 passes rules A to F. C7 lets 600 s pass and refuses 660 s. That is
  the price of trusting the speed field, and it is what C7 is for.

## 3. SQL design
Three migrations written by hand, after 20261223200000. None edits an applied file.

**`20261223300000_w0025_geometry_relations.sql`**
- `app.track_nodes` (line ends and junction points, at most 78 per version) and `app.track_node_dist` (shortest length
  between every two nodes, at most about 6,100 rows).
- `app.station_near` (station, target).
- `app.derive_geometry(p_version)` fills all three. The migration calls it for each version present;
  `app.import_geometry` is replaced with the same body plus this call at the end, so a later geometry gets it too.
- `app.track_step` keeps its signature and reads the node table instead of running a search in PL/pgSQL. New
  `app.track_path(...)` returns the stretches of a path, for rules A2, A3 and `near`.

**`20261223300100_w0025_recheck_config.sql`**
- `filter_recheck` gains `f4_max_fix_gap_s` 15, `f4_min_fixes` 3, `f4_min_advance_m` 60, `f5_station_stop_split_s`
  180, `f5_track_stop_max_s` 480, `f7_max_track_m` 20000, `f7_max_open_m` 3000 and `f6_same_place`. It stays a
  hand-written row, compared by the harness. `position_tol_m` and `c7_max_slow_stretch_s` arrive with `config_v1`
  (below).
- `app.require_config()` lists every new key, those two included.
- The check on `app.ride_stubs.check_name` allows `C7`.

**`20261223300200_w0025_recheck_rules.sql`**

| Function | State |
|---|---|
| `app.ride_positions(p_ride_id)` | new: sample index, offset, source, speed, lines and chainages; one `track_nearest` per sample |
| `app.leg_recheck(...)` | new: rules C, D, F in one pass, returns true or false |
| `app.slow_stretch_s(...)` | new: rule G |
| `app.filter_recheck_f7` | replaced: rules A, B, E for one end and one candidate station |
| `app.filter_recheck_ends` | replaced: C3 pair over candidates that pass A, B, E |
| `app.finish_check` | replaced: C2, C3 (ends, then legs), C7, in this order |
| `app.in_other_zone` | dropped, after rule A3 covers it |

Rules read positions from one array, so no point is projected twice. Every comparison is wrapped so that NULL refuses,
as in the W06 fix round. The file ends with the revoke block.

**Cost.** Today the finish of 3,600 samples takes about 1.9 s locally (W06 review), against a statement timeout of 8
s. New: one more projection per sample, the same work `snap_ride` does once, and one pass over the array. The node
table matters for a hostile ride that changes line at every sample: the present search would run 3,599 times. S3
measures the finish of 3,600 samples, honest and hostile, five runs each. Stop and report if any passes 4 s.

**Config v1.** The generator names the file after `params_version`, which is still 1, and `check` compares that one
file. The practice on main is to write a generated file again under its old timestamp while nothing is deployed (W24
fix round, 873a3e2; ticket 0027 for the contract). So S1 writes `20261221000800_config_v1.sql` again with the
generator, on top of main's version, which no longer has the `field_value_*` keys. Once something is deployed, the way
is `params_version` 2 and a new migration.

**Contract.** `C7` is a new value of `check` in `schema/v1/response.schema.json`. Android decodes the value into the
enum `FailedCheck`, and its JSON settings do not allow unknown values (read, not tested), so Android needs `C7` before
any deploy. iOS has no such enum in this branch; S1 checks how it reads the field. The generated contract migration
holds request bodies only and does not change.

## 4. Item 7: the reference model gets the same rules
Recommendation: **yes**, as a new module `tools/ingest_ref/ingest_ref/recheck.py`.
- Without it the random comparisons break: a `long_stop` ride, which the model quarantines (C4), is refused by rule C
  on the server, and a moved interpolated sample fails rule F.
- It is rule logic, and the house rule for that is a comparison of the code with a simple model on random cases.

The model is written from this plan and SPEC.md, brute force, with the phone bundle and `privacy_ref.geo`. The SQL is
written by another helper run that does not copy it. The two use different track geometry, so a case where a value
lies within `2e` of a limit is not compared; the harness counts those cases and fails above 2 percent.

Its random rides today are gps and interpolated samples at a steady speed, with no runs. A new kind, `recheck`, takes
honest rides from the privacy generator (`gen.scenarios`, filtered by the model) and applies zero to two tampers from
the list in section 5.

## 5. Tests
**pgTAP** (new files 15 to 17, main has 12 to 14 already):
- 15, geometry relations: `station_near` holds exactly the Modiin row for each version; `track_step` equals the old
  search on 200 pairs of positions; every table is closed to all roles.
- 16, rules A, B, E, H and test 09 rewritten: 09 asserts today that a run to Hadera West passes. Its F7 rides move to
  the `a1` line (Navon and the airport) and to `modiin`.
- 17, rules C, D, F, G: for each limit one ride just inside and one just outside.
- 11 gains the new config keys in its list of missing values.

**Tampered rides that must be refused**, at least one per rule, through `rpc.finish_ride`:

| Rule | Ride | Code |
|---|---|---|
| A1 | F7 run to Hadera West (review F1) | C3 |
| A2 | F 21 km before Navon; F with 3.5 km of open track before the airport | C3 |
| A3 | run to Modiin Center past Paatei Modiin, no sample in its zone | C3 |
| A4 | a run that turns back 100 m | C3 |
| A5 | a walk marked as a run (S5) | C3 |
| B | F 600 s after the gps sample before it (review F2) | C3 |
| C | 10 minutes at 1 m/s between two stations, then the train (review F4) | C3 |
| C | 490 s slow; two of 300 s between the same stations; a bike at 5 m/s into a zone; a taxi, 600 s without a fix | C3 |
| D | 300 s on the platform of a station on the way | C3 |
| E | a run to Modiin Center with a gps sample in Paatei Modiin (ticket) | C3 |
| F | a walk marked `interpolated` | C3 |
| G | 11 minutes at 1 m/s with a speed field of 9 | C7 |
| H | HaMifratz to HaMifratz on the Emek line | C3 |

**Stored privacy fixtures** (`run_privacy_fixtures.py`):

| Mode | Runs | Passes when |
|---|---|---|
| `expected` | all expected rides on real geometries (465 today) | none is refused |
| `raw` | unchanged | far traces are refused |
| `prefix` | three older filters, each with the `params.json` of its commit | see below |
| `config` | all keys of `filter_recheck` | equal to `params.json` |
| `near` (new) | `station_near`, and the path scan of rule A | equal to the model |

`prefix` baselines: 2205a57^ (before round 1), f7648b7^1 (before round 2) and f7648b7 (before round 3). The ticket's
other name for the second one, 60ffd50^, is wrong: it already holds round 2's leg rule and gives the same 66 rides as
f7648b7. A ride must be refused when a predicate in the harness, written from SPEC.md and not from the SQL, says so: a
slow F, a stay of more than 180 s, a slow stretch into a zone. The other rides are listed, not judged.

**Random comparison**: `run_model_cases.py recheck --count 1000`, answer and check equal to the model, plus 1,000
fresh honest rides with no refusal but 0032. The kinds `validation`, `sequences`, `limits` and `concurrency` run
again, since every ride passes the new rules.

**Mutants**: each limit moved, each rule off, each `coalesce` dropped, 20 or more; a survivor gets a test.

## 6. Merge order
1. `w0027-radio-unknown` goes to main first, with 20261223100000 and new ingest fixtures.
2. This branch then takes main in. It already holds the leg rule and geometry 2026-12-20.3, which are not on main
   either. Main's `config_v1` differs, so `gen_data_migrations.py check` must be run after the merge.
3. The ingest fixtures are generated again on top of w0027's, never merged by hand.

**Functions both branches replace: none.** w0027 replaces `app.rat_class`, `app.ride_event_rows`, `app.process_ride`,
`app.stage_ride` and `app.refresh_public_stats`. This work replaces `app.import_geometry`, `app.track_step`,
`app.require_config`, `app.filter_recheck_f7`, `app.filter_recheck_ends` and `app.finish_check`. The W24 migrations on
main touch none of these. Files both change: `ingest_gen/mutations.py`, `ingest_gen/rides.py`, `ingest_gen/cli.py`,
`INTERFACE.md` and `schema/fixtures/ingest`.

The `database` job in CI is red from the moment the leg rule reaches main until S1 is in, because `config_v1` lacks
the C7 key. So the leg rule and S1 should reach main together.

## 7. Stages
Each is one helper run under about 150k tokens and ends with passing tests and a commit.

**S1. Model, config and contract.** `concurrent: no` (starts after w0027 is on main and merged in). `recheck.py` with
rules A to H without A5; unit tests per rule from the table in section 5; the `recheck` generator kind;
`position_tol_m` in `params.json`; `config_v1` written again; `C7` in the response schema and in Android's enum;
ingest fixtures generated again. No SQL rule yet. *Done when*: `ingest_ref` tests pass, `gen_data_migrations.py check`
is green, the model refuses no stored expected ride and no ride of 1,000 fresh ones except 0032.
The comparison with the database (`run_model_cases.py`) cannot pass between S1 and S3; the report says so.

**S2. Geometry relations and F7.** `concurrent: no`. Migrations 300000 and 300100, and rules A, B, E, H in 300200;
pgTAP 15, 16 and 09; the `near` and `config` modes. *Done when*: `supabase test db` passes and `expected` refuses
nothing.

**S3. Leg rules and C7.** `concurrent: no`. Rules C, D, F, G in 300200 (still unmerged, so the file may grow); pgTAP
17; the cost measurement. *Done when*: `supabase test db` passes, `expected` and `raw` pass, and the finish of 3,600
samples stays under 4 s.

**S4. Comparison and records.** `concurrent: no`. `prefix` with three baselines, all random kinds against the model,
the mutants, the SPEC.md sentence on C7 with `slow_stretch_s`, the report, tickets 0025 and 0032 updated. *Done when*:
every command of section 5 is in the report with its count.

**S5. A run keeps train speed (A5).** `concurrent: yes` with other packages. Only after the F7 profile is fixed in
SPEC.md, the model and the fixtures. Model, SQL, tests and one tampered ride.

Then the full review by a fresh helper, before the merge to main.

## 8. Open questions for the owner
**Q1. The F7 profile (section 0): when is it fixed?** It costs the project its full Jerusalem rides: they land in
quarantine.
1. A ticket and a fix now, before the third round is ported to the apps (recommended). The ports then carry both changes,
   and nothing is deployed.
2. After those ports, as a round of its own. Until then Jerusalem rides through Tunnel 3 stay in quarantine.

**Q2. Time inside a station zone with forged speeds.** C7 does not count steps in a zone, so a client that writes a
speed of 9 can still publish a stay in the zone of a station on the way, up to C4's 1,200 s at a standstill.
1. Leave it (recommended). Rule D stops everyone who does not forge speeds, and a client that forges them can forge
   positions too.
2. Let C7 count zones with a cap of 600 s. SPEC.md allows several stands under 180 s in one zone, so an honest ride
   could be refused: a new rule, with a check of its own.

Ticket 0032 stays open with the owner; nothing here waits for it.
