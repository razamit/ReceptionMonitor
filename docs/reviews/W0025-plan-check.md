# Plan check: the server re-check (W0025)

Plan: `docs/plans/2026-12-23-server-recheck.md` at 03c572f. Checked 2026-12-23 by a fresh reader (Opus 5.6, xhigh),
before any code. Read: the plan, tickets 0025 and 0032, SPEC.md, the W06 migrations, the F7 part of the model, the
prototype, and the upload code of both apps on main.

**Verdict: go after changes.** The rules are the right ones and the reasoning why honest rides pass holds for each.
Three gaps in the text let through rides the ticket is about (1 to 3), one limit is too tight for honest rides (4), and
the F7 fix changes the order and one rule (5). All five are small edits to the plan.

"Ran" means I ran the ride through the author's prototype (one process, geometry 2026-12-20.3). "Reasoned" means it
follows from the text and was not run. I stopped early (context limit); the last section lists what is unchecked.

## Must change

**1. Rule B is silent when F is the only gps sample. That is review finding F2 in its worst form.**
- Case (ran): leave Ben Gurion Airport, 1,000 s without a fix, one fix at 20 m/s just before Tunnel 3 (a1 km 36.48),
  then a run to Navon. 335 samples, one of them gps, the rest evenly interpolated at 25 m/s. Every rule passes, C7 is 0.
- Published: a taxi on the road beside the line, without a fix, as a train ride from the airport to Jerusalem.
- The filter never makes it: F has a chain or group neighbour at most 15 s away. When that neighbour is not in the
  ride, F6 cut it, so it lies at or before the last tick in the start station, and the first kept tick comes after it.
- Change: when F is the only gps sample, the time between F and the ride's sample at the other end is at most 15 s.
  (Reasoned. No stored ride has a run with only one gps sample, so it needs a test of its own.)

**2. Rule D covers only the time between two visible moving groups. A client that leaves out the speeds has none.**
- Case (ran): Binyamina to Hadera West, no `speed_mps` on any sample, 2,400 s inside the zone of Caesarea with 20 m of
  position noise. By the plan's text no rule refuses it: rule C allows steps of at most 15 s inside one station, D has
  no pair of groups, C7 does not count zones, and noise above 0.5 m/s restarts C4's stop.
- The prototype refuses it, because its code also looks at the parts before the first and after the last group. The
  text does not say so, and S1 and S3 are written from the text.
- Published: hours at a home or workplace inside a station zone. This is the stay the goal names, and it needs no
  forged value, only a missing one.
- Change: rule D applies to the same parts as rule C, which is also the part before the first group, the part after the
  last one, and the whole ride when there is no group. Honest rides pass: each such part lies inside one of the
  filter's own pairs, or is F7 chain, which D already leaves out.

**3. The plan does not say that extrapolated samples may lie only at the two ends.**
- Today `filter_recheck_ends` refuses an extrapolated sample in the middle, and `filter_recheck_f7` refuses a run whose
  inner neighbour is not a gps sample. Both functions are replaced, and neither condition is in rules A to H.
- Case (ran): a 300 s stand in the middle marked `extrapolated`, then fast samples, mean over 8 m/s. No rule fires:
  C reads gps samples only and F reads interpolated ones only. With rule G's exception C7 would not see it either.
- Change: add both conditions as rule A0, with one tampered ride for each in section 5.

**4. A sample can lie on a line that the 1.5 m limit drops, and the text does not say which line a rule uses.**
- The author's own run shows it: `/tmp/rm-recheck-plan/tol.out`, seeds 91000000, `line_missing: 1`. The plan does not
  mention it. The reason is that the bundle is simplified at 3 m, so the phone's own line can be 3 m away plus 0.7 m of
  rounding, while another line lies right under the point.
- What goes wrong (reasoned; no refused ride was seen): near a junction a sample 20 m before it on line K reads as 20 m
  past it on line L. Rule F then sees an error of up to 40 m against a slack of about 14 to 36 m, and "one line holds
  all samples" (track stop) fails. The refusal is final.
- Change: keep every line within 4 m of the nearest distance, and say once, for all rules, that a rule refuses only
  when it fails for every kept line. S2 checks the 4 m by placing each bundle line on the full track every 5 m, for all
  three geometry versions.

**5. The F7 fix is under way, so the order, rule A5 and rule G change.**
- *S5 belongs in S2.* A5 is one more condition in the same loop over candidate stations as A1 to A4, with the same
  fixtures and the same pgTAP file. S3 is already the largest stage and touches none of that code.
- *S1 starts after `fix4-w04-f7-profile` is merged into this branch.* That fix writes the privacy fixtures again, so
  the numbers of section 2 and "refuses no stored ride" must be measured again on them.
- *A5 is not complete in the text.* It says `hold` is 0 from 3.6 km up and gives no value below that. The prototype
  uses `(sqrt(dist / 60) - sqrt(60))^2`. Put the formula in, and check it against the profile text as merged.
- *Drop rule G's exception* (a step with an extrapolated end ends the stretch), with its SPEC.md sentence and the
  change to `slow_stretch_s`. It was there for the profile fault. After the fix a run outside the zones moves at about
  8 m/s or more, but for a hold of under a minute close to the station. Both ports then keep invariant 7 as it is, and
  C7 also bounds a run that jumps ahead and then stands.

## Should change

**6. Rule C gives a run of steps 2e of slack for each step. That lets a slow vehicle through.**
- Case (ran): 6.9 m/s (25 km/h, an e-bike) on open track without speeds, one fix every 5 s. Each step passes alone, and
  575 s of them pass together, because 6 m per 5 s adds 1.2 m/s. Only C7 ends it, at 600 s: about 4 km published.
- Position errors do not add up along one line in one direction, they cancel between neighbours. Change: 2e for each
  stretch on one line in one direction, not for each step. The same ride then fails.
- The same slack empties the 60 m test of a visible group: from 10 steps on, `60 - 2e * k` is 0 or less.

**7. Say what the rules do with a ride that has no gps sample.** SPEC.md F9 allows one (last fix in the start zone, next
one in the end zone). No stored ride is like that, and "NULL refuses" could refuse it. Rule C then has no steps and
passes; rule F takes the ride's first and last sample as x and y. Add one honest test case.

**8. Some rules have no case that fails without them.** In the prototype the table's ride for F, "a walk marked
`interpolated`", also fails the step rule and the gap rule, so it proves nothing about F. Add or replace:

| Rule | Ride that only this rule refuses |
|---|---|
| A0 | finding 3; a run next to an interpolated sample |
| B | the 600 s before F at a mean over 8 m/s (below that the gap rule fires); finding 1 |
| C, steps together | finding 6 |
| C, gap at the edge | a slow interpolated stretch of over 15 s before the first gps sample |
| D | finding 2 |
| F | 300 s standing marked `interpolated`, then fast, mean over 8 m/s (ran: only F refuses it) |

**9. The random comparison cannot catch a gap in the plan.** The model and the SQL are both written from this text, and
the tampers come from its own table. Findings 1 to 3 would have passed on both sides. Add one source of tampered rides
that does not come from the plan: run the privacy model with one rule switched off (F5 rule 2, F5 step 3, F7 step 1,
missing speed counted as moving), and let the generator's own labels (walk, home, vehicle) say which rides must be
refused. The `prefix` mode does a part of this, but only for faults that older filters had.

**10. Cost.** The W06 review measured the finish of 3,600 samples at 1.9 s in three runs **and 14.4 s in a fourth**
(finding 9). The plan quotes only the 1.9 s. The limit is 8 s, and a ride that always times out is retried and then
lost.
- Report the slowest run of the whole `rpc.finish_ride`, not of the checks alone, and find out what made the 14.4 s.
- "One `track_nearest` per sample" cannot work: it returns one line, and the rules need every line within the limit.
  Name the new function and include it in the measurement.
- `track_node_dist` holds lengths only. Say how `app.track_path` finds the stretches (a stored previous node, or the
  nodes that lie on a shortest path).

**11. `C7`: the list of places is not complete, and Android does not block a deploy.**
- Android on main catches an unreadable body and acts on the HTTP code, so a 422 with an unknown `check` still ends as
  rejected (`HttpTransport.answer`, `UploadQueue.handle`). iOS never reads `check` (`ParsedAnswer`). What breaks without
  the enum value is Android's test over the response fixtures, so the two go in one commit.
- Missing from the plan: a C7 answer in `schema/scripts/make-fixtures.mjs` with its fixture; `INTERFACE.md`; the check
  table in section 4 of the v1 plan; and the public method page, English and Hebrew, whose list of reasons for a
  rejection has neither the slow stretch nor the stay.
- Order: response schema, fixture and Android enum together; then the `ride_stubs` constraint (300100); then the
  function that answers C7 (300200). The plan's migration order is right. The other way round, the stub insert fails.

**12. Sections 6 and 7 disagree about main.** Section 6 sends S1 to main with the leg rule. Section 7 has the full
review before any merge. S1 also writes ingest fixtures whose answers the SQL cannot give until S3. That red state is
fine on the branch and not on main (CI does not run `run_model_cases.py`, so nothing would show it). Change: only
`params.json` and `config_v1` go to main with the leg rule; the rest stays on the branch until after S4 and the review.
Also, w0027 is on main already (c9071c2), so step 1 of section 6 is done.

**13. S1 is too much for one run**: eight rules with unit tests, a generator kind, config, contract, a Gradle module and
new fixtures. Split it: S1a config, contract and enum; S1b the model and the `recheck` kind.

## Notes

- **14.** Question 2 says a forged stay in a zone lasts "up to C4's 1,200 s". With a little position noise there is no
  such limit, only the 3,600 samples. The decision to leave it stands, but the record should give the right number.
- **15.** Rule C's F7 chain also applies when the ride has no run. That looks like a slip and is right: F7 can apply and
  F6 can still end the ride at an earlier station, with chain fixes left in it. Say so, or someone will tighten it.
- **16.** "The direction of the groups is not visible" is not quite true on a single line. A check would gain little,
  since the filter publishes both halves of such a trip as rides of their own. Leave it out.
- **17.** Rule E looks at samples only, so it misses a ride that starts at the near station itself (Paatei Modiin to
  Modiin Center). Today such a ride is under 5 km and C4 holds it back.

## The four rules that go beyond the ticket (question 3)

| Rule | In SPEC.md | Slack | Worth it |
|---|---|---|---|
| 180 s in a station zone | yes, F5 rule 2 | right: `D > 180` proves more than 180 s | yes, the main gain; needs finding 2 |
| Evenly spaced interpolated samples | yes, F8 | right: the floors move the share by under `1 / (D - 1)` | yes; needs finding 4 |
| 3 km of open track | yes, F7 step 2 | right, if the server's tunnel ranges equal the bundle's (`near` must compare them) | yes, low risk |
| Merged HaMifratz ids | yes, F6 same place | none needed | yes; also needed so the zones agree with the phone |

## Checked and found right

- **Time slack.** `D <= 15`, `D <= 180` and "480 plus 1 s for each earlier stop" are exact for floored offsets.
- **Rules A1 to A4, C, E and G against SPEC.md**, for a standing train, a stop at a signal, a tunnel, a cut first or last
  leg, a fix without a speed, an off fix between two fixes, and an F7 that F6 then does not use. No honest ride found
  that they refuse, other than through finding 4 and ticket 0032.
- **Every moving fix of the filter is in a visible group**, also when F6 cut the group. Both apps send the speed the
  filter used, not a rounded one, as far as a search of the code shows.
- **Rule C.1 needs its order**: a step inside one station must not count towards the "together" sum. The prototype does
  this; one sentence in the plan would help.
- **Tick rate.** Both phones tick every 5 s; a late tick only makes a longer gap, which the rules handle.
- **Older geometry.** The zone and station data of `.1` and `.2` cause no refusal that I can see. The zones that end up
  to 0.5 m short of a line end are inside the slack.
- **SQL.** The new tables can cascade from `app.lines` as the others do; no function is replaced by two branches;
  writing `config_v1` again in place is safe while nothing is deployed, and local databases need a reset.
- **`position_tol_m` in `params.json`** breaks neither app: neither reads `server_checks`.

## Not checked

- The stored and fresh rides were not run again with the changes proposed here. Findings 1, 2, 4 and 6 loosen or
  tighten rules, so S1b must repeat both runs.
- My own scan of the lines behind finding 4, over all three geometry versions, never got the machine lock.
- `app.ride_route` with the merged station id, the ingest function's code beyond a search for check names, the hosted
  project, and any database run.

The tampered rides are in `/tmp/planchk_tamper.py` and `/tmp/planchk_t2.py`, the scan in `/tmp/planchk_scan.py`.
