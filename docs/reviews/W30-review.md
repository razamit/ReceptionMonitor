# W30 review: ingest reference model

Reviewer: Fable 5.2, full review, read only. Scope:
`git diff ac8819f^1 ac8819f -- tools/ingest_ref schema` against plan sections 4 and 5,
section 2 "Upload format", the W30 row, the plan check and re-check,
`docs/reports/W30.md` and `supabase/migrations`. Tests ran in a `/tmp` copy of ac8819f:
80 passed in 68 s. Fixtures were measured by script, not read whole. Paths are under
`tools/ingest_ref/`.

Verdict: 4 blockers, 7 should-fix, 7 notes. Each blocker names the package it blocks.
W06 S1 can start. Blockers 1 and 2 must be settled before W06 fixes its RPC signature.

Simple enough to be obviously right? `server.py`, `gate.py` and `checks.py`: yes. Each
call reads top to bottom and the order of decisions is written down. `publication.weekly`
and `client.py` are not: they hold policy choices, and blockers 3 and 4 sit there.

## Blocker

1. **Expiry times are not on the hour (blocks W06 S3).** `ingest_ref/server.py:98,157,248-250`;
   `supabase/migrations/20261222000300_ride_constraints_fix.sql:19-22`. The model sets
   `open_until` and the stub expiry to now plus 24 h. The W05 fix round requires both on
   the hour ("W06 rounds the expiry up", plan T10). Failure case: 6,479 of 10,311
   `open_until` values seen while replaying the sequence and limit fixtures are off the
   hour, 14 of 30 sequence fixtures end with one in `final`, and one housekeeping call
   removes a ride that a rounding server keeps. Fix: round both up in the model,
   regenerate, move the 24 h tests to the hour boundary.

2. **Admission sits between the hard checks and the insert, but the briefs put it in the
   function (blocks the W06 RPC signature, W07).** `ingest_ref/server.py:144-151`,
   `ingest_ref/gate.py:105`. Probed: an off-track ride from an address past its daily
   limit, or with the breaker closed, gets 422 and a stub; a repeated chunk 0 from that
   address gets 200 duplicate. A function that checks limits before calling
   `ingest_chunk` answers 429 or 503 in all three, and cannot tell a duplicate from a new
   ride without a race. Fix: decide now. Recommended: keep the order; `ingest_chunk`
   takes the address key hash, trust class and gzip size and does admission in its own
   transaction. Say so in INTERFACE.md and both briefs.

3. **A delete call is dropped on any 4xx (blocks W12 S2, W21 S2).**
   `ingest_ref/client.py:146`, `ingest_gen/scripts.py:14,30`. Probed: ride uploaded, rider
   deletes, the delete call gets 426 (also 404, 409, 413, 422). The phone shows `deleted`
   with nothing pending; the server keeps the ride and publishes it. The generator injects
   these codes: 1 of 400 scripts at seed 4242 breaks the plan property "the server holds
   no ride that the phone shows as deleted", so `tests/test_client.py:110` fails at CI
   scale. Fix: only 200 ends a delete, 426 waits for the update, anything else retries.
   Inject on delete only codes the server can send.

4. **The small pair rule is recounted every run (blocks W24 S2).**
   `ingest_ref/publication.py:108-118`. Plan: a ride on a pair with under 5 rides in its
   batch waits for the month end and carries the month. The model counts all rides due
   in the run, held ones included. Probed with the real config: 3 rides on one pair in
   week 1 are held, 2 more arrive in week 2, and all 5 go out with week labels
   (`2027-W01` three times, `2027-W02` twice). From the plan itself: 5 late uploads in
   one batch go out as (pair, week) cells of 1 or 2 rides. Fix: decide the count once
   per ride. Recommended plan change, for the owner: count per pair and public period
   among the rides released together.

## Should-fix

5. **The Thursday month rule is never exercised.** `ingest_gen/histories.py:17`,
   `ingest_ref/clock.py:49`. Histories cover January and February 2027, where 1 February
   and 1 March are Mondays, so no week spans two months. M28 survives. Fix: start where
   a month ends mid-week; unit test 29 March and 4 April 2027 (both `2027-M04`, first
   public 3 May).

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
   meets 429, 5xx or a lost answer, though the hourly limit makes 429 the likely real
   case. M38 and M39 survive. Fix: weight delete faults, add a tag.

9. **A given-up ride can be finished on the server.** `ingest_ref/client.py:86-93`.
   Probed: finish handled, answers lost until day 31. The phone shows `rejected`
   (expired); the server publishes the ride. Fix: giving up after any send owes a delete
   call.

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
16. "Clock jumps change nothing" needs a clock that survives a reboot. Scripts model
    kills only. INTERFACE.md should name the clock the ages use.
17. W05 `rides` has no `period` column; the public record has no route.
    `ingest_ref/config.py:14` reads SQL with a regex.
18. Core size is about 250 lines against the plan's 100. `ingest_ref/scripts.py` takes
    its snapshot through `Model.__new__`, and `field_stats` hides branches in
    `rows.__setitem__`.

## Decisions

The report does not mark which five need a call. All 12 are answered. The five that
change the plan, a table or the contract are starred.

| # | Decision | Recommendation |
|---|---|---|
| 1* | Finish can answer 422 | Accept. Whole-ride C2 and C3 can only be judged at finish. Add 422 to the finish row of plan section 2 |
| 2* | Replay is quarantined, copy keeps no hash | Accept. No contract change, no new oracle. W06 must turn the unique violation of two concurrent finishes into a quarantine |
| 3* | Stub keeps the failed check | Accept. W06 migration adds `check` to `app.ride_stubs` with the five allowed values. Delete on a stub stays a 200 that changes nothing |
| 4 | Expiry only in housekeeping | Accept, with blocker 1 |
| 5* | 426 at chunk 0 only | Accept. Narrow the plan sentence "every call can also answer 426". A delete is never version gated |
| 6 | Ticket 0001 hard checks | Accept. `sample_count` under 60: make it soft under C4. Loose pairs: leave in the ticket |
| 7 | C4 and C5 definitions | Accept, with finding 11 |
| 8 | Summary cap through a callable | Accept |
| 9 | One rides counter per address | Accept for v1. Behind a shared mobile address attested rides use up the unattested allowance; revisit at W28 |
| 10* | Month of the ISO week's Thursday | Accept. The re-check asked for it (item 5). Update the plan text; test it (finding 5) |
| 11 | Serial client queue | Accept the shape; fix findings 3, 7, 8, 9, 10 |
| 12 | Attestation verdict from `ctx` | Accept. W28 extends the model before it changes finish |

Geometry deviation: resolved by the merge. The migrations now accept 2026-12-20.1 and
.2; the fixtures assume .2 only.

## Mutation runs

42 one-line mutations, each in its own `/tmp` copy, full suite each. Caught 35 of 42
(83 percent): 30 by a unit test, 5 only by fixture replay. Replay pins behaviour the
model itself wrote, so those 5 lack an assertion.

| Area | Mutations | Caught | Missed |
|---|---|---|---|
| Ride states, idempotency | secret skipped on chunk; finish on tombstone answers 404; open ride kept at exactly 24 h; new seq stored after finish; finish ignores the header count (M06); late hard reject keeps the ride; release date a week early | 6 of 7 | M06 |
| Delete | no secret needed; tombstone never marked released; delete on a stub answers 410 | 3 of 3 | |
| Replay | not detected; copy keeps its hash | 2 of 2 | |
| Validation | future hour accepted; last offset below duration accepted; one station at both ends (M14); samples over the declared count stored; stop measured per step (M16) | 3 of 5 | M14, M16 |
| Limits, share | no reserved share; pressure at 60 percent of the whole; exact fill refused; 61 requests an hour; archive never charged (replay only); Retry-After to the next hour; IPv6 by full address | 7 of 7 | |
| Breaker | first step admits unattested; closed needs both sizes | 2 of 2 | |
| Publication | hold of one week; batch of exactly 20 waits; month of receipt (M28); small pair threshold 4, pair direction kept, month not ended, day part boundary (all four replay only); nightly keeps a deleted ride's file (M30); field value without pair spread | 7 of 9 | M28, M30 |
| Client queue | Retry-After ignored; 404 keeps acks; 503 counts as other 5xx; delete owed only after an ack (M38); 429 ends a delete (M39); keep 35 and 19 days; backoff starts at step two | 5 of 7 | M38, M39 |

## Not checked

The 500 and 10,000 case CI runs, the S3 interface doc, PostGIS agreement with the phone
bundle on C1, and any behaviour of the real RPCs, function or apps.
