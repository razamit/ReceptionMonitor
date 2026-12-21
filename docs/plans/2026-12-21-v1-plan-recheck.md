# Re-check of the v1 plan fix

Date: 2026-12-21. Reviewer: fresh helper (Fable 5.2, high), not the plan's author.
Read: the plan check, the plan diff `cccc43c..25fb9eb`, the sample table, decisions 15
to 17 (settled, not findings). The F7 formula and the free plan table were recomputed
and are right. Nothing was looked up online.

Result: 5 blockers resolved, 1 partly resolved, no new blocker. No fix round is needed.

## Blockers

| # | Verdict | Why |
|---|---|---|
| B1 | Resolved | F5 and F6 keep station-to-station legs only and C3 enforces that on the server, so no ride ends between stations. The car case that is left is stated and carried as item 11 |
| B2 | Resolved | Weekly batches, 7 to 14 days after upload, every file written in one run. The nightly job publishes nothing |
| B3 | Resolved | A public ride carries route, pair, period, day part, network group, platform, trust and sizes only. Device and build fields sit in `field_stats`, `asn` is grouped, and "cannot be linked" became "What stays linkable" |
| B4 | Resolved | Budgets charged at chunk 0, /64 keys, 24 hour housekeeping, a two step breaker, a reserved attested share. One full day adds 60 MB against a 75 MB gap |
| B5 | Resolved | Section 5 has a state spec, and W30 gives one model for call sequences, interleavings, limits, publication and the client queue. All six untested paths are coverage targets |
| B6 | Partly resolved | Notice points, age, wording and `disclosure.json` are in. Consent item 4 still promises more than F5 and F6 deliver (note 1). One sentence fixes it |

## New blockers

None.

## Should-fix (notes only)

1. **Consent item 4 (W31 brief).** "Everything inside the stations where you board and
   get off" stays on the phone. That is false at a transfer with a wait under 10 min,
   where the stop stays in the ride, and when a car or bus carries the rider on inside
   the corridor to another station, which section 4 admits. Say "the first and last
   station of each published ride" and name the car case. Say "date and hour".
2. **F7 and an early Stop (W04 brief, check on W14).** If the recording ends before the
   profile reaches the station, F7 does not apply and F6 clips at the station before.
   For Jerusalem that is Ben Gurion Airport, roughly 40 km back (not verified), not the
   16.6 km of item 8. It happens when v is measured low before the tunnel and the rider
   presses Stop on arrival: at 33 m/s the profile over 16.6 km lasts 536 s, while a
   train that reaches 44 m/s arrives after about 420 s. A Start just before departure
   from Navon fails the same way. Fit the profile to the recording end when the implied
   speed is plausible.
3. **Non-interference test (W04 brief).** As written it cannot pass. Dropped ticks
   decide the result: the last tick in the first zone, the first tick in the last zone,
   a 10 min stop, a later reversal, a car reaching another zone. Define which
   replacements are allowed.
4. **Public job logs (W24 brief).** The repo is public, so GitHub Actions run logs are
   public. The nightly job must print no ride ID and no daily count, and the nightly
   report needs a private channel. Otherwise the upload day is public again (B2).
5. **Month rule (W24, W30).** "Calendar month of its receipt" depends on the arrival
   day. In a week that spans two months the byte-identical shuffle property fails, and
   the release a ride appears in shows on which side of the 1st it arrived. Take the
   month from the batch week.
6. **`field_stats` medians (W24).** Counts are rounded, medians are not. An exact median
   is one ride's own value; looking it up in the dump gives that ride's model. Round
   the medians.
7. **`asn_group` and test bytes (W01, W08).** `asn_group` must be no finer than
   `network_group`, or a virtual operator with its own ASN shows the SIM operator beside
   a ride. Test bytes per ride show the budget profile, which is aggregate only
   elsewhere.
8. **Unattested share (W07, W30).** Rows are charged by the declared `sample_count`.
   About a dozen chunk 0 calls declaring 3,600 samples, from four or five addresses,
   use up the unattested 40,000 rows for a day. Until W28 that delays every upload.
   The archive byte budget cannot be checked at chunk 0, where the size is unknown.
9. **App Attest (W28 plan).** An attested key is a per-install identifier. If the
   server stores it, "no device ID" (decision 5, consent item 3) is no longer true.
10. **Thresholds while testing (W24).** With the 20 ride batch minimum, the first field
    rides reach the site only once 20 rides exist. Lower it on a test project only.
11. **"What stays linkable".** "A few trains on up to seven days" is too strong if
    actual running times are public: the delays in a ride's offsets can then pick the
    day (not verified).
12. **Small.** The "no trace in any file" property must except the tombstone list.
    Say what withdrawing consent does to queued rides.

## Not checked

The plan outside the diff, geometry figures (distances beyond the plan's own are from
memory), and provider behaviour online.
