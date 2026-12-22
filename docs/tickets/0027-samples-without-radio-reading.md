# 0027: samples without a radio reading count as no service

Status: open. Blocks turning uploads on for riders.

## Symptom

Schema v1 requires `rat`, `in_service`, `data_state` and `transport` in every sample. When
the phone had no radio reading for a tick, both apps send `NONE`, `false`, `unknown`,
`none`. The server reads `in_service: false` as a dropout and counts the seconds as no
service.

## Evidence

W12 end to end run: three such samples became a 15 s `dropout` event that did not happen
(docs/reports/W12.md, Deviations). Server rules: `supabase/migrations/20261222100400_w06_process_ride.sql`
and `20261222100800_w06_segment_seconds.sql`.

## Why it matters

Dropouts and seconds without service are what the project measures. Invented ones make
the public numbers wrong.

## Decision (decision 27)

The four fields become a group: all present, or all absent when the radio was not read.
A sample without them is unknown: no dropout, no radio or cell event, and its seconds are
in neither the service nor the no service totals. Nothing is deployed, so schema v1
changes in place. Do it after W24 merges, since both touch the same SQL. Covers: schema and
fixtures, contract migration, ride processing, segment and public statistics, the
reference model, Android, iOS, website types.
