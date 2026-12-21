# ReceptionMonitor

Open source apps that measure cellular reception on Israeli train rides, and a public
site that shows the crowd data per rail segment, per operator and per network type.

- **Android app** (Kotlin): records GPS plus full radio data (operator, 4G/5G, RSRP,
  RSRQ, SINR, cell, band) and runs light latency and throughput tests.
- **iPhone app** (Swift): records GPS, 4G/5G and the same latency and throughput tests.
  iOS gives apps no signal strength or operator, so the rider picks the operator.
- **Backend**: Supabase (Postgres + PostGIS) for ingest and stats, a static site on
  Netlify, periodic open data dumps.

Privacy first: points away from the rail line are dropped on the phone before upload,
there is no account and no device ID, and times are stored relative to the ride start.

Status: planning. See `docs/plans/` and `docs/research/routes-report.md`.

## Data contract

The data contract lives in `schema/` and is the source of truth for the apps, the ingest
function and the published data (plan section 2).

- `schema/v1/*.schema.json`: JSON Schemas (draft 2020-12) for the ride header, one sample,
  the upload calls (`chunk`, `finish`, `delete`) and their responses. Unknown fields and
  null values are rejected; absent values are omitted.
- `schema/params.json`: privacy filter thresholds (F1 to F10), server checks (C1 to C5),
  measurement budgets and upload limits, shared by both apps and the server.
- `schema/operators.json`: Israeli and Palestinian networks under MCC 425, including
  virtual operators, each with a source, and the network group a public ride shows.
- `schema/disclosure.json`: every field the phone sends, why, where it goes, whether it
  is public, and its Play data safety and Apple privacy label types. CI fails when a
  schema field has no entry here.
- `schema/fixtures/v1/`: valid and invalid examples that the Android, iOS and server tests
  load. Regenerate them with `npm run fixtures`; never edit them by hand.

```
cd schema
npm ci
npm test                                   # schemas, fixtures, disclosure, data files
npm run check:disclosure                   # the CI disclosure check alone
node scripts/validate.mjs chunk my.json    # validate a file against a schema
```

A change to a schema field means a matching change to `disclosure.json`, the fixtures and,
for a breaking change, a new `schema_version`.

Code license: Apache-2.0. Data license: to be decided.
