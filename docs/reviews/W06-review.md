# W06 review: ingest RPCs, server re-check, snapping

Reviewer: Fable 5.2, high effort, full review, read only. Scope:
`git diff 3f065be^1 3f065be -- supabase tools/ingest_ref`, plan sections 4 and 5,
`docs/reports/W06.md`, INTERFACE.md, decision 22, tickets 0001, 0016, 0020. Local stack,
pgTAP 257 of 257 before and after; functions restored (md5 equals a fresh reset); stack
stopped. Scratch scripts: `/tmp/w06rev/`. Paths are the `supabase/migrations/`
`20261222100x00_w06_*` files by short name.

Verdict: one blocker. Locks and states held in every race. The privacy re-check is
looser than the filter at the station ends and for F7.

## Findings

1. **Blocker. `ingest_chunk` skips the envelope and the secret check when a key is
   missing.** `rpcs.sql:21-31, 132, 153`; `checks.sql:242-249`.
   `chunk_envelope_ok` and `secret_matches` return NULL for an absent key, and
   `if not NULL` does not fire. Failure (A1, also through PostgREST):
   `{"ride_id": "<open ride>", "seq": 1}` answers 422 `schema`, deletes the ride and
   its samples and leaves a stub for 24 h, which the phone takes as final. Threat T7
   fails for open rides. `{}` raises 23502 (HTTP 400). Fix: `coalesce(..., false)` in
   both functions; pgTAP for each missing key against an open ride.
2. **Should-fix. C3 accepts an end inside or before a station zone.**
   `filter_recheck_f7.sql:153-160`, `geometry_functions.sql:221-233`. F6 keeps no tick
   in the two end zones. Failure (F5): 8 minutes at 0.1 m/s on Binyamina's platform,
   then the train, is `processed`. A start 248 m before the zone passes too (F6). Fix:
   C3 when the first or last sample lies more than 10 m inside any zone. 0 of 163
   fixture rides do.
3. **Should-fix. F7 re-check against the current spec.**
   `filter_recheck_f7.sql:70-133`. Not checked, though the server can see them: the end
   station of a run is underground (a run to Hadera West is `processed`, F1, and test
   09 asserts it); F is within `f7_max_track_m` of that station; the run advances
   towards it. All 34 fixture rides with a run end at an underground station. Fix: add
   the three conditions, in `checks.py` too.
4. **Should-fix. Where the server must follow branch `fix2-w04-legs`** (SPEC second
   fix round, F5 step 3 and F7 steps 1 to 3):
   - F7 chain: F at most `f4_max_fix_gap_s` after the gps sample before it. Today a
     600 s gap passes on derived speed (F2, `:106-122`). Fixtures: 0 over 16 s.
   - Train steps: consecutive gps samples at 8 m/s or more, or in one station zone and
     at most 15 s apart. Today 10 minutes at 1 m/s between stations is `processed` (F4).
   - Station near the target: no gps sample of the whole ride in a zone of Paatei
     Modiin when the run ends at Modiin Center. `in_other_zone` (`:51-66`) reads only F
     and the run.
   - `filter_recheck` gains the gap value; `run_privacy_fixtures.py prefix` gains the
     filter before that round. "F6 touches" is invisible to the server.
5. **Should-fix. A missing config key fails open.** `checks.sql:19-34`,
   `admission.sql:50-62, 104-131`, `rpcs.sql:34-44`, `filter_recheck_f7.sql:75-78`.
   Comparisons with NULL pass (B3): without `c1_max_track_distance_m` a chunk 833 m off
   the track is stored; without `per_address`, `daily_budget`, `breaker`,
   `accepted_filter_versions` or `filter_recheck` the limit is off. Plan F11 says fail
   closed. Fix: one config reader that raises a fixed message; pgTAP per key.
6. **Should-fix, owner call. Four address keys close the unattested share.**
   `admission.sql:121-133`, `rpcs.sql:190`. Chunk 0 with one sample and
   `sample_count` 3600 charges 3,600 rows. 11 requests used 39,600 of 40,000 rows and
   stored 11; deleting them returned nothing (B1). Until W28 every ride is unattested.
   Fix: chunk 0 carries `min(500, sample_count)` samples, or unused rows
   return when an open ride is rejected, deleted or expires.
7. **Should-fix. Integers written with a fraction raise.** `checks.sql:90, 99,
   103-108`, `rpcs.sql:258, 265`. `"t_offset_s": 146.0` is valid JSON Schema;
   PostgREST answered 400 and Postgres logged `invalid input syntax for type integer:
   "146.0"`, a payload value (not a position), against section 4. Fix: cast through
   numeric or answer `schema`; add the case to `grep_logs.py`.
8. **Should-fix. Tests miss four mutants** (M14, M17, M18, M24). Add: a finish with
   fewer stored samples than the header's count; a stored `seq` equal to
   `chunk_count`; `p_attested` without a token; two new rides racing for the last
   budget place.
9. Note. The RPCs rely on READ COMMITTED. Above it a racing chunk 0 fails with 40001
   in `add_counter` (R1); state stays right. Through the Data API authenticator's 8 s
   `statement_timeout` and `lock_timeout` apply; a 3,600 sample finish took 1.9 s in
   three runs and 14.4 s in one. Measure on the hosted project.
10. Note. A hard rejected chunk 0 meets no limit in the RPC: 300 stubs in 3.8 s from
    one key (B2); only W07's hourly limit stands. An ID's state shows without the
    secret (B5): 410, 422 with its check, delete 200 against 403. Plan order.
11. Note. Replay (B4): a copy with one offset moved 1 s is accepted under another
    operator (T2), an exact copy after the original's delete too (ticket 0020 note 12).
12. Note. Chunks are stored after C1 and the start check; C3 and F7 run at finish, so
    an unfinished ride holds on-track samples for up to 24 h.
13. Note. `app.test_clock` is honoured wherever a row exists; add "empty" to the
    hosted checks (ticket 0017). For W07: after a finish and a delete at once the
    archive write and the removal can cross (R5); the removal must win.

## Fault injection

| ID | Attack or race | Result |
|---|---|---|
| A1 | chunk without `ride_secret` on an open ride | ride deleted, stub (finding 1) |
| A2 | `66.0`, `5.0`, `1.0` in integer fields | error raised (finding 7) |
| A3 | 31 byte address key | fixed message |
| B1 | declared 3600, one sample | 4 keys close the share (finding 6) |
| B2 | 300 bad chunk 0, one key | 300 stubs (note 10) |
| B3 | config keys removed, 6 cases | all fail open (finding 5) |
| B4 | replay: exact, near, after delete | quarantined, accepted, accepted |
| B5 | wrong secret, each state | 403; 410 and 422 come first |
| B6 | off-track chunk, wrong secret | 403, ride intact |
| F1 to F6 | re-check probes | accepted (findings 2 to 4) |
| R1 | two chunk 0, three isolation levels | duplicate; 40001 above RC |
| R2 | two chunk 0, different secrets | one stored, one 403 |
| R3 | chunk and finish at once | a serial order |
| R4 | three chunks at once | a serial order |
| R5 | finish and delete at once | tombstone, no rows left |
| R6 | delete and two chunks at once | no ride beside a tombstone |
| R7 | two finishes of one content | one accepted, one quarantined, one hash |
| R8 | housekeeping against finish | 404, no rows left |
| S1 | 12 threads, 30,000 mixed calls, housekeeping | no error, no deadlock |
| P1 | A1 and `{}` through PostgREST | as A1; 400 with 23502 |

## Mutations

Database only. Random runs: fixtures 129, validation 100, sequences 60, concurrency
40, limits 20. Killed 24 of 28.

| ID | Mutant | Killed by |
|---|---|---|
| M01 | chunk: tombstone check off | pgTAP |
| M02 | chunk: secret check off | pgTAP |
| M03 | delete: secret check off | pgTAP |
| M04 | C1 limit 100 m | pgTAP |
| M05 | C3 at finish off | pgTAP |
| M06 | F7 span plus 100 s | pgTAP |
| M07 | F7 other zone tolerance 100 m | pgTAP |
| M08 | F7 derived speed off | pgTAP |
| M09 | content hash never stored | pgTAP |
| M10 | rides per address off by one | pgTAP |
| M11 | unattested share off | limits |
| M12 | pressure off | limits |
| M13 | breaker lets unattested in | limits |
| M14 | admission lock removed | survived |
| M15 | archive bytes not charged | all random kinds |
| M16 | hard reject keeps the ride | pgTAP |
| M17 | stored count against header off | survived |
| M18 | chunk at `seq` = `chunk_count` allowed | survived |
| M19 | expiry `<=` to `<` | pgTAP |
| M20 | declared count off by one | validation, sequences |
| M21 | future `started_hour` accepted | pgTAP |
| M22 | max age doubled | pgTAP |
| M23 | ride lock removed | concurrency |
| M24 | attested without a token | survived |
| M25 | `geom_version` not checked | pgTAP |
| M26 | delete of open ride names files | pgTAP |
| M27 | quarantined ride keeps summaries | pgTAP |
| M28 | C4 stop not flagged | pgTAP |
