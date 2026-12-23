# 0026: HaMifratz Central has two station ids (geometry, W02)

Status: open. Owner: W02 (geometry pipeline). Found by the W04 re-check 2, N4.

## Symptom
Geometry 2026-12-20.2 holds one place as two stations: `hamifratz-central` (coast line,
km 25.815) and `hamifratz-central-emek` (Emek line, km 0.206). Their zones are 31 m apart
by track.

## Evidence
Generated traces 21720000 and 31676000: the filter ended a ride at the twin of the station
the rider was already in. 21720000 published 7 walk samples from the platform. No other
pair of stations in the bundle has zones less than 200 m apart by track.

## Why it matters
Until the geometry has one id, every filter carries the exception `f6_same_place` in
`schema/params.json`. The server finds the end stations of a ride from the geometry
itself, so it can name the twin where the phone names `hamifratz-central`, and
statistics per station are split in two.

## Scope to decide
- One station `hamifratz-central` with an `on` entry per line, as Lod has. The station
  list, `routes.json` and the server's geometry import change; it is a new geometry version.
- `f6_same_place` skips ids the bundle lacks, so it can stay in place and be emptied later.
- Until then W06 should apply the same list when it derives a ride's stations.
