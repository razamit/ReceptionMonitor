# 0047: the NI-4 check draws its span too short when the leg before arrived underground

Status: open. Not a leak of a place. Owner: SPEC.md and the privacy model, both ports then follow.
Source: docs/reviews/W19-leg-port-review.md (branch port-legs-ios), finding S1-5, recording `w920322`.

## Symptom
NI-4 says that a ride does not depend on what lies outside its span. For this recording it does, in the
model and in the iOS port alike: a ride back from Navon uses another speed rule (the fit, not the profile)
when the leg before it reached Navon by F7. A nightly generated run can fail on both apps without a port
mistake.

## Why it matters
Little. An outsider could at most infer that the rider came into Navon on a train just before this ride,
at the ride's own start station. No sample of either version is off the train.

## Scope to decide
- NI-4's span includes the arrival extension of the leg before, in SPEC.md and in the model's check. Or
- a departure stretch may not use the previous leg's extension, which changes published samples.
- Conductor's view: the first.
