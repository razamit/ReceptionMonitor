# 0001 W06 server checks the schema cannot enforce

Status: open. Filed 2026-12-21 from review W01-W08, findings 3, 11 and 12.

## Symptom

The v1 JSON Schemas accept several inputs that are wrong but cannot be refused by a
schema alone:

- Android-only sample fields (`rsrp`, `pci`, `cell_id` and the rest of the
  `platforms: ["android"]` sample rows in `schema/disclosure.json`) in chunks with
  `seq` above 0 of an iOS ride. Chunk 0 is now refused by `schema/v1/chunk.schema.json`;
  later chunks do not carry the header, so the platform is unknown there.
- `lat` and `lon` with more than 5 decimals (12 decimals are accepted).
- Loose pairs: `down_bytes`, `down_ms`, `up_bytes`, `up_ms` alone; `colo` and
  `asn_group` without `probe_ok`; `rat: NONE` with signal values (chosen on purpose).
- `sample_count` minimum is 1, while filter F10 keeps only rides of 60 ticks or more
  (`schema/params.json`). `duration_s: 0` with `sample_count: 3600` is accepted.
- `started_hour` accepts `+03:00` in winter and 31 February.

## Evidence

Review `docs/reviews/W01-W08-review.md`, findings 3, 11 and 12, probed with Ajv against
the real schemas.

## Why it matters

A forged or buggy client could feed signal statistics into iOS rides, publish
coordinates more precise than the plan allows, or skew W06 statistics that assume the
pairs come together.

## Scope to decide

W06: add each as a hard (C1) or soft check with a test per case, and add an invalid
chunk fixture or server test for an iOS ride with Android fields in `seq` 1. Decide
whether to raise `sample_count` minimum to the F10 value in the schema, with a params
test, or leave it to the server.
