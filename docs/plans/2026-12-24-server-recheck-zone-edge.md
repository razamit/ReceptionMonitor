# Plan: a stand at the edge of a station zone (fix of the server re-check)

Ticket 0050. Written 2026-12-24, checked the same day (`docs/reviews/2026-12-24-zone-edge-plan-check.md`) and rewritten to
what is built. A risky unit (privacy): another fresh helper reviews the finished work. It changes
`docs/plans/2026-12-23-server-recheck.md` ("the old plan"), whose section 1 holds the rules as they now are. All words are used as
defined there: gps step, part, slow for certain, stop, chain, `e` (3 m).

Three rules, each with its own tests:
- **the zone edge** (sections 1 to 3): a stand from 3 m before the edge of a station zone to 3 m inside it;
- **S** (section 4): a last sample at rest that counts as F7 chain;
- **J** (section 5): a stand just after a switch, which looks fast.

**Goal.** The filter's own limits hold in these places too, and no ride that the unchanged filter can publish is refused.

## 1. The zone edge
**The gap** (both halves of the full review, finding 1). A gps sample from the edge of a zone to 3 m inside it is in the station
for C, not in it for D, and inside a zone for G. Nobody counts it: 3,000 s passed the hard checks. From 3 m before the edge to the
edge only G counts, 600 s. At the ride's own end stations the same holds, and H let a sample lie up to 10 m inside.

The edge itself cannot be decided: the server does not know on which side of it the filter placed the fix. It does not
have to. The filter keeps a slow step in a leg in two ways only (F5 step 3), and each has its limit:
- it stands **in** a station: both fixes in one zone, at most 180 s from the first to the last fix there (F5 rule 2);
- it belongs to a **track stop**: 480 s, and the whole stretch from a to b touches no zone.

So the server asks whether one of the two fits the whole part. It never adds them up.

**D1. Stand step.** A gps step inside a part is a *stand step of S* when `D <= 15`, both samples lie in the zone of S grown
by `e` (each on at least one kept line), S is the only station for which that holds, and the step is not chain with a
speed (C.1).

A stand step can lie wholly in the 3 m outside the edge. The server then takes it as a stand in S: it gets the 180 s of a station, it is
not asked as a track stop, and its samples start the 480 s sum again. The filter saw open track there. This is the price of growing the
zone by `e`, which is what keeps an honest stand at the edge from being refused. Section 2, point 5, says what passes because of it.

**D2. Held time.** For a part and a station S, take these offsets:
- of every gps sample of the part in the zone of S shrunk by `e` on every kept line. None when the part is F7 chain from end to end;
- of both samples of every stand step of S that is slow for certain by itself.

The held time of S is the greatest of these offsets less the least.

**C and D.** A part passes when
1. its steps are train steps (C.1), and the held time of every station is at most `f5_station_stop_split_s` [180] s; or
2. it is a track stop (C.2 with all its conditions, the sum included). It then counts as a stop in later sums.

A part that fails both fails C when its steps are not train steps, else D. It is no stop.

**The sum of C.2 starts again** at the last gps sample in a zone grown by `e` that lies before the part and in no earlier
stop. Before, a stop's own samples started it again, so two stops of 470 s, the first one 1 m outside a zone, passed.

**H.** A station U is no end station of the ride when
1. a sample of any source lies `e` [3 m], not 10 m, inside its zone on every kept line; or
2. some part has a stand step of U that is slow for certain by itself, and that part does not meet C.2 with its own seconds
   alone (at most 480, no sum).

### Why no output of the filter fails
Every part lies inside one pair of consecutive moving fixes of the filter, or is F7 chain (the old plan, "Parts").
- *One slow step is enough to know.* Take a stand step of S that is slow for certain by itself. A step that the filter counts as
  fast has `|dP| >= 8 * seconds`, and no such step is ever slow for certain. So the filter saw this one step slow. It is not F7 chain
  either: a chain step with a speed is left out by D1, and one without a speed has 8 m/s by position in the filter. So the
  step lies in a pair of moving fixes, and F5 step 3 kept that pair in one leg. Then
  - the pair is a track stop, and the part passes by 2, as the old plan argues for C.2; or
  - every step of the pair is a train step. This one is slow, so it is a stand: both its fixes lie in one zone. Both samples then lie
    in that zone grown by `e`, and D1 names S as the only station for which that holds. **Both fixes of the step lie in S.**
- *Held time.* A sample in the zone shrunk by `e` on every kept line is a fix in S as well. So every offset of D2 belongs to
  a fix in S, and the held time is never longer than the time from the first to the last fix there. Above 180 s F5 rule 2 has cut the
  leg. `D > 180` in whole seconds proves more than 180 s of true time, so no slack is needed.
- *Why not rows of steps.* A row can be slow for certain while its slow step lies elsewhere in it. The step that completes it can lie
  outside the real zone, and its offset is then no fix in S. The first version of this plan counted 182 s where the filter saw 177.
  With single steps each offset stands for itself.
- *The sum.* A part that fails 1 is a track stop in the filter. Such a stretch touches no zone, so none of its fixes starts
  the filter's sum again. The samples that are left hold every fix that does.
- *H.1.* F6 publishes no sample in a zone of its own end stations (invariant 9). The server's chainage differs from the
  phone's by at most 0.97 m, and `e` is 3 m.
- *H.2.* By the same invariant no step is a stand in U. So the slow step lies in a track stop, F6 keeps a track stop whole,
  and C.2 holds for it. The station the filter chose is therefore never ruled out, whatever other station is near. This is
  why H asks it and C does not leave out "the two end stations" after H: Kiryat Haim and Kiryat Motzkin have zones 207 m apart, and
  there H could have picked the other one.

**Can the limits follow each other in one honest leg?** 480 s and 180 s can, but never in one part: between them lie a moving group
and two parts. Several stands of 180 s in one zone can too, with a moving group between them, as SPEC.md F5 (3) says. Fast steps add
time without a limit: fixes without a speed that go to and fro at 8 m/s are train steps for as long as they like. Hence D2 counts only what is
slow for certain, and not the time between samples that touch the zone. A limit of 480 s for all samples that touch the grown zone (the
reviewer's direction) refuses such a ride of 980 s, which the filter publishes.

## 2. What stays open at the zone edge
1. **A track stop up to 3 m too far in.** When fast samples bracket the stand and no sample of the part is more than 3 m
   inside, it may last 480 s and not 180. The filter allows the same 480 s up to the edge itself. The server cannot refuse it:
   at an edge that is not the end of a line (133 of 152 are not), an honest signal stop 1 m outside looks the same.
   The same holds where a line ends inside a zone and another line goes on: the last 3 m of the one and the first 3 m of the other are not in
   the zone shrunk by `e`, in the middle of the station. Seen at Ashkelon, where `ayalon` ends and `negev-west` starts 118 m from the
   station's point: 470 s at rest 1.9 m before the end of `ayalon`, or 1 m after the start of `negev-west`, pass as a track stop when the
   sample before the stand and the sample after it lie at that place with a speed field of 8 or more. 485 s are refused, and so is the
   stand when those two samples lie 6.1 m before the line's end. No train shows 8 m/s at a place where it rests 5 s later, so this takes
   a made-up speed on two samples; one on every sample is point 7. The phone bundle has four more such places, not run on the database:
   Lod (`south`), HaMifratz (`emek`), Rosh HaAyin North and Tel Aviv University.
2. **A sample every 1 or 2 s.** A step is slow for certain by itself below `8 * (D - 1) - 6` metres: 26 m in 5 s, 10 m in 3 s, 2 m in 2 s,
   and never in 1 s. A stand of 1,000 s, 0.5 m inside an edge on the way:

   | Sample every | places move by | answer |
   |---|---|---|
   | 1 s | any | passes |
   | 2 s | 0 or 1 m | refused |
   | 2 s | 2 m | passes |
   | 3 or 4 s | 0 to 4 m | refused |

   Of these, C4 quarantines only an exact stand above 1,200 s. Both apps tick every 5 s. Ticket 0040 closes it with a least spacing of samples.
3. **Kiryat Motzkin and Kiryat Haim.** Where the next station's zone is less than 306 m away (today only these two, 207 m) a ride may end or
   begin with a stand of up to 180 s in the nearer one: H rules that one out and takes the other. The unchanged filter publishes the same.
4. At an end, a step of 1 or 2 s, and the 15 s of interpolated samples the owner accepted (decision 36).
5. **A stand up to 3 m outside the edge counts as a stand in the station.** Up to 180 s at rest in the 3 m before a zone, or in the 3 m
   after its far end, pass as a stand in that station, also right after a track stop: 470 s on open track and then 170 s 2 m before
   the zone passed, 640 s in one ride. The filter cuts such a ride, because for it the stand is on open track and runs on into the
   zone. The server does not tell the two apart: its tolerance `e` is 3 m, of which 0.97 m is the measured difference and the rest
   is margin. The seconds are no more than an output of the filter can hold: the filter publishes a stop of 470 s 1 m before a zone
   followed by a stand of 175 s 84 m inside it. A smaller tolerance on the outward side would refuse these rides. Nobody has
   measured it on honest rides. Beside Kiryat Motzkin the same stand, 2 m after the zone, ends a ride that the server names "to
   Kiryat Haim", as in point 3. Decided by the conductor on 2026-12-24: text, no code.
6. **The 480 s sum starts again at a fast sample up to 3 m before a zone.** Two stops of 470 s pass when one sample of the moving
   group between them lies within 3 m before a zone and the second stop starts within 6 m of it. The filter starts its sum again
   only at a fix inside a zone. This takes two samples with a fast speed field less than 6 m apart: a sample every second or
   less (ticket 0040), or a speed field that does not fit the places (the old plan, "Limit of any server check"). The filter itself
   publishes two stops of 470 s with a zone passed at speed between them, and rule G bounds each slow stretch at 600 s.
7. **Steps inside a visible moving group.** A row of samples whose speed field reads 8 or more is a group of any length, and its
   steps lie in no part. So D1, D2 and H.2 do not ask them, and S does not either, since it is about a slow speed field. A stand
   there needs a phone that reports 8 m/s or more at rest, or a made-up speed. This is the limit of ticket 0032 and it was there before
   this fix. Outside the zones G (600 s) still counts, for it does not read the speed field. Inside a zone such a stay passes for as long as a
   ride may last (the old plan, "Limit of any server check").

For the owner: *After the fix a stay at the edge of a station is limited like any other: 3 minutes in a station on the way, and
8 minutes only when it looks like a train waiting at a signal, at most 3 m inside the edge; at the first and last station
no other stay passes, with one exception, Kiryat Motzkin and Kiryat Haim, which lie 207 m apart: there a ride can end or begin with up to 3 minutes in the
nearer one. A phone that sent a position every second or every two seconds could still get around it; our apps send one every 5 seconds. So could a phone that reported a
train's speed while it rests. One more limit of the same size: a stay of up to 3 minutes in the 3 m just outside a station's edge, before the station
or after it, is treated like a stay inside the station, because the server allows 3 m of error in every position. So a ride can show 8 minutes at
a signal and then 3 minutes just outside the station. The app publishes the same minutes when the 3 minutes are inside the station, so this limit lets
no longer stay out, only one up to 3 m outside the edge.*

## 3. What was measured before the build
The planner's table (rows in place of single steps) and the checker's rides are in the check and in the history of this file (0f04a22). In short:
706 random honest rides aimed at the proof, with ticks from 250 ms, gave no refusal with single steps, and every stand of 185 to 3,000 s from 2 m
before to 2 m inside the edge was refused with a sample every 5 s. The measurements of the build are in section 7.

## 4. Rule S: the inner sample of a chain step is fast too (ends review, finding 6)
**The gap.** Counted from one end of the ride, the chain of C.1 can reach the other end. Then the step of up to 15 s into a last gps
sample at rest is chain and passes at any pace, and the 15 s of interpolated samples follow: 30 s with a real fix at rest
among them. Decision 36 accepts 15 s with no gps sample among them.

**The rule.** A step is chain towards the end of the ride when it is so today, and its inner sample has a speed of 8 or more, or none
(before, only the outer sample was asked, here and farther out). The mirror image counts at the start. It changes only what counts as
**chain** in C.1, D and D1.

**Why no output fails.** The inner sample of a chain step of the filter is a chain fix or G (F7 step 1). G is a moving fix, and a chain fix has a
speed of 8 or more or none. F6 cuts ticks and adds none, so the order of chain, G and groups stays.

**Left open.** A last sample at rest **without a speed** still passes: 15 s, and then the 15 s of decision 36. Both apps
send a speed with nearly every fix. The planned second half of the rule (S2, the chain ends at the last group that surely moves) would have refused it in a
ride with such a group. It needs eight conditions and a loop in three places for this one line, so it is not built.

## 5. Rule J: a step keeps its line (legs review, finding 3)
**The gap.** Just after a switch a position keeps both lines, `m` metres after it on each, so its two kept positions lie `2m` apart by
track. The step between two samples there got the longest pair, so a phone at rest looked fast: with a sample every 5 s C was silent from 34 m on, G from 40 m.

**The rule.** `L` of a step between two **gps** samples next to each other is the longest over their pairs of kept positions, as before, but a pair on two different
lines counts only when the later sample does not keep the line of the earlier one. Any other step stays as it is. It holds wherever
the step between two samples is used: B, C, G, the groups and the chain. A5 and F take their metres elsewhere and do not change.

**Why no output fails.** F8a: an on fix stays on the line of the on fix before it while that line is less than 15 m
(`f8_line_switch_m`) farther than the nearest. The uploaded place is the fix put on its own line. That line can be up to 3.78 m from the place on the
server's track, another kept line is at most 4 m farther than the nearest one, and at most 3 m of simplification come on top. So the fix is at most
10.8 m farther from that other line than from its own (measured on 309,809 uploaded places: at most 7.07 m), still below 15 m. So when the later sample
keeps the filter's line of the earlier one, the filter placed it there. The filter's own pair is always
among those that count, and the longest of them is at least as long. Two gps samples next to each other are on fixes next to
each other in one run, so F8a's "previous on fix" is the earlier one. For an interpolated sample F8a does not hold (F8 walks the path over the junction), so it is left out.

**Left open**: nothing for a stand at one place. Two places beside the switch, one on each line, that are uploaded in turn pass, because there the
later sample never keeps the earlier one's line. The nearest such pair is `coast` 76,386 m and `east` 22 m: 44 m apart by track, 6.2 m
apart on the ground. With a sample every 5 s it passed C, D and G for 1,000 s, with speed 0 and without speeds. On plain track a to and fro
of 30 m is refused and one of 45 m passes, as in the filter. One sample that stays on the line of the one before it is slow for certain and
C refuses the ride. The unchanged filter never changes line this way (F8a).

**The model's own track is the phone bundle.** At the switch of the finding (21 m along `east`) a place keeps one line there and two on the server's track. So the
tests of J in Python use rides with two lines given by hand, and the ones at the real switch belong in pgTAP.

## 6. The work
**Migrations: edit 300150, 300200 and 300300 in place.** `leg_recheck` is one function of 230 lines. A later migration would hold it a second time and leave a
dead privacy check in the repository. The branch is not on main, nothing is deployed, and no branch holds a later migration that quotes them. Local
databases need a reset. No new migration and no new work per sample at the finish: `leg_recheck` has the seconds, metres and stations of every step already.
**Only after `w0025-server-recheck` is merged**: its mutants quote the text of these functions.

| File | Change | Stage |
|---|---|---|
| `ingest_ref/recheck_legs.py`, `recheck_ends.py`, `recheck_track.py`, `checks.py` | the three rules; `zone_tol_m` goes | Z1 |
| `tests/recheck_slow.py` and the tests of the re-check; `recheck_rides.refusals` finds the stations with `stood` | the same by definition | Z1 |
| `ingest_gen/recheck_cases.py`, `tampers.py`, `edge_rides.py` (new) | `moved_answers` without `zone_tol_m`; new tampers; honest recordings with stands at edges | Z1 |
| `INTERFACE.md`; `SPEC.md` invariant 9 and section 5 C7 (nothing in F1 to F11); the old plan, section 1 and "Limit of any server check" | text | Z1 |
| `schema/fixtures/ingest` | by `make_fixtures`; two new cases: 1,150 s 1 m inside on the way, and at the end | Z1 |
| `20261223300150_w0025_ride_positions.sql` | J in `app.position_step` | Z2 |
| `20261223300200_w0025_recheck_ends.sql` | `filter_recheck_ends` gets `p_stood text[]`, null refuses; `tol` is `position_tol_m`; its own `finish_check`, which 300300 replaces, passes `'{}'` | Z2 |
| `20261223300300_w0025_recheck_legs.sql` | `leg_recheck` returns `failed` and `stood`; C and D as above; S1; the restart is `last_touch[part.a - 1] > stop_to`; `finish_check` calls the legs first and hands `stood` to the ends. The legs then also see rides that fail A0: they must answer, not raise | Z2 |
| pgTAP 09, 16, 17, 18, 19 (they call these functions, or a ride changes its answer) and the new `20_recheck_zone_edge` | signatures and rides, J at the real switch | Z2 |
| `supabase/harness/`: `legs_checks.py`, `ends_checks.py`, `ends_rides.py`, `time_finish.py`, `mutants_*.py` (`mutants_track.py` quotes `position_step` in four places) | signatures, rides at the edges, mutants | Z2, Z3 |
| ticket 0050, 0040, `DECISIONS.md`, the report W0025 | closed with numbers; 0040 gets point 2 of section 2 | Z3 |

**Tests in Python**: 180 and 185 s 1 m inside and 2 m before the edge, both ways round, without speeds, to and fro by 3.4 m; 100 s at the edge and 100 s deeper in one
part (D); the same with a moving group between them (passes); a stop of 480 and 481 s at the exit edge; two stops of which the first touches the grown zone (C); 600 s
of fast fixes without a speed (passes); a step of 25.9 and 26.1 m in 5 s; the checker's ride of 177 s with ticks under half a second (passes); H at 2.9 and 3 m,
with 10 s of stand at both ends, with a stop of 470 s, and at Kiryat Motzkin; the reviewers' rides; random rides against the slow model, near edges too, where the held
time of stand steps, H.2, S1 and J each refuse at least 2 percent alone; honest recordings with stands at edges and ticks from 200 ms.
**Mutants for the SQL**: 180 to 181; a stand step of 16 s; a second station; chain not left out; one sample of the two only; the zone not grown; the restart with the stop's own
samples; H.2 off; H.2 without the track stop; `e` back to 10 m; `stood` dropped in `finish_check`; S1 off; J for every source, with earlier and later exchanged, and off.

**Stopping points.** Z1 the model, Z2 the SQL with pgTAP, Z3 the comparison, the mutants and the records. Until Z2 the database does not match the model.

## 7. Measured with the model as built
Python model of Z1, geometry .3, on the phone bundle's track. "Refused" also counts a ride for which the server finds other stations than
the filter.

| Honest rides of the unchanged filter | rides | refused |
|---|---|---|
| stored expected rides (511 real, 179 synthetic; 108 with a run) | 690 | 0 |
| fresh random rides, seeds 970400040 to 970401039 (474 with a part over 100 s) | 1,000 | 0 |
| recordings with stands within 4.5 m of a zone's edge (235 rides still have a sample within 3 m of one in a part) | 691 | 0 |
| recordings with stands 4 to 45 m from a junction (260 with a part over 100 s, 46 of them with a place on two lines) | 348 | 0 |

Random short rides against the slow model, 3,000 for each rule; they agree on every one. Refused by one new part alone, at least 60 wanted:
D by a stand step 161, H by a stand 68, S1 382, J 599.

- **Fixtures.** `named-edge-way` is refused by D and `named-edge-end` by D and H, both as C3. The 188 files before them did not change with S1 and J.
- **J reaches D and H too.** A stand where one of the two kept lines lies in a zone and the other does not was too long a step to be slow. Now it is a
  stand step of that station, as D1 says.
- **A mutant that no test can catch.** In S1, skipping a step whose inner sample is slow in place of ending the chain there changes nothing: that
  sample is the outer one of the next step, which ends the chain by the old condition.
- **Where the model shows J.** Of the junctions outside tunnels and zones only `coast` with `east` keeps two lines on this track, at most 30 m apart by
  track. There J shows with a sample every 2 or 3 s. At 5 s it needs the server's track (pgTAP).
