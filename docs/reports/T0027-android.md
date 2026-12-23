# T0027 on Android: a radio that was not read is not "no service"

Ticket 0027, decision 27, the rules in `T0027.md`, "For the apps". Branch `w0027-android`
from c9071c2.

Status: S1 (ticket 0027) and S2 (finding R1 of `docs/reviews/W12-recheck.md`, a failed
`commit()` when the rider withdraws consent) are done. S2 has not had its review yet.

# S1: ticket 0027

## Behaviour now

| What the phone has | Before | Now |
|---|---|---|
| Sampler gave nothing (timeout, error) | `NONE`, `false`, `unknown`, `none` went out: a false dropout | No radio field goes out |
| No service state, no serving cell, data not connected | `in_service: false` | No radio field |
| In service (reported or proven), no network type found | `NONE` with `in_service: true`, with details | No radio field |
| Service state says no service | `NONE`, `false`, real `data_state` and `transport` | The same |
| Radio not read, operator known | The operator was lost with the reading | The operator stays in the tick |

The last row is not in the rules. More ticks count as not read now. Without this, a phone
that refuses the service listener could lose the operator on a whole ride, and the header
builder refuses a ride without an operator. If the identity read itself fails, the whole
sample is still null, as before.

## The path, step by step

| Step | "Not read" | "No service" |
|---|---|---|
| `RadioReadingBuilder.build` | null | reading with `NONE`, `inService` false |
| `RadioSample`, stored tick (`TickReadings.radio`) | null | the reading |
| Room, `ticks.readings_json` | no `radio` key | `radio` with `inService` false |
| Privacy filter (`KeptSample.readings`) | passed on unchanged | the same |
| `Sample`, chunk JSON | no radio field | the group of four |
| Status screen | a dash in every radio row | `NONE` and No |
| Debug export, `raw_ticks.jsonl` and `upload/ride_N.json` | no `radio`; no radio field | `radio`; the group |

No Room schema change and no migration: the readings are one JSON column, and `radio` could
already be absent there.

## Changes per file

Paths as shortened in `T0027.md`.

- `recorder/radio/RadioReadingBuilder.kt`: null without a service state and without proof
  (serving cell that is not too old, or data connected); null in service without a type.
  `NONE` from a listener is not a type. Comment rewritten.
- `recorder/radio/TelephonyRadioSampler.kt`, `recorder/readings/ReadingSources.kt`:
  `RadioSample.radio` is optional, and the network identity stays without it.
- `model/RawTick.kt`: `RadioReading.NOT_READ` removed.
- `model/Sample.kt`: the four fields are optional.
- `model/SampleAssembler.kt`: every radio field comes from the one optional reading. A stored
  reading with `NONE` while in service, from a build before this ticket, counts as not read.
- `app/src/debug/.../UploadPreviewBuilder.kt`, `ExportZipWriter.kt`: the note, its count and
  the README text of the export.

Tests: the three that asserted the old behaviour were turned (`ModelOutputTest`,
`ChunkBuilderTest`, `DebugExportTest`). `TelephonyRadioSamplerTest` follows the optional
reading. New: every Android row of the case table in `RadioReadingBuilderTest`; in the 3000
random readings of `SampleSchemaTest`, `NONE` exactly when out of service and `false` exactly
when the platform reported it; the identity without a reading; Room; the screen values; tests
and device values in an unread sample; a chunk with served, lost and unread samples; a ride
that was never read.

## Checks of S1

In `android/`, after `. ~/tools/env.sh`, each under `flock /tmp/rm-heavy.lock`, with
`--no-daemon --max-workers=2`.

| Command | Result |
|---|---|
| The new and turned tests on the old code, by class | 13 failed as expected: core-model 5 of 23 (both fixture tests among them), core-recorder 4 of 77, core-upload 3 of 9, app 1 of 11 |
| `./gradlew --continue :core-model:test :core-privacy:test testDebugUnitTest` | BUILD SUCCESSFUL, 0 failed in all modules, counts below |

| Module | Tests | Skipped |
|---|---|---|
| core-model | 23, `FixtureRoundTripTest` among them | 0 |
| core-privacy | 9 | 1 |
| core-nettest | 71 | 3 |
| core-recorder | 118 | 0 |
| core-upload | 76 | 2 |
| app | 67 | 0 |

Not run: release unit tests, `assembleDebug`, `assembleRelease`, the test against a local
stack (`LocalStackE2eTest`, skipped).

## Open

- Recordings the field build made before this change: a stored `NONE`, `false` that was only
  inferred looks the same as a reported one, so it cannot be repaired. By reading the code
  they are not sent: `UploadCoordinator.eligible` takes only recordings that started after the
  upload switch went on, and the field build had no uploads. The debug export still shows
  them as no service.
- Android 10 only: `PlatformTelephonyMapper.service` can read just the voice registration
  there. A phone with data and no voice registration would report no service with
  `data_state: connected`. That is as before and follows the table, but it would be a false
  dropout. Not changed.
- `transport` is `none` when the system call fails, as `T0027.md` notes. Not changed.

## What a device still has to show

- Whether the service state arrives before the first tick. If not, the first samples of a
  recording have no radio fields unless a serving cell is in the reading.
- How often a phone is in service with no type found (a VoWiFi call, a handover, a network
  type Android gives as unknown). Those ticks are now unknown.
- A tunnel: `in_service` false for the real loss, and the group back after it.
- Airplane mode: Android reports it as no service, so it counts as a dropout.

# S2: a withdrawal that is not on the disk (finding R1)

## Behaviour now

A withdrawal is two writes: the upload note (switch off, withdrawal pending), then the
consent file. Before, the result of both was dropped, so on a full disk the app looked done
and the next process had the old state.

| | When either write fails |
|---|---|
| Screen | Stays on Settings, with a dialog that says it was not saved and to try again. The consent screen does not show |
| Consent | Still shows as given, since that is what the next process reads |
| Uploads | Closed for the rest of this process, until a withdrawal is saved. The switch shows off. Switching it on does nothing but show the dialog again |
| Rides not fully uploaded | Dropped all the same, as far as the disk allows, with a delete call for a partly sent one. The request in flight is cancelled with them |
| Running recording | Stops, and is never queued |
| Retry | The background run tries to write "uploads off" again until it works. Only the rider's second tap withdraws the consent itself |

## The accepted limit

When neither the preferences nor the database can be written and the process then ends, the
phone comes back with the old state: consent given, uploads on, rides queued. The conductor
accepted this because the rider is told, uploads stay closed while the process lives, and
nothing looks done. The preferences file is not deleted as a fallback.
`theAppClosedWhileTheDiskIsStillFullComesBackWithTheOldState` pins it.

## Text for the owner's look review

String `withdraw_not_saved`, in a dialog with one OK button, like the one for a failed delete.

- Hebrew: ביטול ההסכמה לא נשמר, ולכן ההסכמה שלכם עדיין בתוקף. נסו שוב. אם זה קורה שוב, ייתכן שהאחסון בטלפון מלא וצריך לפנות מקום. בינתיים לא מתחילה אף העלאה חדשה, אבל אם האפליקציה תיסגר לפני שהביטול נשמר, ההעלאות עלולות להתחדש.
- English: Your withdrawal was not saved, so your consent still stands. Please try again. If this happens again, the phone may be out of storage and need some space freed. For now no new upload starts, but if the app closes before the withdrawal is saved, uploads may start again.

## Changes per file

Under `android/app/src/main/java/com/rzailabs/receptionmonitor/`.

- `PrefsWrites.kt` (new): `commitOrThrow()`.
- `upload/UploadSettings.kt`: the note and its removal throw when not written. A removal that
  fails puts the note back in memory, so the worker tries again. `markWithdrawn` switches off
  before it writes.
- `consent/ConsentManager.kt`: `withdrawalUnsaved` and `maySend()`. `accept()` ignores a failed
  write: the next process asks again.
- `AppContainer.kt`: the upload gate asks `maySend()`. The rides are dropped also when a write
  failed. A second tap after a saved withdrawal does nothing.
- `consent/ConsentViewModel.kt`, `ui/MainActivity.kt`, `ui/screens/SettingsScreen.kt`: the
  dialog, and the switch that stays off. The recorder is stopped either way.

## Where this left the proposed design

- `setAcceptedVersion` throws for every failed write, not only for a withdrawal. `accept()`
  catches it in one place, with the reason.
- The gate has a flag of its own, `withdrawalUnsaved`. In the proposal the closed gate rested on
  the pending note alone. That note is cleared once the rides are dropped, so with only the
  consent file failing a tap on the switch would have opened uploads again in the same process.
- The upload switch is held off while a withdrawal is not saved. Not in the proposal: without it
  the switch would show on while nothing is sent.
- The second tap guard in `withdrawConsent`: without it a second tap on a disk that has filled up
  says "not saved" about a withdrawal that is.

## Tests

The reviewer's: `RecheckQueueTest`, `RecheckRoomEndingTest`, `RecheckWithdrawalTest`,
`RecheckApps`, `FieldBuildUpgradeTest`, `FieldBuildAppUpgradeTest`. Changed in them: the header
comments, the fixture comes from the test resources instead of `RM_FIXTURE_DIR`, and the helper
that records a real ride moved to `RealRide.kt`, shared with `WithdrawalTest`.

Fixture: `core-recorder/src/test/resources/field-build-30e8b0f/recorder.db`, 36864 bytes, sha256
`1e1528e5eacbd68dae7946871784117eced7a0b6d931941ab6164e0d4ff7aa92`, one copy for both modules. All rows were listed before the commit: three
recordings named `done`, `open` and `purged`, nine ticks at 32.1 plus 0.001 per tick, 34.8, the
highest possible cell ID, battery 55. No real position, no device name, no identifier.

New: `WithdrawalNotSavedTest` (7, the real app container on real preference files),
`WithdrawFailedScreenTest` (2, the real activity), 3 in `ConsentViewModelTest`.

## Checks of S2

In `android/`, under `flock /tmp/rm-heavy.lock`, with `--no-daemon --max-workers=2`.

| Command | Result |
|---|---|
| `:app:`, `:core-upload:` and `:core-recorder:testDebugUnitTest` for the reviewer's classes, on the code before the fix | `RecheckWithdrawalTest.aWithdrawalWhoseNoteDoesNotReachTheDiskDoesNotLookDone` failed, as the reviewer found. The rest passed |
| The withdrawal and consent view model tests of the app (28), with one part of the fix broken at a time | 6 of 6 breaks caught, by 1 to 8 tests each: the gate without the flag, the note not put back, uploads off only after the write, no dropping after a failure, no second tap guard, the failed write ignored |
| `./gradlew --continue :core-model:test :core-privacy:test testDebugUnitTest assembleDebug` | BUILD SUCCESSFUL, 388 tests, 0 failed, 6 skipped |

| Module | Tests | Skipped | In the last run |
|---|---|---|---|
| core-model | 23 | 0 | up to date, nothing in it changed since S1 |
| core-privacy | 9 | 1 | up to date |
| core-nettest | 71 | 3 | up to date |
| core-recorder | 119 | 0 | ran |
| core-upload | 82 | 2 | ran |
| app | 84 | 0 | ran |

Not run: release unit tests, `assembleRelease`, `LocalStackE2eTest` (skipped), CI on GitHub.
The preference tests need a user that is not root, since root can write to any folder.

## Open after S2

- `setEnabledSince(null)` (the rider switches uploads off) still drops the result of its write.
  On a full disk the next process has uploads on again. Same class of hole, outside R1.
- R5 of the re-check is a little wider: a removal of the note that fails is now tried again, and
  the retry marks recordings made in between as prepared, so they are never sent. Safe side, rare.
- R2, R3 and R4 of the re-check are unchanged.
- A full disk on a real phone was not tried. The tests use a folder that cannot be written, and a
  consent file that cannot be replaced.
