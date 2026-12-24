# 0042: the server accepts gps samples deep inside a tunnel

Status: open. Owner: the server re-check (ticket 0025), after rules A to H are in SQL.
Source: docs/reviews/W0025-model-review.md, finding 2 (branch review-w0025-model).

## Symptom
A ride with samples marked as gps far inside a tunnel passes every rule A to H. A phone has no gps there,
so such samples come from a faulty filter or a faulty phone.

## Evidence
20 of 20 rides built this way passed the finish and C4. In 663 honest rides there was not one such sample.

## Why it matters
Privacy: nothing published off the rail line. It is a hole in what the server can catch when an app has a
fault, and it can put a signal value at a place where nobody measured it.

## Scope to decide
- One more rule: a gps sample more than 150 m + e inside a tunnel on every kept line fails C3.
- First a scan for honest rides it would refuse: F8a keeps a line for a while, so a fix near a tunnel may
  sit on the wrong one of two lines.
- Conductor's view: add it, but as its own step after A to H, since it needs that scan.
