# W24 re-check of the fix round: statistics, staging, weekly release

Reviewer: Fable 5.2, high effort, 2026-12-23. Code: branch `fix2-w24-release` at bebd9b4.
Looked at: commit 873a3e2 (S1) and `git diff 820d4ee..bebd9b4` (S2a, S2b, S3), not the
whole unit. The reviewer wrote none of it. Experiments ran in this worktree against the
local Supabase stack only. Scripts: `docs/reviews/W24-recheck-tests/` (table at the end).

## Verdict

Merge. No blocker. Findings 1 to 7 and 19 of the first review are closed, and the fixes
opened nothing new that I could find. Two should-fix items need a decision before
`EXPORT_ENABLED`, not before the merge: the upload week of a held ride can still be worked
out for some station pairs (finding 1 below), and an empty filter allowlist stops the
release and leaves every file public (finding 2, already ticket 0030 item 1).

## Suites (run once)

```
supabase db reset && supabase test db                                   # Files=13, Tests=428, PASS
cd tools/ingest_ref && .venv/bin/python -m pytest -q tests              # 123 passed
cd tools/export && ../ingest_ref/.venv/bin/python -m pytest -q tests    # 52 passed in 360 s
```

## Findings

### 1. Should-fix (owner decision, before EXPORT_ENABLED): the upload week of a held ride by elimination (ran)

- Where: the small pair rule itself, `20261223000300_w24_release.sql:69-72` (one cell per
  received ISO week and station pair). Not caused by the fix round. Ticket 0029 closed the
  other way to read the week (the run a held ride leaves in) and that part holds, see
  "Ticket 0029" below.
- Scenario: a pair has 5 or more rides in most weeks of a month and fewer in one week. The
  full weeks go out as week rides, and the first copy that lists a week ride gives its
  upload week (release date minus 14 days, accepted by the plan). The rides of the thin
  week are held and carry the month. A reader who keeps the copies sees in which weeks of
  that month the pair had week rides. A held ride of that pair and month can only come
  from a week without them. With one such week it is pinned.
- Confirmed: `held_week_by_elimination.py`, production thresholds, real jobs. A pair with
  5 rides in ISO weeks 13, 14, 16, 17 of April 2027 and 3 rides in week 15: all 3 held
  rides are narrowed to `2027-W15`, which is true. A ride alone on its pair for the whole
  month stays open over all five weeks.
- Weight: it hits exactly the cells the rule is for (under 5 rides, with pair and part of
  the day public), but only on pairs that are busy in the other weeks. A pair that is
  rare all month is protected. A late staging or a returning filter version would give a
  second explanation, both rare.
- Options: (a) accept it and say so on the privacy page; (b) publish a held ride of a
  pair that has week rides in the same month without its part of the day; (c) keep such
  rides out of the ride files and count them in the statistics only. Each changes plan
  section 4, so it is the owner's call. Reopen ticket 0029 or file a new one.

### 2. Should-fix (before EXPORT_ENABLED; ticket 0030 item 1): an empty filter allowlist stops the release and takes nothing down (ran)

- Where: `20261223000300_w24_release.sql:51` (`allowed is null` is also true for `[]`).
  The line is older than the fix round, and the first review missed it.
- Confirmed: `config_fail_closed.py`, part B. After a release of 8 rides,
  `publish_filter_versions = []`: `weekly: failed (RaiseException)`, 8 ride files and
  the index stay public, every week, until someone reads the log.
- Weight: v1 has one filter version. If its filter turns out to leak, the natural act is
  to empty the list, and that is the one value that does nothing. A list that names a
  version no ride has works today (`[0]`: 8 files withheld, index empty; same script), but
  nobody will know that in the moment. `refresh_public_stats` already tells a missing key
  from an empty array; `weekly_release` should do the same.
- Not a blocker for the merge: nothing is deployed and the workflows stop at the `--r2`
  stub. It should be the first item done from ticket 0030.

### 3. Note: late rides and the public run history

A held ride that is staged late leaves alone in a later run (ticket 0029, "What stays";
`held_rides_runs.py` scenario G). The run date alone does not tell its week. The Actions
history of the public repository does show which nightly runs failed, so a reader can
place such a ride in the weeks around the failures. Same for a filter version that
returns (scenario H), where the reader already knows the version. For the privacy page;
no code change proposed.

### 4. Note: the nightly job cannot remove public files when the exporter login fails

`remove_deleted_public_files` reads `api.deletions_public` through the exporter
connection (`nightly.py:124-125`), and `Db()` opens both connections before anything
else (`db.py:39-41`). With a wrong or rotated exporter password the job stops before its
first step, every night, and deleted rides stay public. The log says `failed` each time.
This is the pattern of finding 4 with a different cause. The privileged connection could
read `app.deletions` for this one step. Read, not run.

### 5. Note: what the pytest flags of the new CI job still print

`-v --tb=no -rN` hides assertion values, exception messages, captured output, fixture
and teardown errors, and collection errors (ran: `log_rule_probe/`, 4 failures and 2
errors, none of them prints the marker). Still printed: the warnings summary with the full
warning text, the reason of a skip or an expected failure, and the ID of a parametrized
case. No test of the two suites does any of this today (0 warnings in both runs, no ride
ID in any test name). `--disable-warnings` closes the first one. The job holds no secret
and the rides are generated.

### 6. Note: an unknown geometry version releases rides without statistics

`current_geom_version` set to a version that is not loaded: `weekly_release` releases (8
rides in `config_fail_closed.py`), every `route_id` is null, and `refresh_public_stats`
writes no row without an error. A missing key or a null value stops the run, because both
calls share one transaction. No private value is exposed; the release is just wrong.
A check that the version exists would fail closed here too.

### 7. Note: nothing in the repository can check the Environment

`secrets.RM_DB_URL` reads a repository secret as readily as an Environment secret, and
GitHub creates a missing Environment without protection. The five owner steps in
`docs/reports/W24.md` are right and complete; they are the control. Put them in the
checklist for `EXPORT_ENABLED` together with ticket 0030 items 1 to 4.

## The first review, finding by finding

| Finding | Closed | How checked |
|---|---|---|
| 1, 2 `field_stats` pins values | yes | The table, view, computation, schema file, index entry, config keys and model part are gone (grep: only older migrations and docs name it; `..100` drops the table). `attack_field_stats_diff.py`: 0 values pinned. `attack_other_files_diff.py`: every number of `segment_stats` and `route_stats` follows from the public ride files over 11 weekly copies. `test_twins.py` passes |
| 3 fails open on a missing threshold | yes | `02_config_fail_open.sql`: stops with "publication config missing". `config_fail_closed.py`: 30 broken variants of the three config values, none releases a ride with a threshold that is not a whole number of at least 1. A string `"6"` is read as 6, which is fine |
| 4 nightly honours deletions last | yes | `attack_deletion_faults.py` F1: three nights with a failing private store, the file and the private objects of deleted rides are gone on the first night. `crash_sweep.py nightly`: see below |
| 5 weekly publishes a ride deleted during the run | yes | F2: ok. `crash_sweep.py`: see below. The lock is the one `delete_ride` takes (`rid::text` on both sides, lowercase) |
| 6 workflows | yes | See "Workflows" |
| 7 CI does not run the export tests | yes | Job "Export jobs and reference model" runs both suites. The venv that passed both suites here holds exactly what `requirements-test.txt` installs. Not run on GitHub |
| 19 six mutants | yes | Read: test 13 (R06), test 12 (R19), `test_the_export_reads_with_the_exporter_role_only` (P06), `test_private_names_do_not_come_from_the_clock` (P09, also fails for a name from `datetime` or a counter, since every position must take all 16 values). T04 and T05 went with `field_stats`. The mutation run was not repeated |

F3 of `attack_deletion_faults.py` (review note 8) still prints a finding: a tombstone for a
ride that never had a file. Harmless, ticket 0030 item 6.

## Deletion order and crashes

`crash_sweep.py`, a world of eight due rides, one victim. Rule: from the answer of the
delete on, the ride file is never written; the next nightly run leaves no file and no
private object; after the next weekly run the ride is in `tombstones.json` only; a week
later still.

| Mode | Points | Result |
|---|---|---|
| `delete`: the delete is answered at store call k of the weekly run, the run goes on | 32 | ok |
| `crash-nw`: delete at call k and the run is killed there; nightly, weekly rerun, next week | 32 | ok |
| `crash-w`: the same, the weekly rerun comes before the nightly run | 32 | ok |
| `withhold`: the run that moves a withdrawn ride's file to the private store is killed at call k, the ride is deleted, the version returns | 26 | ok, 7 rides return, never the deleted one |
| `nightly`: a nightly run with deleted rides waiting is killed at call k, then rerun | 11 | ok, nothing left, no orphan, all staged |

133 points, 0 broken rules (`crash_sweep.out.txt`). In 3 runs the delete arrived while the
ride's own file was being written: it waited for the ride lock and the file was gone at
the end of the same run. In 8 runs of `delete` the answer came while the aggregates were
being written and `rides/index.json` was written once more with the ride, then corrected
by the next pass of the same run. That is the window the report names, and it lasts
seconds.

The sweep bites: with the look at the ride taken out of the weekly job
(`RM_SWEEP_FAULT=1`, the state before the fix) it reports 4 broken rules, the ride file
written after the answer at calls 0 to 3 (`crash_sweep_fault.out.txt`).

By reading, for the cases the sweep does not reach:

- A ride that is withheld in the same run and deleted between the read of the published
  rides and its turn gets a private staged object and a `ride_objects` row after its
  deletion (`weekly.py:153-158`). Nothing public. The next nightly run removes both.
- A deletion after the last look of a weekly run: the ride file goes the same night, the
  index and the statistics carry the ride until the next weekly run. Plan section 4
  allows that.
- If the weekly job dies between two passes, the same holds for a ride deleted during
  the run.

## Fail closed

`config_fail_closed.py`, part A, one line per variant in
`config_fail_closed.out.txt`. Missing row, JSON null, `{}`, an array, a missing, misspelt,
null, zero, negative, fractional, empty or boolean threshold: the release stops with an
error. Filter list missing, null, an object or a number: error. `[null]` and `[0]`:
nothing is due and nothing is visible. `[]`: finding 2. Geometry version: finding 6.

## Archive allow list

- The header list equals the upload header of `schema/v1` (24 fields), with
  `attestation_kind` for the attestation and without its token. Against the catalog: no
  column of `app.rides` lies outside both the old deny list and the new allow list, so
  the archive holds what it held before, and a new column now stays out.
- Samples: every uploaded sample field, with `lat`, `lon` and `cell_id`, which the plan
  wants for snapping again ("as uploaded", and "a new geometry version means rides are
  snapped again from the archive"). Still a deny list of the
  seven server columns, pinned by test 12 through the catalog, so a new column fails the
  test until someone decides.
- Nothing that names the ride: no ride ID, secret hash, content hash, receive date or
  attestation token. The object key is random. `started_hour`, phone and operator are in
  it, as the plan says for a private archive.

## Ticket 0029

`held_rides_runs.py`.

- Calendar, with the database's own `app.batch_month`, every run date of 2026 to 2056 and
  every receive date of the 100 days before it: the test of the release is true exactly
  when every ISO week of the ride's month is due. 0 months let go early, 0 kept longer.
  It does not depend on the weekday of the run.
- Scenarios on `app.weekly_release()` with 20 and 5, January 2027, one rare ride in each
  of its four weeks: a run every Monday (all four leave on 8 February), every Thursday
  (11 February), extra hand runs on Wednesday and Saturday (8 February), no run from
  26 January to 21 February (22 February), under 20 rides a week from week 03 on, so the
  batch waits over the month end (15 February), 3 rides a week (8 March), a filter
  version withdrawn and back before the month leaves (8 February). Always one run.
- Staged late, and a filter version that returns after the month left: that ride leaves
  alone, as the ticket says. See finding 3.
- A held ride's upload week from the weekly copies: not from the run it left in
  (`attack_other_files_diff.py` H: 0 of 6). By elimination: finding 1.

## Workflows

- Pins: `git ls-remote` on both action repositories. `11d5960a...` is `refs/tags/v4.4.0`
  (and `v4`) of `actions/checkout`; `a26af69b...` is `refs/tags/v5.6.0` (and `v5`) of
  `actions/setup-python`. Both tags are plain, not annotated, so the hash is the commit.
- Packages: `pypi_hashes.py` compares the 70 hashes of `requirements.txt` with PyPI's
  list for the three pinned releases: all known. In a clean venv
  `pip install --require-hashes --only-binary :all:` installs psycopg, psycopg-binary and
  typing-extensions and nothing else; with the two psycopg hashes changed it installs
  nothing. The tool imports only the standard library and psycopg.
- Logs: with that venv, `weekly --r2` prints `weekly: failed (NotImplementedError)` and
  `nightly` on a remote address without `--r2` prints
  `nightly: failed (RemoteDatabaseNeedsR2)`; a password in the address is not printed.
- Forks and branches: the two workflows run on `schedule` and `workflow_dispatch` only,
  with `contents: read` and no credentials left in the checkout. A fork has neither the
  variable nor the secrets. A branch can only reach the secrets if the Environment allows
  that branch, which is the owner's setting (finding 7).
- The new CI job has no secret, runs on pull requests with `contents: read`, and uses
  actions by tag (ticket 0030 item 5). Log rule on a failing test: finding 5.

## Ticket 0030

Nothing in it blocks the merge. Items 1 to 4 are rightly "before `EXPORT_ENABLED`". Item
1 deserves to go first (finding 2). Items 2 to 4 need R2, the alert or the hosted
project, none of which exist. Items 5 to 9 are hygiene.

## Not checked

- Any workflow run on GitHub, the Environment and its branch rule, Python 3.12 (the
  suites ran on 3.14 here).
- R2, the private Storage client and the cache purge: they do not exist.
- The mutation run (49 mutants) was not repeated.
- The website, the store texts and the disclosure tables that S1 changed were read in the
  diff only.
- The unit outside the fix diff.

## Reusable tests (`docs/reviews/W24-recheck-tests/`)

| File | Use |
|---|---|
| `held_week_by_elimination.py` | finding 1; exit 1 while a held ride's week can be pinned |
| `config_fail_closed.py` | first review finding 3 and finding 2 here; exit code = fail open lines, plus 1 while `[]` leaves the files public |
| `held_rides_runs.py` | ticket 0029: calendar and run scenarios; exit code = failures |
| `crash_sweep.py` | deletion at and after a crash at every store call; exit code = broken rules. `RM_SWEEP_FAULT=1` is its self check |
| `pypi_hashes.py` | `requirements.txt` hashes against PyPI (needs the network) |
| `log_rule_probe/` | the pytest flags of the CI job on failing tests (`probe_leak.py`, `probe_collect_error.py`); grep the output for the marker |
| `*.out.txt` | output of the runs in this re-check |

Run them with `tools/ingest_ref/.venv/bin/python <script>`; they need the local stack
and empty its ride tables.
