# W18 review: iOS recorder core

Reviewed: `git diff fdce3f0^1 fdce3f0 -- ios` (58 files). Standard review, read only.

Tests run here: the brief's Docker command, Swift 6.4. Result: 29 tests in 7 suites and
28 tests in 5 suites passed, no compiler warnings or errors.

Not checked: nothing under `#if os(iOS)` and nothing in `ios/App` was compiled (no
Xcode). The findings on those files come from reading only. ThreadSanitizer was not
rerun.

Verdict: 0 blockers, 6 should-fix, 9 notes. The package can stand as the base for W19
and W20. The Apple files read as correct Swift 6; I found no certain compile error.

Paths below are relative to `ios/`. `Core/` stands for
`ReceptionCore/Sources/ReceptionRecorder/`, `App/` for `App/ReceptionMonitor/`.

## Should-fix

1. **Deleting the running recording.** `App/Views/RidesView.swift:17`,
   `App/ViewModels/RidesViewModel.swift:18`, `Core/Store/FileRideStore.swift:74`.
   The list shows the recording in progress and its swipe action calls `discard`. The
   folder is removed, the next append throws `unknownRecording`, the ride ends as
   `storage_error` and finish fails. The rider loses the ride with no message.
   Fix: `discard` throws for a recording in state `recording` unless the manager asks
   (a `force` flag), and the row hides the swipe action for that state.

2. **Launch housekeeping can close a recording that just started.**
   `App/Coordinators/AppCoordinator.swift:43`, `Core/Store/FileRideStore.swift:111`.
   `recoverInterrupted` skips a recording only when it has an open handle, and the
   handle opens at the first append. If `launch()` runs between `create` and tick 0
   (a tap on Start right after launch, or `.task` running again when the scene
   reconnects), the new recording is marked `interrupted`, the append throws
   `notRecording` and the ride is discarded. Fix: open the handle inside `create`, or
   keep a set of active IDs in the store. Also keep Start disabled until housekeeping
   is done.

3. **Folders without a readable `meta.json` are never purged.**
   `Core/Store/FileRideStore.swift:85` and `:129`. `list()` skips them, so `purge`
   never sees them. A `ticks.jsonl` with raw locations next to a damaged or future
   format meta stays past the 7 days the privacy notice promises. Fix: in `purge`,
   walk the folder names and remove any folder whose meta cannot be read and whose
   modification date is older than the cutoff (the manifest already declares C617.1).
   Same place: one failing `discard` aborts the rest of the purge; continue instead.

4. **A full 5 hour recording stores 3,601 ticks.**
   `Core/Recording/RecordingManager.swift:151` to `:171`. The tick at index 3,600
   (elapsed 18,000 s) is appended before the end rule fires. The server limit is 3,600
   samples a ride (`params.json` `max_samples_per_ride`, validator line 21). One leg
   rarely lasts 5 hours, but the limit is exact. Fix: test `maxDuration` before taking
   the tick, or have W19 cap a leg at 3,600. Android's `StopPolicy.kt:19` should get
   the same check.

5. **F1-only end rule (sign-off item).** `Core/Recording/RecordingEndPolicy.swift:10`,
   `App/Coordinators/AppCoordinator.swift:29`. Acceptable for W18, not for a release.
   A rider who forgets Stop and walks outdoors keeps getting fixes under 50 m, so the
   15 minute rule never fires and the session runs to the 5 hour cap with the location
   indicator on. That is the Play and App Store "ends with the use case" point (RR 2)
   and a battery cost. The coordinator builds the manager with no judge. Fix: file a
   ticket that W19 is not done until `AppCoordinator` passes the corridor judge, with
   a test that an off-track walk ends the ride after 15 minutes.

6. **Protection class set on folders only.** `Core/Store/StorageProtection.swift:22`,
   `Core/Store/FileRideStore.swift:48` and `:167`. The files rely on inheriting the
   folder's class, and `.atomic` writes create the temporary file elsewhere. If the app
   later gets the Data Protection entitlement at "complete", writes while locked fail
   and every background ride ends as `storage_error`. Fix: pass
   `.completeFileProtectionUntilFirstUserAuthentication` in `writeMeta` and the
   protection attribute in `createFile`. Verify on a locked phone (already an open
   item).

## Sign-off: low battery rule

7. **Note, recommend approving.** `Core/Recording/RecordingEndPolicy.swift:34`. Ending
   under 10 percent only when not charging matches Android (`StopPolicy.kt:21`), so
   both platforms behave alike, and stopping a phone on a charger has no benefit.
   Record it as a decision and change the plan sentence in section 3. Two details:
   iOS 17 reports the level in 5 percent steps, so the stop comes at a real level of
   about 7 percent; a phone that drains while on a weak charger records until it
   dies, and the ride then comes back as `interrupted` with its ticks intact.

## Notes

8. `Core/Apple/CoreLocationSource.swift:26`: `override init()` on a `@MainActor`
   `NSObject` subclass, the `nonisolated` delegate methods with
   `MainActor.assumeIsolated`, and the main actor witnesses for the async protocol
   methods all look valid in Swift 6. The background setup is right for When In Use:
   `UIBackgroundModes` has `location`, the session and
   `allowsBackgroundLocationUpdates` are set while in the foreground.
   `showsBackgroundLocationIndicator` only matters with Always permission; harmless.

9. `Core/Apple/CoreLocationSource.swift:73`: `didFailWithError` ignores
   `CLError.denied`. If the rider revokes permission mid ride, the recording runs on
   with no fixes for 15 or 30 minutes. Stop the ride when authorization is lost.

10. `App/ViewModels/RecordingViewModel.swift:28`: with approximate location only, Start
    stays enabled, no fix passes F1 and the ride dies after 30 minutes. Disable Start
    or warn at Start. `hasPreciseLocation` is also not observable, so the hint does not
    refresh until something else redraws the view.

11. `ReceptionCore/Sources/ReceptionModel/Raw/RadioMapping.swift:11`: the 13
    CoreTelephony strings match Apple's constant values from memory. Add an iOS only
    test on the Mac that compares them with the `CTRadioAccessTechnology*` constants.
    `NRNSA` maps to `NR`, which fits the site's "5G including NSA" class.

12. `Core/Apple/CoreTelephonyRadioReader.swift:42`: `in_service` is "any technology
    string". CoreTelephony can keep the last value for a while after signal loss, so
    `no_service` dropouts on iPhone may be under-counted. Already listed for the device
    check; the site should not compare `no_service` across platforms until then.

13. `Core/Clock/RecorderClock.swift:38`: `Task.sleep(nanoseconds:)` does not count
    time while the device sleeps. The grid logic corrects this through `missedTicks`,
    so it is safe. `Task.sleep(until:clock: .continuous)` would be closer to intent.

14. `App/PrivacyInfo.xcprivacy`: keys and reason codes (CA92.1, C617.1, 35F9.1) are
    valid. No code uses UserDefaults or file timestamps yet; W22 should trim or
    confirm. `Info.plist` keys are valid. `telephony` and `gps` in
    `UIRequiredDeviceCapabilities` are fine for an iPhone only app.

15. `project.yml`: parses and the structure is right. It has no `DEVELOPMENT_TEAM`, no
    asset catalog and no app icon, so a device build needs the team set first. Needs
    Xcode 16 or later (`App` is main actor isolated there, which `@State private var
    coordinator = AppCoordinator()` relies on).
    `AppCoordinator.swift:36` reads `store` before the other properties are set; a
    local constant avoids any doubt.

16. Small: `App/ViewModels/RidesViewModel.swift` reloads only at launch and on pull to
    refresh, so a finished ride does not appear by itself. A ride that ends by rule in
    the background gives the rider no notice (W22). `recoverInterrupted` keeps
    recordings with zero ticks; `RecordingManager` discards those, so recovery should
    too.

## What held up

Actor design (one task per recording, stop cancels and awaits, concurrent stops share a
result), the fixed tick grid with missed counts and no burst, fix age on the monotonic
clock, append with flush per tick and tolerance for a cut last line, and atomic meta
writes. I found no data race by reading, and the stress tests pass.
