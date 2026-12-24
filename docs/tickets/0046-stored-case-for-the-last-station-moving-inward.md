# 0046: no stored case has the last station moving inward after F7 named it

Status: done (2026-12-24, branch port-legs-ios). Small. Owner: the privacy model. Source: docs/reviews/W11-leg-port-review.md, finding 9.

## Symptom
A filter that never moves Sn inward after F7 named it passes all 850 stored cases. On Android a unit test
catches it (`F7StationTest`). Nothing shared holds it for iOS.

## Scope to decide
Store `farFromTheZone` of `F7StationTest` (Herzliya to the airport, 15 s without a tick before the zone) as
a case made by the model, then run both ports on it.

## Done
Stored as `e-stationclip-far-before-the-zone-arrive`, written by the model
(`tools/privacy_ref/gen/edge_station_clip.py`). 851 cases now; the 850 older files did not change. iOS also has
the six recordings of `F7StationTest` as `F7StationTests`. Results: docs/reports/W19-leg-port.md, last section.
