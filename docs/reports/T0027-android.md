# T0027 on Android: a radio that was not read is not "no service"

Ticket 0027, decision 27, the rules in `T0027.md`, "For the apps". Branch `w0027-android`
from c9071c2.

Status: S1 (ticket 0027) is done. S2 (finding R1 of `docs/reviews/W12-recheck.md`, a failed
`commit()` when the rider withdraws consent) is not started: no code, no test brought in.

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
