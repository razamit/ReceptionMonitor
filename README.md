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

Code license: Apache-2.0. Data license: to be decided.
