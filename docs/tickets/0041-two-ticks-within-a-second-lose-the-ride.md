# 0041: two ticks within one second make the server refuse the whole ride

Status: open. Owner: the Android recorder, before the next field APK, and the iOS recorder.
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

## Scope to decide
- The recorder takes no tick less than 1,000 ms after the last one: skip to the next slot. The privacy
  spec and the server stay as they are.
- A test with a stall that ends 200 ms before a slot boundary.
- Recordings made before the fix: should the uploader drop the second tick of such a pair?
