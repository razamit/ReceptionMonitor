# T0027 review: samples without a radio reading

Standard review by a fresh reader, 2026-12-23. Diff `ab2cb3c..7743a8e`, server and website.
The rule tables of docs/reports/T0027.md and decision 33 were taken as settled.

## Verdict: merge after fixes

No blocker. The SQL, the reference model and the website follow the rule tables in every
case I worked out by hand. Findings 1 and 2 are small and belong in this branch. Finding 3
is text in the report and must be in place before the Android and iOS halves start.

## Findings

### 1. should-fix: only two table constraints refuse a partial group in SQL, and nothing in CI checks that

`supabase/migrations/20261223100000_t0027_radio_unknown.sql:22-27`,
`supabase/migrations/20261222100900_w06_fix_round.sql:270` (`app.chunk_check`).

The schema change moved the four fields from `required` to `dependentRequired`. The database
validator (pg_jsonschema 0.3.3) ignores that keyword:
`jsonb_matches_schema('{"dependentRequired":{"a":["b"]}}', '{"a":1}')` is true. Of the 66
sample fixtures, `app.contract_valid('chunk', ...)` accepts 35 invalid ones. 33 are from this
ticket (`missing-rat`, the 14 `radio-only-*`, the 18 `no-radio-with-*`). The other two
(`latency-without-probe-ok`, `down-kbps-without-bytes`) have the same cause and are older.

The rides are still refused. I sent all 34 bad radio groups through `rpc.ingest_chunk` and
each got 422 `schema`, because `samples_radio_group` and `samples_radio_details` fail on
insert and the RPC turns that into the answer. Two consequences:

- The order differs from the model. A chunk with a sample without `transport` and a last
  `t_offset_s` beyond `duration_s` gets check `C2` from SQL and `schema` from the model. By
  reading, the admission limits also come before the refusal now. Before the change
  `required` caught a missing field first.
- pgTAP file 14 tries the constraints with direct inserts only. The fixtures
  `named-partial-radio-*` run through `run_model_cases.py`, and no workflow runs it. If a
  later migration changes a constraint or the exception list, a partial group is stored
  and CI stays green.

Smallest fix: in pgTAP file 14 send one partial group and one signal value without the group
through `rpc.ingest_chunk` and expect 422 `schema`. Say in the comment above the constraints
that they are the check, since pg_jsonschema ignores `dependentRequired`. If the order should
match the model, add the same test as an `exists` over the samples in `app.chunk_check`.

### 2. should-fix: the public schema says a dropout ends later than it does

`schema/public/v1/ride.schema.json:200`: "It ends at the next sample, or at the first one not
read when service was not seen again."

Case: out of service at 5 s, not read at 10 and 15 s, in service at 20 s. Service was seen
again, so a reader of the file format expects the end at 20 s. The rule and the SQL give
`dropout_end` at 10 s.

Smallest fix: "It ends at the sample after its last one out of service, also when that sample
was not read."

### 3. should-fix, before the app halves: "For the apps" misses readings that only look read

`docs/reports/T0027.md:46-72`. The section says what to do when there is no reading. Both apps
also build a reading from parts, and there the text gives no answer. By reading the code, not
run:

- Android, `RadioReadingBuilder.kt:50-51`: `service?.inService ?: (anyPrimary != null ||
  data?.state == CONNECTED)`. With no service state (listener refused, or not called yet
  after a change of the data SIM), no fresh cell and data `DISCONNECTED`, the sample is
  `NONE`, `false`, `disconnected`. The service state was not read, and the server counts a
  dropout. This is the ticket's own symptom by another way, and point 4 of the report ("one
  optional reading") does not stop it, since `RadioReading` is already one optional value.
- iOS, `CoreTelephonyRadioReader.swift` (`snapshot()`): with no `dataServiceIdentifier` the
  technology is nil, and `RadioMapping.snapshot` makes it "no service".
- In service with an unknown radio type: Android falls back to `Rat.NONE`
  (`RadioReadingBuilder.kt:67`), iOS does so for a technology it does not know (asserted in
  `ModelSupportTests.swift`, `unknownTechnologyKeepsServiceAndRawValue`). `NONE` with `true` is valid. The
  server puts it in radio class `none` and makes a `rat_change` to and from `NONE`. Neither
  the tables nor the section mention it.
- The places that hold the placeholders are not named: `RadioReading.NOT_READ`
  (`RawTick.kt:87`, used in `SampleAssembler.kt:24`), and on iOS `RadioSnapshot.unknown`
  (`RawTick.swift:60`) with `RawTick.radio`, which is not optional and is stored in the tick.

Smallest fix: add to the section: `in_service: false` goes out only when the platform itself
reported no service; without a service state and without proof of service, leave the group
out. Name the places above. The conductor has to say what an unknown radio type in service
is: I did not find a rule for it.

### 4. note: `disclosure.json` still says that the data state counts dropouts

`schema/disclosure.json:766`: "Whether mobile data was connected; counts dropouts." After
decision 33 `in_service` does that. The text is on no page of the site today, but the store
answers are derived from this file. Smallest fix: "Whether mobile data was connected."

## Checked and found right

- **Hand cases.** 20 sequences worked out from the tables, then run through
  `app.ride_event_rows`, `app.process_ride`, `app.stage_ride` and the model on a database of
  my own (snapping replaced by a stub, all rolled back). Events, seconds, distance, both
  shares, the dropout count and the "all" row were as expected in all 20. They cover: unread
  at the start and at the end, both sides of a chunk border with a dropout after it and with
  service after it, never read, a single sample (unread, out of service, unread data state),
  an unread sample before a 295 s gap and after a 200 s gap, unread data next to unread
  samples, `no_data` across both kinds, out of service with `data_state` unknown, radio type
  and cell on both sides of an unread sample.
- **Replaced functions.** Each of the five compared with its latest earlier version
  (`process_ride` with 20261222100800, not 20261222100400 as the header comment says).
  Nothing dropped by accident: `search_path`, invoker rights, revoked grants (read from the
  catalog), the config check and the counts per metric are the same. `stage_ride` lost its
  `exists` guard on purpose. A ride over the summary cap is quarantined and never reaches
  that insert. The "all" rows of a never-read ride are not in the cap count, but one
  geometry version has 627 segments and the cap is 1,000.
- **Nulls.** Every filter in the new SQL leaves an unread sample out, and every division has
  a null for a zero total. Outside android/ and ios/ I found no falsy test of `in_service`
  that reads null as no service, in web, export, functions, harness or tools.
- **Partial groups.** Refused by the JSON schema (by the fixtures; the schema suite was not
  rerun), and by the RPC and the table. Nulls in the group are refused by the validator. The
  ingest function checks only the envelope and integer fields, and passes the rest to the RPC.
- **Privacy.** An unread sample adds no value or column, only nulls. A ride that was never
  read lacks the radio columns, which says no more than its rows. The new `data_unknown_s`
  stays in `app`; the statistics can still be computed from the public ride files alone. The
  site gates each value on its own ride count.
- **Website.** Share of time with data, radio mix, "-" for the dropouts of a never-read ride
  and the cut dropout bands follow the rules. The method page is true in both languages, has
  no em dash, and no Hebrew line opens with a Latin word. The metric name it quotes is the
  label on the site.

## Runs

| Command | Result |
|---|---|
| `supabase test db`, own stack on other ports | 14 files, 473 tests, pass |
| `tools/ingest_ref`: `pytest -q tests` | 148 passed |
| hand cases (scratch script, not committed) | 20 of 20 |
| 34 bad radio groups through `rpc.ingest_chunk` (scratch script) | 34 of 34 refused, 422 `schema` |

The stack was stopped and its volumes removed.

## Not checked

- Not rerun: the random harnesses, the export suite, the schema suite, the ingest function
  tests, all web tests, the site build. The website was read, not opened in a browser, and
  the screenshots were not looked at.
- App code was read only where "For the apps" touches it. No app test was run.
- The 98 regenerated ingest fixtures were not compared one by one.
