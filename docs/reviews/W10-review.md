# W10 review: Android radio sampler

Standard review, read only. Scope: `git diff 7b9fba5^1 7b9fba5 -- android schema`.
Reviewer: Fable 5.2 (native). Date 2026-12-22.

Verdict: 1 blocker, 6 should-fix, 6 notes. The structure (port seam, pacer, generation
guarded listener state, pure builder, bounds that drop) is sound. The blocker is about
stale signal values that carry no age.

Paths below are relative to
`android/core-recorder/src/main/java/com/rzailabs/receptionmonitor/recorder/radio/`.

## Checks run

- `./gradlew :core-recorder:test`: BUILD SUCCESSFUL, exit 0.
- Read every main file of the diff. Test files were not read line by line.
- NetMonster Core 1.4.0 bytecode (`javap` on the cached AAR): `CellInfoMapper` gives the
  timestamp in ms (`getTimestampMillis` on API 30+, `getTimeStamp / 1e6` below), maps
  SECONDARY_SERVING to `SecondaryConnection(false)` with no guessing, and divides LTE
  RSSNR by 10 when it is above 30.
- `SystemRecorderClock.elapsedMs` is `SystemClock.elapsedRealtime`, the same base as the
  cell and signal timestamps.

Not checked: any real device or emulator, the Android 10/11 listener path at run time,
and the platform's permission rule for DisplayInfoListener on Android 12+ (from memory
it needs no READ_PHONE_STATE for apps targeting 12+; I did not confirm it against
source here).

## Blocker

1. **Listener signal values have no age limit and no age marker.**
   `RadioReadingBuilder.kt:132-158` (`lteGroup`, `nrGroup`, `choose`), `:69`.
   `choose` returns the listener group whenever the cell group is missing or empty,
   whatever `measuredAtMs` is. `cell_info_age_ms` is only the LTE primary's age.
   Failure cases, all with the screen off, when Android slows or stops signal reports
   (the report says so itself in decision 2):
   - 5G NSA on a phone that lists no NR secondary cell (common): `rat` is NR from the
     display override, `nr_ss_rsrp/rsrq/sinr` come from the listener and can be minutes
     old, while `cell_info_age_ms` shows the fresh LTE cell. The sample looks fresh.
   - Cell list empty (location switched off, modem errors after a reset, vendor lists
     no registered cell): `rsrp/rsrq/sinr` come from the old listener value with no
     `cell_info_age_ms` at all.
   Fix: give the listener group a maximum age (for example 2 ticks, 10 s, as a config
   value) and drop it when older. Add tests for both cases. If the device check shows
   the listener is the only NR source with the screen off, add a field for its age
   instead of sending it unmarked.

## Should-fix

2. **Cell values stay usable for 1 hour.** `RadioReadingBuilder.kt:32`, `CellInfoPacer.kt:111`.
   A failed request keeps the last set, and the builder uses it until the schema's age
   bound. In a tunnel with modem errors the sample carries `in_service: false`,
   `rat: NONE` and the `rsrp`, `pci`, `band` of the cell from before the tunnel. The age
   is honest, but every consumer must filter on it. Fix: use a short cap for the set
   (for example 30 s), and send no signal values when `in_service` is false.

3. **A cell set without timestamps never expires.** `RadioReadingBuilder.kt:32, 103-106`.
   `ageOf` returns null, `?: true` keeps the set, and `CellSet.receivedAtMs` is never
   read. Fix: fall back to `receivedAtMs` for the bound. The same value can also catch a
   vendor timestamp on another clock: a future timestamp is now coerced to age 0, which
   reads as fresh.

4. **One refused listener loses all four, silently and for the whole ride.**
   `TelephonyListenerRegistration.kt:31-41`, `AndroidTelephonyPort.kt:90-99`,
   `TelephonyRadioSampler.kt:80-85`. All listeners share one `TelephonyCallback`. If any
   vendor or Android version refuses one event, `registerTelephonyCallback` throws,
   `listen` swallows it and returns a no-op, and `boundSubId` is set so it is never
   tried again. The ride then has `data_state: unknown` and cell-only values. Nothing is
   logged, so device check 8 (grep logcat) cannot see it. Fix: register DisplayInfo on
   its own callback as the legacy path does, log and count refusals, expose the count
   beside `cellRequestStats`, and retry on a later tick.

5. **Default data SIM is not always the SIM carrying data.** `AndroidTelephonyPort.kt:42-45`.
   With automatic data switching on dual SIM phones, data moves to the other SIM while
   the default stays. Radio values and `operator_mccmnc` then describe one SIM and the
   probe results the other. Fix: on API 30+ prefer
   `SubscriptionManager.getActiveDataSubscriptionId()` (no permission) when valid, else
   the default. This changes the plan's wording, so record it as a decision.

6. **LTE SINR units differ between the two sources.** `PlatformTelephonyMapper.kt:107`.
   NetMonster divides RSSNR by 10 when above 30 (some modems report tenths of dB). The
   listener path passes it raw. A raw 35 (3.5 dB) is sent as 35 dB; 150 is dropped by
   the bounds; negative tenths from -23 to -1 pass as whole dB. Fix: apply the same rule
   in `signal()`, and state the unit rule in one place.

7. **Timeout budget is thin, and a timeout discards the whole radio reading.**
   `CellInfoPacer.kt:10`, `TelephonyRadioSampler.kt:51-62, 69`, `RecordingSession.kt:85`.
   The tick waits up to 1.5 s for cells, then makes about eight binder calls
   (`createForSubscriptionId`, operator, name, SIM operator, roaming, modem count,
   `getSimState` per slot) inside a 2 s limit. With the screen off and a slow modem every
   tick waits the full 1.5 s. When the 2 s limit hits, the listener values that were
   ready are lost too. Fix: cache the identity for some seconds (it changes rarely), and
   lower `cellWaitMs` to about 1 s. Measure in S2.

## Notes

8. `RadioReadingBuilder.kt:109-112`: with two primaries (some vendors mark the NR leg of
   NSA as registered) the first LTE or NR entry wins by list order. If NR is first, the
   sample has NR identity fields, no LTE values, and looks like SA. Prefer the primary
   whose technology matches the data registration. A second NR primary is also ignored
   as the NR source (`:35-36` takes only secondaries).

9. `RadioReadingBuilder.kt:55-56` and decision 19: the NR_NSA display override follows
   the carrier's icon policy and can show while no NR leg is connected. `rat: NR` from
   the override alone can overstate 5G. Compare against NR cell presence in S2.

10. `AndroidTelephonyPort.kt:69`: `onCellInfo(cellInfo: MutableList<CellInfo>)` is
    non-null in Kotlin. Some Android 10 and 11 phones have been reported to pass null
    (from memory, not confirmed here); the parameter check then throws on the binder
    thread, no answer arrives, and the pacer waits 10 s. Declare it nullable and treat
    null as failed.

11. `RadioReadingBuilder.kt:92-93`: an empty cell list (location off) gives
    `neighbour_count: 0`, which reads as "no neighbours" instead of unknown. Omit it
    when the set has no cells.

12. `PlatformTelephonyMapper.kt:113-115`: `legacyRssi` covers GSM only; the comment in
    `RadioSnapshots.kt` says GSM or WCDMA. 2G and 3G are shut down in Israel, so low
    priority.

13. Correct as built, checked: `createForSubscriptionId` on the data SIM and the request
    sent through that manager; no READ_PHONE_STATE call and no CellInfoListener;
    `CellInfo.UNAVAILABLE` mapped to null and out-of-bounds values dropped, not clamped;
    LTE and NR fields kept apart; direct executor for the cell callback with a locked,
    non-throwing handler; pacer generation and sequence guards; unregister in `stop`
    under `NonCancellable`, with late callbacks made no-ops by the generation sink. The
    NetMonster workaround (own `requestCellInfoUpdate`, NetMonster's mapper only) is
    sound; it also skips NetMonster's postprocessors, which plan section 12 already
    lists as a device risk.

## Re-check (fix round, merge b70c22d)

Read `git diff b70c22d^1 b70c22d -- android docs/DECISIONS.md`, main sources in full,
tests by name only. Gradle was not run in this re-check (memory), so the new tests are
not confirmed by me.

| Finding | Status | Evidence |
|---|---|---|
| Blocker 1, listener age | fixed | `RadioReadingBuilder.kt:59` drops listener signal older than `maxSignalAgeMs` (10 s); `:90, :117` make `cell_info_age_ms` the oldest stamp behind the values sent. Decision 21 |
| 2, 1 h cell set, values out of service | fixed | `:46` cap `maxCellSetAgeMs` (30 s); `:54-59` no cell or signal values when not in service |
| 3, set without timestamps | fixed | `stampOf` (`:131-132`) falls back to `receivedAtMs`, also for a timestamp later than arrival |
| 4, one refusal loses all listeners | fixed | one callback per kind (`ListenerRegistration.each`), `Log.w` per refusal, `listenerRefusals` and `refusedListeners`, retry every `listenerRetryMs` |
| 5, data SIM | fixed | `getActiveDataSubscriptionId` on API 30+, else default. Decision 20 |
| 6, LTE SINR units | fixed | `LteSinrUnit.toDb` on the listener path; negative tenths remain a documented limit on both paths |

New blockers from the fix: none found.

Notes for S2, not blockers:

- The signal listener fires only on change. With a steady signal its timestamp passes
  10 s and the value is dropped, screen on included. Where the listener is the only NR
  source (NSA with no NR cell in the list), `nr_ss_*` will often be absent. That is a
  loss, not a wrong value. Measure how often in S2 before changing the limit.
- On Android 11 the display listener is refused by design, so the retry logs a warning
  and raises `listenerRefusals` once a minute for the whole ride. Read the counter per
  kind (`refusedListeners`), not as a total.
- Should-fix 7 (timeout budget) and the notes were not part of this re-check, except
  note 11 (`neighbour_count` on an empty list), which is fixed at `:114`.
