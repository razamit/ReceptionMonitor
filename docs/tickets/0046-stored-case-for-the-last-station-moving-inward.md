# 0046: no stored case has the last station moving inward after F7 named it

Status: open. Small. Owner: the privacy model. Source: docs/reviews/W11-leg-port-review.md, finding 9.

## Symptom
A filter that never moves Sn inward after F7 named it passes all 850 stored cases. On Android a unit test
catches it (`F7StationTest`). Nothing shared holds it for iOS.

## Scope to decide
Store `farFromTheZone` of `F7StationTest` (Herzliya to the airport, 15 s without a tick before the zone) as
a case made by the model, then run both ports on it.
