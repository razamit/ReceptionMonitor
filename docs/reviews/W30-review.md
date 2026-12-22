# W30 review: ingest reference model

Reviewer: Fable 5.2, full review, read only. Scope:
`git diff ac8819f^1 ac8819f -- tools/ingest_ref schema` against plan sections 4 and 5,
section 2 "Upload format", the W30 row, the plan check and re-check,
`docs/reports/W30.md` and `supabase/migrations`. Tests ran in a `/tmp` copy of ac8819f:
80 passed in 68 s. Fixtures were measured by script. Paths are under
`tools/ingest_ref/`. "Probed" means I ran the case against the model.

Verdict: 4 blockers, 7 should-fix, 6 notes. Each blocker names the package it blocks.
W06 S1 can start; blockers 1 and 2 come before W06 fixes its RPC signature.

Obviously right? `server.py`, `gate.py` and `checks.py`: yes, each call reads top to
bottom in a documented order. `publication.weekly` and `client.py`: no, they hold policy
choices, and blockers 3 and 4 sit there.

## Blocker

1. **Expiry times are not on the hour (blocks W06 S3).** `ingest_ref/server.py:98,157,248-250`;
   `supabase/migrations/20261222000300_ride_constraints_fix.sql:19-22`. The model sets
   `open_until` and the stub expiry to now plus 24 h. The W05 fix round requires both on
   the hour ("W06 rounds the expiry up", plan T10). Failure case: 14 of 30 sequence
   fixtures end with an off-hour `open_until` in `final`, and one housekeeping call
   removes a ride that a rounding server keeps. Fix: round both up and regenerate.

2. **Admission sits between the hard checks and the insert, but the briefs put it in the
   function (blocks the W06 RPC signature, W07).** `ingest_ref/server.py:144-151`,
   `ingest_ref/gate.py:105`. Probed: an off-track ride from an address past its daily
   limit, or with the breaker closed, gets 422 and a stub; a repeated chunk 0 from that
   address gets 200 duplicate. A function that checks limits before calling
   `ingest_chunk` answers 429 or 503 in all three. Recommended: keep the order; `ingest_chunk` takes the address
   key hash, trust class and gzip size and does admission in its own transaction. Say so
   in INTERFACE.md and both briefs.

3. **A delete call is dropped on any 4xx (blocks W12 S2, W21 S2).**
   `ingest_ref/client.py:146`, `ingest_gen/scripts.py:14,30`. Probed: ride uploaded, rider
   deletes, the delete call gets 426 (also 404, 409, 413, 422). The phone shows `deleted`
   with nothing pending; the server keeps the processed ride, due for release. The
   generator injects these codes: 1 of 400 scripts at seed 4242 breaks the plan property
   "the server holds no ride that the phone shows as deleted"
   (`tests/test_client.py:110`). Fix: only 200 ends a delete, 426 waits for the update,
   anything else retries. Inject on delete only codes the server can send.

4. **The small pair rule is recounted every run (blocks W24 S2).**
   `ingest_ref/publication.py:108-118`. Plan: a ride on a pair with under 5 rides in its
   batch waits for the month end and carries the month. The model counts all rides due
   in the run, held ones included. Probed with the real config: 3 rides on one pair in
   week 1 are held, 2 more arrive in week 2, and all 5 go out with week labels
   (`2027-W01` three times, `2027-W02` twice). From the plan itself: 5 late uploads in
   one batch go out as (pair, week) cells of 1 or 2 rides. Fix: decide once per ride.
   Recommended plan change, for the owner: count per pair and public period.

## Should-fix

5. **The Thursday month rule is never exercised.** `ingest_gen/histories.py:17`,
   `ingest_ref/clock.py:49`. Histories cover January and February 2027, where 1 February
   and 1 March are Mondays, so no week spans two months. M28 survives. Fix: start where
   a month ends mid-week; unit test 29 March and 4 April 2027 (both give `2027-M04`).

6. **The nightly removal of a deleted ride's public file cannot be observed.**
   `ingest_ref/publication.py:94-96`, `tests/test_fixtures.py:44`,
   `tests/test_publication.py:41`. Only the final public state is compared, after a weekly
   run rebuilt it. M30 survives, so W24 could skip the removal and pass. Fix: record the
   public state after every nightly and weekly event.

7. **No generated script reaches a give-up age.** `ingest_gen/scripts.py:71`. Outage
   steps of 86,437 s land 37 s after the daily retry, inside the 60 s margin, so the
   script is redrawn: 16 of 16 expiring scripts in a sample of 300. No fixture holds an
   expired ride. Fix: step clear of the margin; add an `expired` tag with a minimum.

8. **Delete retries are not covered.** The 40 client fixtures hold 11 delete calls; none
   meets 429, 5xx or a lost answer. M38 and M39 survive. Fix: weight delete faults, add
   a tag.

9. **A given-up ride can be finished on the server.** `ingest_ref/client.py:86-93`.
   Probed: finish handled, answers lost until day 31. The phone shows `rejected`; the
   server holds the ride as processed. Fix: giving up after any send owes a delete call.

10. **A lasting 404 loops without backoff.** `ingest_ref/client.py:104,127-130`. A 404 on
    chunk 0 gives 40 requests per run, and the bound 40 becomes part of the expected
    exchanges. Fix: a 404 on `seq` 0 backs off like a 5xx.

11. **Three validation rules have no case.** M06 (`ingest_ref/server.py:191`), M14
    (`ingest_ref/checks.py:126`) and M16 (`ingest_ref/checks.py:159-163`, decision 7)
    survive. Fix: one exact case each.

## Notes

12. The replay hash is freed when the original is deleted (`tests/test_states.py`
    asserts it), so an exact copy of a deleted released ride is accepted.
13. `ingest_ref/gate.py:93-103`: unattested pressure ignores total use. With 65 attested
    and 5 unattested rides, an attested phone gets 2 a day and an unattested one 6.
14. Archive bytes are checked with chunk 0's size only, so admitted rides can overshoot
    the share (re-check item 8).
15. The purge RPC of section 5 is not modelled; what a purged phone sees is undefined.
16. "Clock jumps change nothing" needs a clock that survives a reboot; scripts model
    kills only. INTERFACE.md should name the clock.
17. W05 `rides` has no `period` column; the public record has no route.

## Decisions

The report does not mark which five need a call, so all 12 are answered. Starred: the
five that change the plan, a table or the contract.

| # | Decision | Recommendation |
|---|---|---|
| 1* | Finish can answer 422 | Accept. Whole-ride C2 and C3 exist only at finish. Add 422 to the finish row of plan section 2 |
| 2* | Replay is quarantined, copy keeps no hash | Accept. W06 turns the unique violation of two concurrent finishes into a quarantine |
| 3* | Stub keeps the failed check | Accept. A W06 migration adds `check` to `app.ride_stubs` |
| 4 | Expiry only in housekeeping | Accept, with blocker 1 |
| 5* | 426 at chunk 0 only | Accept. Narrow the plan's "every call can also answer 426"; a delete is never version gated |
| 6 | Ticket 0001 hard checks | Accept. `sample_count` under 60: soft, under C4 |
| 7 | C4 and C5 definitions | Accept, with finding 11 |
| 8 | Summary cap through a callable | Accept |
| 9 | One rides counter per address | Accept for v1; revisit at W28 |
| 10* | Month of the ISO week's Thursday | Accept; re-check item 5 asked for it. Update the plan text, test it (finding 5) |
| 11 | Serial client queue | Accept; fix findings 3 and 7 to 10 |
| 12 | Attestation verdict from `ctx` | Accept. W28 extends the model first |

Geometry deviation: resolved by the merge; the migrations now accept both versions.

## Mutation runs

42 one-line mutations, each in its own `/tmp` copy, full suite each. Caught 35 of 42
(83 percent): 30 by a unit test, 5 only by fixture replay, which pins what the model
itself wrote.

| Area | Mutated | Caught | Missed |
|---|---|---|---|
| Ride states | secret on chunk, 410 on finish, 24 h boundary, seq after finish, late reject, release date | 6 of 7 | M06 finish ignores the header count |
| Delete | secret, released flag, delete on a stub | 3 of 3 | |
| Replay | detection, copy's hash | 2 of 2 | |
| Validation | future hour, last offset, declared count | 3 of 5 | M14 one station at both ends; M16 stop measured per step |
| Limits, share | reserved share, pressure base, exact fill, 61 requests, Retry-After, IPv6 /64, archive charge (replay only) | 7 of 7 | |
| Breaker | first step, closed step | 2 of 2 | |
| Publication | hold, minimum batch, field pair spread; replay only: small pair threshold, pair direction, month end, day part | 7 of 9 | M28 month of receipt; M30 nightly keeps a deleted ride's file |
| Client queue | Retry-After, 404 restart, 503 class, give-up ages, backoff step | 5 of 7 | M38 delete owed only after an ack; M39 429 ends a delete |

## Not checked

The S3 interface doc, merged after ac8819f (searched only for blockers 1 and 2, which
it does not answer), PostGIS agreement with the phone bundle on C1, and the real RPCs,
function and apps.

## Re-check

Fix diff only: `git diff 651941c^1 651941c -- tools/ingest_ref schema/fixtures/ingest
docs/tickets`, fixture bodies skipped. In a `/tmp` copy of 651941c: 119 passed in 72 s.
The 7 mutations missed before are now each caught by a unit test (M38 and M39 adapted
to the new code), and 6 new mutations that undo one fix each are all caught.

| Finding | State |
|---|---|
| 1 expiry on the hour | Fixed. `clock.ceil_hour`, fixtures regenerated, a test reads every fixture |
| 2 admission | Fixed. `admission.py` runs inside the chunk call after the hard checks, with or without the gate |
| 3 delete on 4xx | Fixed. 200, 404, 410 end it; 426 waits; 429, 5xx and no answer retry; other codes give `delete_failed` |
| 4 small pair recount | Fixed as the plan words it: decided once per ride, per pair and received week. The per period question is the owner call in ticket 0020 |
| 5 Thursday month | Fixed. Histories start 22 March 2027; unit test added |
| 6 nightly removal | Fixed. All 6 publication fixtures record a removal; replay compares it |
| 7 give-up ages | Fixed. Fixture coverage is thin: 2 expired scripts of 40 |
| 8 delete retries | Fixed. 2 retry scripts and 1 `delete_failed` of 40 |
| 9 given-up ride | Fixed. Giving up after a send owes a delete |
| 10 lasting 404 | Fixed. A 404 on chunk 0 backs off |
| 11 three rules | Fixed. One exact case each |

New blocker: none.

New should-fix, for W24 and ticket 0020: the small pair decision is frozen at the first
run where the batch is due, even when that run releases nothing. Probed: 5 rides on one
pair are decided `week` in a run under the 20 ride minimum, 3 are deleted, and the later
run publishes a (pair, week) cell of 2. Fix: decide in the run that releases the ride.

What W06 must know:

1. Admission now runs in every case, also without the function. Budgets apply, and the
   `rpc` view holds the `rides`, `sample_rows` and `archive_bytes` counters and the
   `rides_day` rows. A refusal answers 429 or 503 and still commits its counter, so the
   RPC returns a status and does not raise.
2. `p_addr_key` is "HMAC" in INTERFACE.md line 76 and "text" in line 178, while
   `app.rate_limits.key_hash` is 32 bytes. Take 32 bytes; the harness hashes the address
   key or `ride:<ride_id>`.
3. No table holds the nightly size measurement that `measure` writes. W06 adds one.
   INTERFACE.md line 46 still says "gate only".
4. Expiry is stored rounded up to the hour and housekeeping removes at
   `now >= open_until`. Housekeeping also drops `rides_day` rows from before today
   (Israel date).
5. `app.ride_stubs` needs the `check` column (decision 3).
