# W17a review: Android field-test build

Reviewer: Fable 5.2, standard review, read only. Scope: `git diff 73ad1d4^1 73ad1d4 -- android docs/field`,
brief, report, consent text. Date 2026-12-22.

Verdict: no blocker found by reading. 9 should-fix, 7 notes. Items 1 to 3 are the ones
that can cost the owner tomorrow's ride or its data; 1 and 2 can be handled in the guide
alone if there is no time for code.

Not checked: nothing was run (no Gradle, no device). UI, RTL, permission dialogs and
the share sheet were judged from code only. Not confirmed: that `app-debug.apk` (built
34 s after the merge commit) comes from the merged tree. No release APK is on disk, so
"release has no export" rests on the source layout and the report's tests. The debug
APK does contain the consent and privacy assets, `phone_bundle.json` and `params.json`.

Paths below are under `android/app/src/main/java/com/rzailabs/receptionmonitor/` unless
they start with another folder.

## Should-fix

1. **A silent auto-end can cut the ride, and the guide does not prepare for it.**
   `core-recorder/.../session/StopPolicy.kt:32-36`, guide line 97.
   Failure: 15 minutes with no fix that is at most 50 m accurate, at most 5 s old and
   inside the corridor ends the recording (`no_fix_after_fix`); 30 minutes from Start
   does the same. Weak GPS inside the carriage, battery saver switching location off
   with the screen off, a wrong corridor near the route, or a train held in the long
   Jerusalem tunnels all trigger it. None of these is known before the first ride.
   Fix: in the guide, say to glance at the Ride tab every 10 minutes and tap Start again
   if it shows idle, to turn battery saver off, set the app's battery use to
   Unrestricted, and sit by a window. Better for a debug build: relax or disable the two
   no-fix rules so raw data is always collected.

2. **System location off looks like "waiting for GPS".**
   `core-recorder/.../location/GpsLocationSource.kt:38`, `ui/screens/StatusScreen.kt` LocationCard.
   Failure: with the phone's Location switch off, the GPS provider gives nothing, the
   screen shows "waiting" for 30 minutes and the ride ends with no fix at all.
   Fix: check `LocationManagerCompat.isLocationEnabled` at Start and show a line; add
   "Location on" to the guide.

3. **An exception in export crashes the process, and with it a running recording.**
   `ui/MainActivity.kt:116-117`.
   Failure: `exportAndShare` runs in `lifecycleScope.launch` with no catch. An
   IOException or a FileProvider `IllegalArgumentException` kills the app. If the owner
   exports the outbound ride while the return ride records, that recording is cut.
   Fix: wrap in try/catch, show the `export_failed` toast, log the exception.

4. **The raw export depends on the filter and the geometry.**
   `src/debug/.../export/DebugRideExporter.kt:40-41`.
   Failure: when the bundle fails to load, or the recording is not `Done`, `writeZip`
   returns null and the raw ticks cannot leave the phone. The case where the filter is
   broken is exactly when the raw ticks are needed. Not expected tomorrow (the bundle is
   in the APK), so not a blocker.
   Fix: always write `recording.json` and `raw_ticks.jsonl`; add the filter files when
   the filter ran.

5. **The export lacks the filter's per-tick trace.**
   `src/debug/.../export/ExportZipWriter.kt:35`, `rides/RideFilterRunner.kt:45`.
   Failure: `filter_result.json` has legs and kept samples only. Why a given tick was
   dropped (class, F1 verdict, runs) must be recomputed offline. `PrivacyFilter.filterTraced`
   already returns it.
   Fix: write `filter_trace.json` from `FilterTrace`; add `started_elapsed_ms`, SDK
   level and `RecordingParams` to `recording.json`. Raw ticks with radio, network,
   probe, throughput and device readings are all present.

6. **Last latency and throughput vanish after the screen was off.**
   `ui/RecorderViewModel.kt:68-70`.
   Failure: `stateIn(WhileSubscribed(5_000))` cancels the `scan` 5 s after the screen
   locks. On unlock the accumulator starts empty, so both lines show "-" until the next
   test lands, which for throughput can be minutes. On the train the owner unlocks to
   check exactly these.
   Fix: `SharingStarted.Eagerly` (or `Lazily`), or keep the remembered values in the
   recorder status.

7. **The corridor line judges a stale fix.**
   `ui/RecorderViewModel.kt:107`.
   Failure: in a tunnel the GPS line says "no usable fix" while the line below stays
   green "on the rail corridor", because `lastFix` is judged without its age.
   Fix: return `NO_FIX` (or a "last known" text) when `status.gps != GpsState.FIX`.

8. **A dismissed permission dialog is treated as "don't ask again".**
   `permissions/PermissionPlanner.kt:43-45`, `permissions/StartRideCoordinator.kt:40`.
   Failure: on Android 11+ closing the system dialog with back or a tap outside is not a
   denial, yet `locationAsked` is true and the rationale flag is false, so the next
   Start says "Android will not ask again" and sends the owner to settings. The same
   happens after a "Only this time" grant expires. The settings route still works, so
   the ride is not lost. Also, after choosing Approximate the app shows the red line and
   waits for another Start tap; the guide (line 31) says it asks again by itself.
   Fix: launch the request anyway and treat a result that returns within about 300 ms
   as blocked; call `advance()` from the callback when coarse was granted; correct the
   guide sentence. The Approximate to Precise upgrade path depends on the rationale flag
   and needs one check on a real phone.

9. **All of `docs/store` ships inside the APK.**
   `android/app/build.gradle.kts:52`.
   Failure: the debug APK holds the review notes, console checklist, data safety and
   privacy label drafts, Play declarations, listing drafts, README, `coverage.json` and
   two Python scripts. The consent and privacy files keep their raw `REVIEW` and
   `TO CONFIRM` comments (stripped on screen only). Nothing secret, the repo is public, but none of it belongs in a
   store build, and anything added to `docs/store` later ships too.
   Fix: a `Sync` task that copies only `consent/*.md` and `privacy/*.md` into generated
   assets. Needed before a release build, not for tomorrow.

## Notes

10. Guide gaps (`docs/field/2026-12-22-android-field-test.md`): line 3 still names the
    branch, now merged. Button names are given in English while the phone will likely
    show Hebrew ("התחלת נסיעה", "ייצוא (דיבאג)"). Missing: export before uninstalling or
    installing a build signed on another machine (different debug key forces an
    uninstall, and `allowBackup=false` means the rides are gone); do not swipe the app
    away on phones that kill services; a ride must be stopped before it can be exported.
    The guide's thresholds match `RecordingParams`.

11. RTL (`res/values/strings.xml:46-48`): the three GPS lines start with Latin "GPS", so
    Compose's content-based direction lays the Hebrew sentence out left to right. Start
    them with a Hebrew word or U+200F. Not seen on a screen.

12. Elapsed time and fix age refresh once per tick (5 s). Fine for checking values.

13. Share intent (`DebugRideExporter.kt:29-34`): the grant flag reaches the target
    through the platform's EXTRA_STREAM migration, which works in practice; setting
    `clipData` makes it explicit. Line 53 deletes the previous zip on each export.

14. `ui/RideListViewModel.kt:58`: if summarising throws (store errors only), the row
    shows "filter running" forever and the filter re-runs on every list emission.

15. `permissions/StartRideCoordinator.kt:29`: `prompt` is lost on rotation.
    `ui/screens/AppRoot.kt`: no `BackHandler` on the policy page.

16. Consent gate: enforced in the activity, `RecorderLauncher.start` and
    `RecorderService.handleStart`; both language files carry version 1 and a checkbox
    line; a missing or mismatched text fails closed. Withdraw stops the service. No
    defect found. Release side: `BuildTools` returns null in `src/release`, the
    provider is in the debug manifest only. Only the unused strings `export_debug` and
    `export_failed` and the `RideExporter` interface remain in release, which is harmless.
