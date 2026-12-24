# 0041: two ticks within one second make the server refuse the whole ride

Status: fixed on branches, not merged yet: Android f6558da (t0041-android), iOS e99b532 (port-legs-ios).
Source: docs/reviews/W0025-model-review.md (branch review-w0025-model), read in the code by the conductor.

## Symptom
Two kept ticks less than a second apart can get the same `t_offset_s`. Check C2 ("offsets rise") then
refuses the whole ride, and a refusal is final.

## Evidence
- `RecordingSession.loop` takes a tick, then picks the next slot as `max(slot + 1, ceil(elapsed / tick))`.
  When a stalled tick ends just before a slot boundary, that slot is due at once.
- iOS has the same fault (`RecordingManager.tickLoop`): woken at 9.9 s it takes the tick of slot 1 with
  the time 9.9 s, and slot 2 is due at 10.0 s.
- With 3 percent of the ticks 150 to 950 ms after the one before, 76 of 94 generated rides were refused,
  all by C2 alone. One such pair in a ride is enough.

## Why it matters
A rider loses a whole ride because the phone froze for a few seconds. It should be rare: it needs a
tick that is almost 5 s late.

## Decided (2026-12-24, conductor)
- The recorder takes no tick less than 1,000 ms after the last stored one: that slot is skipped, on iOS
  counted as missed. The privacy spec, the filter, the uploader and the server stay as they are.
- Tests on both: a stall that ends 200 ms before a slot, one that ends exactly 1,000 ms before it, a late
  radio sample (Android).
- Recordings made before the fix are not handled. Only the owner's own field test has any, and nothing
  was uploaded from it. Report: docs/reports/T0041.md (with the Android branch).
