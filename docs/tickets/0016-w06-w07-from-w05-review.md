# 0016 W06 and W07 items from the W05 review

Status: open. Filed 2026-12-22 from docs/reviews/W05-review.md, findings 5 and 8, notes
11 and 13.

## Symptom

- A tombstoned ride ID and a live ride with the same ID can coexist: `app.deletions` and
  `app.rides` share no constraint.
- `open_until` and `ride_stubs.expires_at` must now be on the hour (check constraints in
  `20261222000300_ride_constraints_fix.sql`); the RPCs have to round the expiry up.
- `attestation_token` may stay only while a ride is `open`; finish must check it and
  then clear it in the same statement that changes the status.
- `app.limiter_keys` keeps the daily HMAC key beside `app.rate_limits.key_hash`. A dump
  or a reader of both recovers IPv4 addresses by trying all 2^32 of them.
- service_role can read `vault.secrets`, so the limiter key must not move there either.
- Every SQL role sees row counts of `app` tables in `pg_class` and `pg_stat_all_tables`.
- PostgREST answers GET for STABLE and IMMUTABLE functions in an exposed schema.

## Evidence

Review findings 5 and 8, notes 11 and 13, and the fix round report
(docs/reports/W05.md, "Fix round").

## Why it matters

A live ride under a tombstoned ID undoes a deletion. A key beside its hashes undoes the
address hashing (plan section 5). Row counts tell an outsider how many rides are in
flight, which is low risk but should be a choice.

## Scope to decide

W06: refuse chunk 0 for a tombstoned ID inside the ride lock, with a test; round expiries
up to the hour; clear the token at finish; keep every RPC that writes VOLATILE. W07: keep
the HMAC key in the function environment, drop `app.limiter_keys` in a migration and
remove it from test 01's table list. Record the row count visibility as accepted or
close it, in docs/DECISIONS.md.

## Added from W27 (2026-12-22)
The website's ride deletion form posts a gzip body to `PUBLIC_INGEST_BASE/ingest/v1/delete`
from the browser. W07 must answer the CORS preflight (allow the site origin,
`Content-Type`, `Content-Encoding`) and accept gzip bodies on that route, or the form
fails in production.
