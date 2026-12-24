# 0043: the server accepts a slow vehicle beside the track when the filter is faulty

Status: open. Owner: the server re-check (ticket 0025). Not a fault of the apps' filter.
Source: docs/reviews/W0025-model-review.md, finding 3 (branch review-w0025-model).

## Symptom
A ride whose fastest speed is under 15 m/s passes rules A to H. The filter in the apps drops it (no peak
speed), so it can only arrive from an app with a fault.

## Why it matters
It could be a car or a bicycle beside the track. The plan calls it not visible to the server, but no
decision accepts it.

## Scope to decide
- A soft check on the peak speed that quarantines the ride and does not refuse it.
- Until then the plan names it as a limit.
