# Public files (format_version 1)

The files the weekly release job (W24) writes to public storage and the website reads.
JSON Schemas (draft 2020-12) are in `v1/`. Until W24 exists, `web/scripts/make-fixtures.mjs`
writes fake files in this format, marked `"fake": true`, and the web tests validate them
against these schemas.

| File | Schema | Content |
|---|---|---|
| `index.json` | `index` | release batch, geometry version, licenses, periods, trust levels, network groups, and the paths of every other file (relative to the base) |
| `geometry/<geom_version>/` | (geometry files) | `routes.json`, `lines.geojson`, `stations.geojson`, `segments.geojson`, `ATTRIBUTION.md`, copied from `schema/geometry/` (ODbL) |
| `segment_stats/<period>/<trust>.json` | `segment_stats` | per segment, network group, radio class and platform: ride count and, per metric, rides measured with p50, p10 and p90 of the ride medians. Columnar |
| `route_stats.json` | `route_stats` | per route, period, network group, platform and trust: ride count and medians over rides. Columnar |
| `rides/index.json` | `rides_index` | public records of the released rides |
| `rides/<ride_id>.json` | `ride` | one ride: the public record, its public samples (columnar, never `lat`, `lon` or `cell_id`) and events |
| `tombstones.json` | `tombstones` | IDs of deleted rides |

Rules from the plan that the format carries:

- Time beside a ride is only `period` (ISO week or month) and `day_part`.
- A ride record carries no maker, model, OS, app version, operator brand or SIM field.
- Samples carry `line_id`, `track_km` and `segment_id`, never coordinates; join them with
  the ODbL geometry.
- Metrics: `rsrp` (dBm, Android only), `latency_ms`, `down_kbps`, `up_kbps`,
  `connected_share` (0 to 1). The site shows a value only from 5 rides up, counted per
  metric: `segment_stats` and `route_stats` carry a `<metric>_n` column beside every
  median (the rides that measured it), and the site gates each value on its own count,
  not on `rides`. An iPhone ride counts in `rides` but never in `rsrp_n`.
- A sample whose radio was not read has null in `rat`, `in_service`, `data_state` and
  `transport` (ticket 0027). It is unknown: no dropout, in no radio class, and its time is
  in no share. `data_state` `unknown` in service means that only the data state was not
  read: it is service, and its time is left out of `connected_share`.
- `rat_class` `all` aggregates every sample of a ride on the segment; `4G`, `5G` and the
  others only the samples on that radio type.
