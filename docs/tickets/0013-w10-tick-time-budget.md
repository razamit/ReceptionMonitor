# 0013: W10 radio tick time budget is thin; a timeout loses the whole reading

Status: open. For W10 S2 (device check) and RecordingSession (W09 code), before field
ride 1 if the device check shows timeouts.

## Symptom and evidence
docs/reviews/W10-review.md, should-fix 7. A tick waits up to 1.5 s for cells
(`RadioSamplerConfig.cellWaitMs`), then makes about eight binder calls for the network
identity (`createForSubscriptionId`, operator, name, SIM operator, roaming, modem count,
`getSimState` per slot) inside the 2 s limit of `RecordingSession.radioTimeoutMs`. With
the screen off and a slow modem every tick may wait the full 1.5 s. When the 2 s limit
hits, the listener values that were ready are lost too, since the whole `sample()` is
cancelled.

## Why it matters
Ticks without a radio reading in exactly the slow, poor coverage moments the project
measures.

## Scope to decide
- Cache the network identity for some seconds (it changes rarely; drop the cache on a
  data SIM switch). Small, inside `TelephonyRadioSampler`.
- Lower `cellWaitMs` to about 1 s, or derive it from the session's limit.
- Let a timeout keep the listener part: build the reading from the newest cell set
  without waiting when the budget is nearly used, instead of being cancelled.
- Measure in W10 S2 first: tick duration spread with the screen off.
Not done in the W10 fix round: it touches `RecordingSession`, which another fixer was
changing, and the numbers need the device.
