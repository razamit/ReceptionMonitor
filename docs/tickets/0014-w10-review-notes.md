# 0014: W10 review notes left open, and device checks for the fix round

Status: open. For W10 S2 and a later small fix.

## Items
1. Two primaries (review note 8). Some vendors mark the NR leg of NSA as registered. The
   builder takes the first LTE or NR primary by list order; with NR first the sample has
   NR identity, no LTE values, and looks like SA. Scope: prefer the primary whose
   technology matches the data registration (`ServiceSnapshot.dataRat`), and accept a
   second NR primary as the NR source. Needs a device or vendor sample to confirm the
   shape first.
2. NR display override alone (review note 9). NR_NSA follows the carrier's icon policy
   and can show with no NR leg connected, so `rat: NR` from the override alone can
   overstate 5G. Compare against NR cell presence in W10 S2 on Cellcom.
3. Null cell list (review note 10). Some Android 10 and 11 builds are reported (not
   confirmed) to pass null to `CellInfoCallback.onCellInfo`. Kotlin cannot declare the
   override's parameter nullable (the platform marks it @NonNull, the compiler refuses
   the override), so the generated parameter check would throw on the binder thread and
   the pacer would wait 10 s for a lost answer. Scope: a tiny Java subclass of
   CellInfoCallback that forwards null as a failure, if S2 or a crash report shows it.
4. Age limits of the fix round (`RadioSamplerConfig.maxSignalAgeMs` 10 s,
   `maxCellSetAgeMs` 30 s) are first guesses. W10 S2: note how often values are dropped
   with the screen off (ticks with `rat` but no `rsrp`), and tune.
5. LTE SINR from the listener: on Robolectric SDK 36 the framework itself turns an
   RSSNR of 150 into UNAVAILABLE (its range is -20 to 30), so the tenths rule
   (`LteSinrUnit`) matters only on older Android versions or vendor builds. Negative
   tenths stay ambiguous on both paths.

## Added by the W10 re-check (2026-12-22)
- The 10 s listener age limit will often drop `nr_ss_*` on a steady signal when the
  listener is the only NR source, because SignalStrength callbacks fire on change only.
  This loses data rather than sending wrong data. Check on the device during S2: if
  common, refresh by polling `TelephonyManager.getSignalStrength()` each tick and use
  its timestamp instead of the callback time.
- On Android 11 the display listener retry logs a refusal every minute; rate-limit it.
