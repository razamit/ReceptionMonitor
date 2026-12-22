# 0015 W24 public views: security_barrier, pinned columns, lineage allowlist

Status: open. Filed 2026-12-22 from docs/reviews/W05-review.md, note 9 and finding 2
(the W05 fix round closed the suite part).

## Symptom

- exporter can create `pg_temp` functions. On a test view with
  `where line_id <> 'a1'`, a cheap function in the caller's WHERE clause saw the hidden
  row; with `security_barrier` it did not.
- The fix round pinned the exact columns of every `api` view and the base tables they
  may read (`supabase/tests/03_exporter_and_public_views.test.sql`). Today that list is
  geometry only.
- `field_stats` now refuses a named value under 20 rides; only `value = 'other'` may be
  smaller (`20261222000300_ride_constraints_fix.sql`). Plan section 4 also folds a model
  into its maker; a maker row under 20 rides would be refused.

## Evidence

Review note 9 (reviewer's test view, run as exporter). Plan section 4, thresholds.

## Why it matters

The ride views hide quarantined rides, unlisted filter versions and values under a
threshold with WHERE clauses. Without `security_barrier` a function in the caller's
query can see those rows before the filter.

## Scope to decide

W24 S1: create every filtered `api` view `with (security_barrier)` and add a suite check
that every `api` view with a WHERE clause has it. Add each ride view to the pinned column
list and each base table it reads to the lineage allowlist in test 03, with a review of
the columns its filter reads. Decide how a model folded into its maker is stored (a
value such as `samsung (other)` under the floor, or always 20 or more) and adjust
`field_stats_named_value_floor` with a test.

## Added by the W05 re-check (2026-12-22), finding 14
A whole-row reference such as `to_jsonb(g)` passes the lineage check in
supabase/tests/03 (mutation N01 missed). Harmless on geometry today, but once W24
allowlists ride tables it would publish `secret_hash`, `lat`, `lon`. W24 must make the
lineage check reject whole-row references in `api` views, with a test.

## 2026-12-22
`field_stats` is not published (decision 29); its table, view and floor are gone. The points
about it above are history.
