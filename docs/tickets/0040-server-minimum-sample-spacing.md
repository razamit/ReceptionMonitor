# 0040: the server has no lower limit on the time between two samples

Status: open. Owner: the server re-check (ticket 0025), after the first real recordings.
Source: docs/reports/W0025.md, section S3 (branch w0025-server-recheck).

## Symptom
A crafted client that sends a sample every second, without speeds, alternating between two places 3 m
apart, passes the re-check for up to 600 s on open track and without a limit in a station zone.

## Evidence
Built and run through the reference model in stage S3. Both apps tick every 5 s. No stored honest ride
has a step under 4 s, except one synthetic case.

## Why it matters
The privacy filter runs on the phone; the server check is there to catch a faulty or old filter. A
client written to deceive can also send a made-up ride, which no check can tell from a real one, so
this hole does not weaken what our own apps send. It would still be cheap to close.

## Scope to decide
Look at real recordings first: a phone that wakes up late may send ticks close together. If steps
under 3 s never happen, refuse a ride that has more than a few of them.
