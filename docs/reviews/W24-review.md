# W24 full review: statistics, nightly staging, weekly release

Reviewer: Fable 5.2, high effort, 2026-12-22. Code: main at merge 1d57382. The reviewer
did not write W24. Experiments ran on a clone (`/tmp/rm-review-w24/repo`) against the
local Supabase stack only.

Status: S1 (privacy and exposure) and S2 (deletion and fault injection) done, with runs.
S3 done: numbers and workflows by reading, and the mutation run (51 mutants, table at
the end).

Scripts for the fixer: `docs/reviews/W24-tests/` (see "Reusable tests").

## Blockers

### 1. field_stats: a falling count pins header values on a deleted ride (ran)

- Where: `supabase/migrations/20261223000400_w24_stats.sql:62-64` and `:114-172`
  (`refresh_public_stats` rebuilds every row), `tools/export/export/weekly.py:38-40` (it
  runs in every weekly run, also one that releases nothing), `weekly.py:133` (tombstones).
- Scenario: someone keeps every weekly copy of `field_stats.json` and `tombstones.json`.
  A named row never falls unless a ride leaves (a deletion, or a withdrawn filter
  version). In a week with one new tombstone, every named row that falls is a header
  value of that ride ID: maker, model, OS version, app version, operator brand, SIM
  operator, roaming, multi SIM, budget profile, filter version. A count rounded down to 5
  falls with chance about 1 in 5 per field, so with 11 fields most single deletions show
  at least one value; a value that sat exactly on the 20 ride floor disappears and is
  shown for certain. The attacker also still holds the deleted ride's old public file
  (pair, period, day part, samples), so the device is now beside the ride.
- This breaks plan section 4: "never beside a ride ID" and "a change between two
  releases cannot be pinned on one ride". The rider who asked for deletion is the one
  exposed.
- Confirmed: `attack_field_stats_diff.py`, part B, production thresholds, real jobs. One
  released Pixel 9 ride deleted, nothing else that week. From the public files alone:
  `device_model 'Pixel 9' 20 -> 0`, `device_maker 'Google' 20 -> 0`,
  `os_version 'android 15' 20 -> 0`, and 7 more fields, all true for the tombstoned ID
  (`attack_field_stats_diff.out.txt`).
- Direction for the fix (owner decision, the plan is silent): rounding alone cannot hide
  a change caused by one known ride. Options: do not rebuild `field_stats` in a run that
  only removes rides and let removals show only together with a release of at least the
  batch minimum (then a fall is still attributable when additions cannot lower a row, so
  this is not enough alone); publish `field_stats` on a slower rhythm than rides and
  tombstones (for example monthly); or publish the tombstone list with a delay of
  several releases so that a fall cannot be matched to an ID. Each one weakens either
  "drops out of aggregates at the next weekly release" or the tombstone list, so it is a
  plan change.

### 2. field_stats: a rising count pins a value on a ride that is alone in a public class (ran; plan gap)

- Where: `20261223000400_w24_stats.sql:127-128` (OS and app version are prefixed with
  the platform), `:114-172` in general; plan section 4, thresholds paragraph.
- Scenario: `platform` and `network_group` are public beside every ride. A release of 20
  rides with exactly one iOS ride: any row that only an iOS ride can raise (an iPhone
  model, `ios 18`, `ios 1.0.0`) and that goes up belongs to that ride ID. The same holds
  for one ride of a network group and the operator brand and SIM operator rows of that
  group, and for Android only fields when a release has one Android ride. The 20 ride
  batch minimum does not protect: the public class cuts the batch down to one ride.
- Confirmed: `attack_field_stats_diff.py`, part A: release of 19 Android rides and one
  iPhone ride, `device_model 'iPhone16,2' 20 -> 25` and `os_version 'ios 18' 20 -> 25`,
  both true for the one iOS ride ID.
- W24 follows the plan and the model here. The plan's claim does not hold, so this needs
  the owner's call before `EXPORT_ENABLED`. With early volumes (20 to 30 rides a week) a
  lone iOS ride in a batch is the normal case. Options as in finding 1 (slower rhythm
  for `field_stats`), or count a ride into `field_stats` only once its class has at
  least N new rides since the last change.

## Should-fix

### 3. `weekly_release` fails open when a threshold key is missing from the config (ran)

- Where: `20261223000300_w24_release.sql:64-67` (small pair) and `:73-77` (batch
  minimum). `count(*) < null` and `n < null` are not true, so the ride gets rule `week`
  and the run does not stop.
- Scenario: `publication` is edited by hand and loses or misspells `min_batch_rides` or
  `small_pair_rides`. The next run releases any number of rides, all with week periods.
- Confirmed: `02_config_fail_open.sql`. Full config: `{"released": 0}` for 3 due rides.
  Keys removed: `{"released": 3}`, rule `week` for all three. Rolled back.
- Fix: raise when any of the seven keys is null (the function already raises when the
  whole value is missing), and the same in `refresh_public_stats` and
  `field_stats_guard` (they fail closed today, by luck of the comparison direction).

### 4. The nightly job honours deletions only after staging succeeds (ran)

- Where: `tools/export/export/nightly.py:34-39`. Order: housekeeping, staging, then
  removal of private objects and public files of deleted rides.
- Scenario: the private bucket refuses a write (quota on the free plan, outage, bad
  key). Staging raises on the first new ride, every night. The public file and the
  private archive of every ride deleted since stay where they are, with no end, while
  the delete call answered 200.
- Confirmed: `attack_deletion_faults.py` F1: three nights with a failing `put`; the
  deleted released ride's public file is still there each night and 3 private objects of
  deleted rides remain. A healthy night removes them.
- Fix: run steps 3 and 4 first, or in a `finally`, and let one failing ride not stop the
  rest of staging.

### 5. The weekly job publishes the file of a ride deleted during the run (ran)

- Where: `tools/export/export/weekly.py:58-91`. The snapshot is read at `:60`; ride files
  are written from it afterwards with no second look at the database.
- Scenario: the delete call arrives after the release transaction and the snapshot,
  before the ride's file is written (seconds locally, minutes with uploads). The rider
  gets `deleted`; then the ride's samples go public for the first time and stay up to a
  day, and `rides/index.json` and the statistics carry the ride for a week.
- Confirmed: F2 in `attack_deletion_faults.py`: delete answered 200 during the run, the
  file was written afterwards, the next nightly run removed it.
- Fix: before writing `rides/index.json`, read `api.deletions_public` again, remove
  those files and drop those rides from the index (the statistics may keep them until
  the next run, as the plan says).

### 6. Workflows: unpinned actions and packages next to the privileged database URL (read)

- Where: `.github/workflows/nightly.yml:31-35`, `release.yml:25-29`,
  `tools/export/requirements.txt`.
- `actions/checkout@v4` and `actions/setup-python@v5` are tags, not commit SHAs.
  `pip install -r` has no hashes, and installs `pytest` and `jsonschema` (with unpinned
  dependencies) into the job that holds `RM_DB_URL`, which can read everything.
- The secrets are repository secrets. Any workflow file on any branch that a
  collaborator can push reads them. Put them in an Environment limited to `main` (with
  the owner as required reviewer if wanted) and name it in both jobs.
- What is fine: no `pull_request` or `pull_request_target` trigger, `permissions:
  contents: read`, forks get neither the variable nor the secrets, the shared
  concurrency group, the `EXPORT_ENABLED` switch, `--r2` stopping before the database
  (ran: `weekly: failed (NotImplementedError)`).

### 7. CI does not run the export tool's tests or the model comparison (read; see mutation run)

- Where: `.github/workflows/ci.yml:78-97` runs pgTAP only.
- `tools/export/tests` (replay against the W30 model, deletion, log rule) and
  `tools/ingest_ref/tests` run only by hand. A later change to `weekly_release` or the
  jobs is guarded in CI by pgTAP tests 03, 12 and 13 alone. In the mutation run 21
  mutants were caught only by the export tests, among them the small pair limit (R04,
  R05), the batch minimum (R07), the week label and the time zone (R12, R18, R20), the
  station pair direction (R13), every naming threshold of `field_stats` (T01 to T03),
  statistics over a withdrawn filter version (T06) and every job rule (P01 to P10).
- Fix: a CI job that starts the stack and runs `tools/export/tests` and
  `tools/ingest_ref/tests`, or pgTAP cases for those rules.

### 19. Six mutants survive (ran; numbered in the order found)

- T05: the coarse medians of a `field_stats` row under the 20 ride floor are published
  and no test notices (`20261223000400_w24_stats.sql:171`). This is the rule of plan
  re-check item 6; the `other` row with 5 to 19 rides is the row it protects.
- R19: `stage_ride` no longer deletes the samples (`20261223000200_w24_staging.sql:145`)
  and no test notices. The samples hold position and cell IDs and are promised to live
  about two days.
- R06 and T04: the small pair count that includes decided rides, and the maker fold
  named without the station pair spread. Both need a rare history (a ride that returns
  to the allowlist into a small cell; a fold on few pairs). Add one fixed case each.
- P06: the export reads as the privileged user instead of exporter. P09: private object
  keys made from the clock instead of random bytes (plan section 13, item 13).
- Fix: one pgTAP assertion each for T05, R19 and R06, a fixed case for T04, a test that
  `current_user` is exporter inside `Db.exporter()`, and a test that two keys made in
  the same microsecond differ and hold no time.

## Notes

8. `tombstones.json` can name a ride that never had a public file. `delete_ride` takes
   `was_published` from the status (`20261222100600_w06_rpcs.sql:341-344`), and the status
   is set before any file exists. Ran (F3): weekly dies after its transaction, a ride of
   the batch is deleted, the next run lists it. Harmless (a random ID), but the list is
   described as "released rides only".
9. GitHub disables scheduled workflows of a public repository after 60 days without
   repository activity. The nightly job then stops and deleted rides stay public. This
   is one concrete cause for the known "missed-run alert" item.
10. The duration of the public nightly job follows the number of rides staged that night
    (one archive, one staged object and one function call per ride,
    `nightly.py:70-91`). The log prints no count, the step time does.
11. `app.deletions.archive_removed`, `staged_removed` and `public_file_removed` are set
    once by `delete_ride` and never updated. The nightly job instead asks the public
    store for every tombstoned ride every night (`nightly.py:105-115`), which grows
    without end once R2 is real.
12. A constraint error inside `stage_ride` or `weekly_release` makes Postgres log the
    failing row: ride ID, start of the secret hash, receive date, device (seen in the
    local log from the suite's own probe). The plan allows no ride ID in logs. The
    checks on `ride_summaries` (`20261223000100:23-36`) are the realistic source.
13. A withdrawn filter version shows which ride IDs carry it: they leave without a
    tombstone and return later. By plan, but `filter_version` is a `field_stats` only
    field. For the privacy page.
14. The exporter login reads the samples of every ride that waits for staging, with its
    ride ID, within a day of upload. Its password needs the same care as `RM_DB_URL`.
15. `ride_archive_json` removes columns by a deny list over `to_jsonb(r)`
    (`20261223000200_w24_staging.sql:53-66`). A column added to `app.rides` later goes
    into the private archive without anyone deciding it.
16. `rides/index.json` lists a released ride whose staged object is missing; the job
    counts it in `missing` (`weekly.py:80-82`) and still prints `weekly: ok`.
17. Signal is defined two ways: `segment_stats` takes the median of `rsrp` and only
    without one the median of `nr_ss_rsrp` (`20261223000400:70`); `route_stats` takes the
    median of `coalesce(rsrp, nr_ss_rsrp)` per sample (`20261223000200:123`). They differ
    on rides that mix LTE and standalone 5G.
18. A held ride's month is the month of its batch week's Thursday (W30 finding 5). A ride
    received on Sunday 1 February carries January and goes out on 9 February, before
    the calendar month of its receipt has ended, which is what the plan text asks for.
    Already decided in W30; the privacy page should use the same words.

## The model change from S1 (question 4)

Right by the plan, and a tightening, not a weakening. Read against
`tools/ingest_ref/ingest_ref/publication.py:119-143` and `weekly_release:63-80`.

- A `week` decision is now always taken in the run that releases the ride, so the cell
  is counted after every deletion that came before. That is the W30 re-check text.
- A `month` decision can be taken in a releasing run before the ride goes out. It is
  the careful side and is never revisited.
- A cell (received week, pair) can only grow between runs through a ride that is staged
  late or whose filter version returns to the list. Both are real members of the batch,
  so `week` is then correct by the plan text. Rides of other weeks never join a cell.
- SQL and model agree on the three conditions (due, cell under `small_pair_rides`,
  fewer than `min_batch_rides` going out).
- Left open as before: the owner call of ticket 0020 (per pair and public period), and
  cells that shrink after release through deletion, which nothing can prevent.

## Checked and found in order

- Roles (ran `01_roles_exposure.sql`): anon, authenticated and service_role hold no
  privilege on any relation or function of `app` and `api`; service_role executes the
  four RPCs only; exporter has SELECT on the `api` views and nothing else; no W24
  function is SECURITY DEFINER; every W24 view is `security_barrier`.
- Lineage lint (ran `03_lint_probes.sql`): six leaky view shapes (nested whole row,
  `row_to_json` of a subquery, a system column, one of our functions, an ORDER BY on a
  private column, `query_to_xml`) are each caught by a check of test 03, and
  `query_to_xml` runs as the caller and is denied.
- Logs of the CLI (ran): wrong password, remote host without `--r2`, `hostaddr` trick,
  host list, `--r2`: one fixed line with the error class each time.
- Public record and files (read): no start hour, receive date, device, build or
  operator brand beside a ride; periods and day parts are set at release; files are
  written in ride ID order; private keys are random.
- Numbers (read): due date, ISO week and month labels, the Thursday rule, day part
  hours, Israel time through `at time zone` on a `timestamptz` (the clock change moves
  no boundary: the parts change at 05, 10, 15 and 20, weeks and months at midnight),
  per metric counts, empty groups (count 0, null quantiles), rounding down to 5.

## Mutation run

Driver:
`docs/reviews/W24-tests/mutation_run.py` (51 mutants: release rules, labels, statistics,
views, jobs). Verdict per mutant: `pgtap` (caught by tests 03, 12, 13, which CI runs),
`export` (caught only by the export tool's tests, not in CI), `SURVIVED`.

51 mutants: 24 killed by pgTAP (in CI), 21 killed only by the export tool's tests (not in CI), 6 survived. The unmutated code passes both (124 s). The export tests ran with one history of each kind (`RM_REPLAY_HISTORIES=1`).

| Mutant | What it breaks | Killed by |
|---|---|---|
| P06 | the export reads as the privileged user | **survived** |
| P09 | private keys from the clock, not random | **survived** |
| R06 | small pair count includes decided rides | **survived** |
| R19 | samples kept after staging | **survived** |
| T04 | maker fold named without the pair spread | **survived** |
| T05 | medians for a row under the floor | **survived** |
| P01 | nightly keeps the public file of a deleted ride | test_delete.py |
| P02 | nightly keeps private objects of deleted rides | test_delete.py |
| P03 | weekly leaves the file of a withheld or deleted ride public | test_replay.py |
| P04 | CI log prints the error message | test_jobs.py |
| P05 | nightly rewrites index, statistics and tombstones | test_delete.py |
| P07 | remote database accepted without --r2 | test_jobs.py |
| P08 | no_data events published | test_publicfiles.py |
| P10 | CI log prints a count | test_jobs.py |
| R04 | small pair limit one lower | test_delete.py |
| R05 | small pair counted across batches | test_replay.py |
| R07 | batch minimum one lower | test_delete.py |
| R11 | held ride carries the month of its start | test_delete.py |
| R12 | week period from the receive date | test_delete.py |
| R13 | station pair with direction | test_delete.py |
| R18 | ride start in UTC, not Israel time | test_delete.py |
| R20 | day part from the UTC hour | test_delete.py |
| T01 | value named without the station pair spread | test_delete.py |
| T02 | value named without the batch spread | test_delete.py |
| T03 | named value floor one lower | test_delete.py |
| T06 | statistics count rides with a withdrawn filter version | test_replay.py |
| T13 | day type one day late | test_delete.py |
| R01 | release one week early | pgTAP 13 |
| R02 | release a ride that is not staged | pgTAP 13 |
| R03 | release a ride with a filter version off the list | pgTAP 13 |
| R08 | batch minimum counts held rides that do not go out | pgTAP 13 |
| R09 | small pair decided in a run that releases nothing (the old model) | pgTAP 13 |
| R10 | held ride does not wait for the month to end | pgTAP 13 |
| R14 | batch label one week late | pgTAP 13 |
| R15 | day part boundary 10:00 | pgTAP 13 |
| R16 | day part boundary 20:00 | pgTAP 13 |
| R17 | month of a week from its Monday | pgTAP 13 |
| T07 | segment metric count = all rides | pgTAP 12 |
| T08 | route metric count = all rides | pgTAP 12 |
| T09 | segment attested includes trust 1 | pgTAP 12 |
| T10 | held ride also counted in the month of its start week | pgTAP 12 |
| T11 | field latency median not coarse | pgTAP 13 |
| T12 | segment connected share ignores no data | pgTAP 12 |
| T14 | p10 is p20 | pgTAP 12 |
| T15 | dropouts per 10 km | pgTAP 12 |
| T16 | held ride not counted in its month | pgTAP 12 |
| T17 | field counts not rounded | pgTAP 13 |
| V01 | rides_public shows a withdrawn filter version | pgTAP 03 |
| V02 | tombstones name rides that were never released | pgTAP 03 |
| V03 | exporter reads samples of quarantined rides | pgTAP 12 |
| V04 | rides_public without security_barrier | pgTAP 03 |

## Not checked

- R2 and the private Storage client (they do not exist), cache purge, real workflow
  runs on GitHub, the hosted project's log settings.
- The website on the export, and ticket 0027 and the report's open items (excluded by
  the brief).
- Whether schema v1 limits the characters of `device_model`, `device_maker` and
  `app_version`: these strings are published verbatim in `field_stats.json` once named.
- The clock change was checked by reading and by the two time zone mutants, not by a
  dedicated run on the change dates.

## Reusable tests (`docs/reviews/W24-tests/`)

| File | Use |
|---|---|
| `attack_field_stats_diff.py` | findings 1 and 2; exit 1 while a value can be pinned |
| `attack_deletion_faults.py` | findings 4, 5 and note 8; exit code = findings |
| `02_config_fail_open.sql` | finding 3 (needs released rides in the database) |
| `01_roles_exposure.sql`, `03_lint_probes.sql` | role and lint checks, read only or rolled back |
| `mutation_run.py` | the mutation run; needs a throwaway clone |
| `*.out.txt` | output of the runs in this review |

Run them with `RM_REPO=<checkout> tools/ingest_ref/.venv/bin/python <script>`; they empty
the ride tables of the local database.
