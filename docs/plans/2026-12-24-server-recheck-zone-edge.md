# Plan: a stand at the edge of a station zone (fix of the server re-check)

Ticket 0050. Written 2026-12-24. Plan only, no code yet. A risky unit (privacy): a fresh helper checks this plan, and
another one reviews the finished work. It changes `docs/plans/2026-12-23-server-recheck.md` ("the plan" below), rules
C, D and H. Sections 1 to 7 are the zone edge; two smaller rules of their own follow, S (section 8) and J (section 9). All words are used as defined there: gps step, part, row, slow for certain, stop, chain, `e`.

**The gap** (both halves of the full review, finding 1). A gps sample from the edge of a zone to `e` (3 m) inside it is in
the station for C, not in it for D, and inside a zone for G. Nobody counts it: 3,000 s passed the hard checks. (A stand at exactly
one place for more than 1,200 s is then quarantined by the soft check C4; one whose places move by some metres is not.) From 3 m before the edge to
the edge only G counts, 600 s. At the ride's own end stations the same holds, and H lets a sample lie up to 10 m inside.

**Goal.** The filter's own limits hold there too, and no ride that the unchanged filter can publish is refused.

## 1. The rule

The edge itself cannot be decided: the server does not know on which side of it the filter placed the fix. It does not
have to. The filter keeps a slow step in a leg in two ways only (F5 step 3), and each has its limit:
- it stands **in** a station: both fixes in one zone, at most 180 s from the first to the last fix there (F5 rule 2);
- it belongs to a **track stop**: 480 s, and the whole stretch from a to b touches no zone.
So the server asks whether one of the two fits the whole part. It never adds them up.

**D1. Stand step.** A gps step inside a part is a *stand step of S* when `D <= 15`, both samples lie in the zone of S grown
by `e` (each on at least one kept line), S is the only station for which that holds, and the step is not chain with a
speed (C.1). Any other step, a stand step of another station and the end of the part end a row of stand steps.

**D2. Held time.** For a part and a station S, take these offsets:
- of every gps sample of the part in the zone of S shrunk by `e` on every kept line (rule D as it is). None when the
  part is F7 chain from end to end;
- when a row of stand steps of S is slow for certain: read the part forward, take the first step with which such a row
  becomes slow for certain, and of it the offset of its **first** sample. Read the part backward, take the first step with
  which a row becomes slow for certain, and of it the offset of its **last** sample (last in upload order).
The held time of S is the greatest of these offsets less the least.

**C and D.** A part passes when
1. its steps are train steps (C.1, unchanged), and the held time of every station is at most `f5_station_stop_split_s`
   [180] s; or
2. it is a track stop (C.2 with all its conditions, the sum included). It then counts as a stop in later sums.

A part that fails both fails C when its steps are not train steps, else D. (A part with a sample surely in a zone can never
be a track stop, so today's rule D is contained.)

**The sum of C.2 starts again** at the last gps sample in a zone grown by `e` that lies **before the part and in no earlier
stop**. Today a stop's own samples start it again, so two stops of 470 s, the first one 1 m outside a zone, pass.

**H.** A station U is no end station of the ride when
1. a sample of any source lies `e` [3 m], not 10 m, inside its zone on every kept line; or
2. *(new)* some part has a row of stand steps of U that is slow for certain, and that part does not meet C.2 with its own
   seconds alone (at most 480, no sum).

G, C7 and everything else stay as they are.

### Why no output of the filter fails
Every part lies inside one pair of consecutive moving fixes of the filter, or is F7 chain (the plan, "Parts").
- *D1 and D2.* A row of steps that are all fast in the filter (`|dP| >= 8` m per second) is never slow for certain. So a row
  that is slow holds a step that is not. In a leg this step is a stand in a station or part of a track stop. If the pair is
  a track stop, C.2 passes, as argued in the plan. If not, every step of it is a train step, so the slow row holds a step
  with both fixes in one zone. Both samples then lie in that zone grown by `e`, and by D1 only S comes into question. Read
  forward, that step is the one that made the row slow or an earlier one: the filter has a fix in S at or before the
  offset taken. Backward the same: a fix in S at or after it. So the held time is never longer than the time between
  the first and last fix in S, and F5 rule 2 has cut the leg when that is above 180 s. Whole seconds: `D > 180` proves more
  than 180 s of true time, so no slack is needed.
- *F7 chain.* Every step of it has a speed of 8 or more, which ends the row, or none and then 8 m/s by P, which is never slow.
- *The sum.* A part that fails 1 is a track stop in the filter. Such a stretch touches no zone, so none of its fixes starts
  the filter's sum again. The samples that are left hold every fix that does.
- *H.1.* F6 publishes no sample in a zone of its own end stations (invariant 9). The server's chainage differs from the
  phone's by at most 0.97 m (scan of all lines, the plan, "Position"), and `e` is 3 m.
- *H.2.* By the same invariant no step is a stand in U. So the slow row lies in a track stop, F6 keeps a track stop whole,
  and C.2 holds for it. The station the filter chose is therefore never ruled out, whatever other station is near. This is
  why H asks it and C does not leave out "the two end stations" after H: four pairs of stations have zones less than
  612 m apart (Kiryat Haim and Kiryat Motzkin 207 m), and there H could have picked the other one.

### Can the limits follow each other in one honest leg?
- *480 s and 180 s.* Yes, but never in one part. Between them lie a moving group and two parts, and each part has its own
  limit. In one pair of moving fixes the filter takes one or the other for the whole stretch.
- *Several stands of 180 s in one zone.* Yes, with a moving group between them. Each counts alone, as SPEC.md F5 (3) says.
- *A slow approach.* Under 8 m/s with a fix outside the zone the filter cuts the leg. Inside the zone it is part of the 180 s.
- *Fast steps add time without a limit.* A step into the zone may last (zone length) / 8, up to 134 s at 1,072 m. Fixes
  without a speed that go to and fro at 8 m/s are train steps for as long as they like. Hence D2 counts only what is
  slow for certain, and not the time between samples that touch the zone.
- *Two kept lines.* No point within 3 m of a zone edge keeps two lines, in all three versions. If one did, its longer step is
  milder. Two zones that touch: D1 counts for neither.

### The other rules, and why they lose

| Rule | Why not |
|---|---|
| **span 480**: time between the samples of a part that touch the grown zone, at most 480 s (the reviewer's direction) | Refuses an output: a ride of 980 s with 600 s of fast fixes without a speed, 16 m to and fro over Caesarea's edge. The unchanged filter publishes it. And it leaves 480 s where 180 s can be proven, also at the ride's ends |
| **span 180** | refuses many outputs: every track stop and every slow way in, see section 2 |
| **shrunk C**: a stand counts as in a station only in the zone shrunk by `e` | refuses every honest stand in the 3 m |
| G on zones shrunk by `e` | leaves 600 s, and 600 s more after each fast step |

## 2. Measured
Throwaway of the rules in the model (not committed), seeds 950000000 and up, geometry 2026-12-20.3.

| Rides | Count | today | span 480 | span 180 | shrunk C | **new** |
|---|---|---|---|---|---|---|
| stored expected rides | 690 | 0 | 0 | 0 | 7 | **0** |
| fresh honest (`plain`, `special`, `signal`, `long_run`) | 1,040 | 0 | 0 | 0 | 23 | **0** |
| fresh honest with stands put at zone edges, of 1,040 recordings | 218 | 0 | 0 | 38 | 19 | **0** |
| the same stands, up to 1,500 s, through a filter without F5 rule 2 or without F5 step 3 | 57 | 22 | 26 | 36 | 29 | **34** |

The columns count refused rides.

The edge recordings hold stands from 4.5 m outside to 4.5 m inside an edge, most of them within 25 s of 180 or 480 s, with
ticks of 1 to 10 s, along-track noise up to 2 m, missing speeds and fixes, both ways, and fast zigzags.
Of the 218 rides, 51 hold a stand of 60 s or more that shows only within 3 m of an edge, and 34 one of more than 180 s (track
stops). The server found the filter's own station pair for every honest ride. No sample lay deeper than 0.45 m in a zone of its
own end stations. The new rule refuses 12 rides of broken filters that pass today.

**The reviewers' rides**: every stand of 185 to 3,000 s from 2 m before to 1 m inside the edge is refused, with and without speeds
and to and fro by 3.4 m. So are 10 s, 30 s and 1,150 s of gps samples 1 m inside the last station, 1,150 s inside the first,
and 175 s at 8 m inside. A stand of 170 s 1 m inside a station on the way passes, as it must.

Of 127 rides of the kind `broken` (seeds as above; the run was stopped there for time, 1,000 were planned) 93 are refused today and the same 93 by
the new rule: random recordings hardly ever stand at an edge. Not run: the three older filters of `prefix` (they need the harness), and the SQL.

## 3. What stays open
1. **A track stop up to 3 m too far in.** When fast samples bracket the stand and no sample of the part is more than 3 m
   inside, it may last 480 s and not 180. The filter allows the same 480 s up to the edge itself. At the ride's ends this is
   the only stand that passes, and only with a fast gps sample after it (before it at the start). The server cannot refuse it:
   an honest signal stop 1 m outside looks the same.
2. **A sample every second that goes to and fro by 2 m or more** is never slow for certain. In the 3 m inside an edge that
   still has no hard limit (C4 quarantines only an exact stand above 1,200 s). Both apps tick every 5 s; there a step has to be 26 m. This is ticket 0040, which
   closes it with a least spacing of samples.
3. At an end, a step of 1 or 2 s, and the 15 s of interpolated samples the owner accepted (decision 36).

For the owner: *After the fix a stay at the edge of a station is limited like any other: 3 minutes in a station on the way, and
8 minutes only when it looks like a train waiting at a signal, at most 3 m inside the edge; at the first and last station
no other stay passes. A phone that sent a position every second could still get around it; our apps send one every 5 seconds.*

## 4. The work
**Migrations: edit 300200 and 300300 in place, and add one new file.** `leg_recheck` is one function of 230 lines. A later
migration would hold it a second time, with about 40 lines changed, and leave a dead privacy check in the repository. The
branch is not on main, nothing is deployed, and the plan rewrites files of its own the same way (config v1, section 3). Local
databases need a reset. **Only after `w0025-server-recheck` is merged**: its mutants quote the text of these functions.

| File | Change |
|---|---|
| `supabase/migrations/20261223300250_w0025_station_stands.sql` (new) | `app.stand_rows(...)`: per part and station the two offsets of D2 from the rows of stand steps. Arrays in, no table read; `app.steps_slow` with a binary search from each end, as `app.chain_length` does (a slow row stays slow when it grows). NULL counts as slow |
| `20261223300200_w0025_recheck_ends.sql` | `filter_recheck_ends` gets `p_stood text[]`; `tol` is `position_tol_m`; a null `p_stood` refuses |
| `20261223300300_w0025_recheck_legs.sql` | `leg_recheck` returns `failed` and `stood`; C and D as above; the restart is `last_touch[part.a - 1] > stop_to`; `finish_check` calls the legs first and hands `stood` to the ends. Both answer C3, so no answer changes its name. The legs now also see rides that fail A0: they must answer, not raise |
| `ingest_ref/recheck_legs.py`, `recheck_ends.py`, `checks.py` | the same rule: `stand_rows`, `stood`, `passes_through` with `e`; `zone_tol_m` goes |
| `tests/recheck_slow.py` | D2 by its definition: every row tried, no running value; `stood` too |
| `ingest_gen/recheck_cases.py`, `tampers.py` | `moved_answers` without `zone_tol_m`; tampers `edge_stand` (way and ends) and `edge_stops` |
| `supabase/harness/legs_checks.py`, `ends_checks.py`, `ends_rides.py`, `time_finish.py`, `mutants_*.py` | the new signatures, rides at the edges, mutants of section 5 |
| `schema/fixtures/ingest` | by `make_fixtures`, never by hand; two new cases: 1,150 s 1 m inside on the way, and at the end |
| the plan, sections 1 C, D, H, 5 and "Limit of any server check" | the text of section 1 and point 1 of section 3 |
| `SPEC.md` | nothing in F1 to F11: the filter does not change. One sentence at invariant 9: the server relies on it with `position_tol_m` |
| ticket 0050, 0040, `DECISIONS.md`, the report W0025 | closed with numbers; 0040 gets point 2 of section 3 |

**Finding 2 of the legs review** (two steps of 16 s and 115 m in a zone) needs no new test: `19_recheck_rides` in
`w0025-server-recheck` holds "C: a step of 16 s inside a station is in the row", 30 m (refused) and 40 m, which fails without
`k.d <= max_gap`. Two rides of the same file change their answer from pass to C, since the sum no longer starts again at a
stop's own sample: "the station is at the last fix of the first stop" and "the station is inside the second stop". In
`16_recheck_ends` the ride "H: 10 m inside" moves to 3 m.

**Time of the finish.** No new track step: the rows use the metres that are there. Up to 2 * 12 row tests over at most 3,600
steps, only for a row that is slow and either longer than 180 s or at a station near an end. Expected under 0.3 s, so at most
about 3.5 s. This is an estimate. `time_finish.py` gets a hostile ride for it, 3,600 gps samples in the strip. Stop and report above 4 s.

## 5. Tests
- **pgTAP 20, `20_recheck_zone_edge.test.sql`**, both ways round: 1 m inside, 180 s pass and 185 s do not; the same 2 m before the edge;
  without speeds; to and fro by 3.4 m; 100 s at the edge and 100 s deeper in one part (D); the same with a moving group between
  them (passes); a stop of 480 s at the exit edge (passes) and 481 s (C or D by its steps); two stops of 300 s of which the first touches
  the grown zone (C); the 600 s of fast fixes without a speed (passes). H: 2.9 and 3.1 m inside; 10 s of stand 1 m inside the last and
  the first station (refused); a stop of 470 s and one fast fix there (passes); a stand at the edge of Kiryat Motzkin on
  a ride from Kiryat Haim with a tick gap over the zone (passes, from Kiryat Haim). A missing config value refuses.
- **Model against slow model**, `test_recheck_random.py`: the present 3,000 rides, and 3,000 that stand within 5 m of an edge
  (whole metres, so ties are exact), `stood` compared too. At least 2 percent refused by the new part of D alone, 2 percent by H.2
  alone, and 2 percent passing with a stand of more than half the limit.
- **SQL against the model**: `legs` and `ends` with such rides per version; `recheck --count 1000` with the new tampers.
- **Honest**: `expected` (none refused), 1,000 `honest`, and a test with the edge generator of section 2, 200 recordings.
- **Mutants**: forward and backward start one step off; 180 to 181; rows not ended by a second station, by a gap, by chain;
  only one of the two offsets; the zone not grown; the restart with the stop's own samples; H.2 off; H.2 without the track
  stop; `e` back to 10 m; `stood` dropped in `finish_check`.

## 6. Stopping points
Each is one helper run under 150k tokens and ends with passing tests and a commit.
- **Z1. Model.** Model, slow model, tests, generator, tampers, the plan's text. *End*: all of `tools/ingest_ref` passes, no stored
  or fresh honest ride refused. Ingest fixtures again. The database does not match yet.
- **Z2. SQL.** The merge of `w0025-server-recheck` comes first. Then the three migrations, pgTAP 16, 17, 19 and 20, harness signatures.
  *End*: `supabase test db`, `expected`, `raw`, `legs`, `ends`, and the time below 4 s.
- **Z3. Comparison and records.** `recheck`, `broken`, `honest`, `prefix`, mutants, ticket, decision, report.
  *End*: ready for a full review of this unit by a fresh helper.

## 7. Questions for the owner
None. The rules publish nothing new and refuse no honest ride. Section 3 is for his information.

## 8. Rule S: the F7 chain ends where the train is certain (ends review, finding 6)
A rule of its own, with its own tests and mutants. It changes only what counts as **chain** in C.1, D and D1.

**The gap.** Counted from one end of the ride, the chain of C.1 can reach the other end. Then the step of up to 15 s into a last gps
sample at rest is chain and passes at any pace, and the 15 s of interpolated samples follow: 30 s with a real fix at rest
among them. Decision 36 accepts 15 s with no gps sample among them. The rule below closes it; the text of decision 36 stays.

**The rule.** A step is chain towards the end of the ride when it is so today, and also
- **S1**: its inner sample has a speed of 8 or more, or none (today only the outer one is asked, here and farther out);
- **S2**: its inner sample does not come before the last sample of the last *sure group*. A ride without one has only S1.
The mirror image counts at the start: no chain step ends after the first sample of the first sure group.

**Sure group**: at least `f4_min_fixes` [3] gps samples with no sample of any source between them, each with a speed of 8 or more, each
step with `D < 15`, every sample with one kept line, the same for all, every step in the same direction and longer than `2e`,
and a summed `L` of at least `f4_min_advance_m` [60] + `2e`.

**Why no output fails.** *S2.* A sure group lies in a moving group of the filter (F4). An off fix in between would show as an interpolated sample
(F8). `D < 15` proves a true gap under 15 s, and the slacks prove the direction and the 60 m on the phone's own line. A
ride is part of one leg, a leg runs from its first moving fix to its last, and the chain of F7 step 1 lies wholly outside of these two:
after G at the arrival, before G at the departure. So no chain step of the filter lies inside of a sure group. *S1.* The inner
sample of a chain step is a chain fix or G. G is a moving fix, and a chain fix has a speed of 8 or more or none.
- *A chain that ends in the ride, and F6.* F6 cuts ticks and adds none, so the order of chain, G and groups stays.
- *A ride without speeds, or one that F6 cut down to chain fixes.* It has no sure group, so S2 asks nothing.
- *The reviewer's direction* (stop at the last visible moving group) goes too far. A row with the first or last gps sample is a visible group with any
  length, also when it is chain. In a ride cut down to chain fixes with a speed at every second one, the steps after that
  row would be tested by position. The filter goes by the speed field there and publishes them. Argued from F7 step 1; no such recording was built.

**Measured**: the reviewer's rides (a last sample at rest with speed 0, without a speed, and the mirror image) go from accepted to C. The ride
with only the accepted 15 s passes. Honest rides: table in section 10.

**Left open.** A last sample at rest **without a speed**, in a ride without any sure group (a missing speed at every second fix, for
example), still passes: 15 s and then the 15 s of decision 36. It cannot be refused by this argument: the filter publishes the same samples when they are
F7 chain. Both apps send a speed with nearly every fix, so for them this is theory.

## 9. Rule J: a step keeps its line (legs review, finding 3)
The zone edge rule does **not** cover this place: it is outside every zone. Rule J does, and is one condition in one function.

**The gap.** Just after a switch a position keeps both lines, `m` metres after it on each, so its two kept positions lie `2m` apart by
track. The step between two samples there gets the longest pair, so a phone at rest looks fast: C is silent from 34 m on, G from 40 m.

**The rule.** `L` of a step between two **gps** samples next to each other is the longest over their pairs of kept positions, as today, but a pair on two different
lines counts only when the later sample does not keep the line of the earlier one. Any other step stays as it is. It holds wherever
`app.position_step` is used: B, C, G, the groups and the chain. A5 and F take their metres elsewhere and do not change.

**Why no output fails.** F8a: an on fix stays on the line of the on fix before it while that line is less than 15 m
(`f8_line_switch_m`) farther than the nearest. The uploaded place is the fix put on its line. When that place keeps another line, it is
at most 4 m from it on the server's track, and at most 3 m of simplification come on top. The fix itself is then at most 7 m
farther from that line than from its own. So when the later sample keeps the filter's line of the earlier one, the filter placed it there. The filter's own pair is always
among those that count, and the longest of them is at least as long. Two gps samples next to each other are on fixes next to
each other in one run, so F8a's "previous on fix" is the earlier one. For an interpolated sample F8a does not hold (F8 walks the path over the junction), so it is left out.

**Measured**: at the bundle position 21 m along `east`, stands of 500 s (C), 1,195 s and 3,000 s (C and G) go from accepted to refused.
**Left open**: nothing for positions the app uploads. A stand there is then limited like any on open track.

**Correction of the old plan**, section 1, "Line". The sentence "two kept positions are more than 32 m apart by track in one place only [...] inside a
station zone" is wrong: its scan took points on the full track. New text: "Of the positions a phone can upload (on its bundle line, 5 decimals), 98 outside
every zone keep two lines, up to 42.0 m apart by track, six of them 34 m or more: after the switches at `coast` km 76.368 and
`a1` km 6.814. Rule J keeps a stand there from looking fast."

## 10. S and J: measurements, work, tests
Each rule alone and all three together, on fresh seeds (960000000 and up):

| Honest rides | Count | S alone | J alone | all three | with an F7 run | with a sample on two lines |
|---|---|---|---|---|---|---|
| stored expected rides | 690 | 0 | 0 | 0 | 108 | 15 |
| fresh honest | 1,000 | 0 | 0 | 0 | 327 | 57 |
| stands at zone edges | 114 | 0 | 0 | 0 | 16 | 0 |
| track stops within 45 m of a junction | 222 | 0 | 0 | 0 | 0 | 7 |
| track stops 4 to 24 m from the switches at `coast` km 76.368 and `a1` km 6.814 | 67 | 0 | 0 | 0 | 0 | 37 |
| runs into underground stations, speeds taken out | 40 | 0 | 0 | 0 | 3 | 2 |

The columns S, J and all three count refused rides. None was refused. Thin spots: only 7 of the
honest rides checked have no sure group, and only 40 rides came out of 400 recordings with the speeds taken out. Z1 makes more of both. Not run: S and J on
the rides of broken filters.

**Work.** S: `app.chain_length` stays; `leg_recheck` caps `chain_start` and `chain_end` by the first and last sure group, found in the loop that finds the
visible groups, and by S1. J: `app.position_step` in `20261223300150_w0025_ride_positions.sql`, edited in place for the reasons of
section 4. In the model `chain_steps` and `RideTrack.step`, in the slow model the same two by definition. No new track step in either, J saves some.
**pgTAP 20** gets for S: the reviewer's six rides, both ways round; a sure group with 2 samples, with an interpolated sample inside, with `D` 14 and 15, with
65.9 and 66 m. For J: the stand at the switch (500 s, C), a train that changes lines there (passes), an earlier sample whose line the later one does
not keep (the long pair counts), an interpolated neighbour (unchanged).
**Random rides**: `test_recheck_random.py` has samples with two lines and chains already; 2 percent each must be refused by S alone and by J alone.
**Mutants**: S1 off, S2 off, first for last group, `D <= 15`, no `2e`, interpolated samples allowed; J for every source, J with earlier and later exchanged, J off.
**Stopping points**: S and J go into Z1 and Z2 as commits of their own, after the zone edge. If a run gets long, Z1b and Z2b hold them.
**Records**: decision 36 stays word for word. Ticket 0050 names all three findings.
