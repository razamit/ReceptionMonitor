# 0040: the server has no lower limit on the time between two samples

Status: open. Owner: the server re-check (ticket 0025), after the first real recordings.
Source: docs/reports/W0025.md, section S3 (branch w0025-server-recheck).

## Symptom
A crafted client that sends a sample every second, without speeds, alternating between two places 3 m
apart, passes the re-check for up to 600 s on open track and without a limit in a station zone.

## Evidence
After the fix of ticket 0050 this is what is left at the edge of a station zone (a stand of 1,000 s, 0.5 m inside an edge on
the way; `docs/plans/2026-12-24-server-recheck-zone-edge.md`, section 2, point 2):

| Sample every | places move by | answer |
|---|---|---|
| 1 s | any | passes |
| 2 s | 0 or 1 m | refused |
| 2 s | 2 m | passes |
| 3 or 4 s | 0 to 4 m | refused |

A step is slow for certain by itself only below `8 * (D - 1) - 6` metres, so a step of 1 s never is. Of the stands that pass, C4
quarantines only an exact one above 1,200 s. At the first and last station a step of 1 or 2 s passes in the same way.

Built and run through the reference model in stage S3. Both apps tick every 5 s. No stored honest ride
has a step under 4 s, except one synthetic case.

## Why it matters
The privacy filter runs on the phone; the server check is there to catch a faulty or old filter. A
client written to deceive can also send a made-up ride, which no check can tell from a real one, so
this hole does not weaken what our own apps send. It would still be cheap to close.

## Scope to decide
Look at real recordings first: a phone that wakes up late may send ticks close together. If steps
under 3 s never happen, refuse a ride that has more than a few of them.
