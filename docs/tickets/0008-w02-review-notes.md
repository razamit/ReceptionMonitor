# 0008: W02 review notes left open after the fix round

Status: open. From docs/reviews/W02-review.md notes 7 to 13. Small items, none blocks
W04 or the server.

## Symptom and evidence
- Test gaps (7) still open: exact distances between known stations
  (`tests/test_s2_lines.py:134` allows 1.5 km); the stop order test skips stops that
  are not on the line. Junction coverage, zones across line ends and the committed
  checksums now have tests (`tests/test_fix_round.py`).
- (8) Stations in the extract but not in `lines.yaml` are never reported (Malha,
  Biblical Zoo, three historic objects, node 1848311111). GTFS cross-check open.
- (9) `karmiel-21` is a 2.6 m segment; fold short tails into the previous one.
- (10) 57 of 70 stations have no `name:ar` in OSM.
- (11) Ben Gurion Airport is flagged underground with no OSM tunnel, so the F2 tunnel
  rule never applies there and its reach is 3 km.
- (12) `preview_bytes` is set after the manifest is written; `manifest.json` and
  `preview.html` are not in `SHA256SUMS`.
- (13) The GeoJSON files carry no license or attribution field; the preview loads
  Leaflet from unpkg without an integrity hash.

## Why it matters
Mostly data quality and attribution hygiene. 11 changes privacy reach near the
airport; 13 matters once files are copied alone under the ODbL.

## Scope to decide
One small run before the public launch: warnings for unlisted stations, fold short
segments, license fields in GeoJSON, SRI on Leaflet, preview in the sums, and a
decision on Ben Gurion Airport's tunnel flag.
