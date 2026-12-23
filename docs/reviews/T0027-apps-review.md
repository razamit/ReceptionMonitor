# T0027 review, the two apps: a radio that was not read

Standard review by a fresh reader, 2026-12-23. iOS: `c9071c2..ce94986`. Android:
`c9071c2..ee28a5f`. The rules in `docs/reports/T0027.md`, "For the apps", were taken as settled.
No product code was changed.

## Verdicts

- **iOS: merge.** No blocker and no should-fix; notes 2 to 4. It is not proven to compile: two
  files need Xcode.
- **Android: merge after fixes.** No blocker, one should-fix (finding 1). It is older than this
  ticket and the author reported it, but it is a dropout that did not happen.

Paths are shortened: `recorder/` is
`android/core-recorder/src/main/java/com/rzailabs/receptionmonitor/recorder/`, `Core/` is
`ios/ReceptionCore/Sources/`.

## Findings

### 1. should-fix, Android: on Android 10, "no voice service" goes out as no service while data works

`recorder/radio/PlatformTelephonyMapper.kt:76-86`, used at
`recorder/radio/RadioReadingBuilder.kt:58`.

`ServiceState.getState()` is the voice registration. From Android 11 the mapper also looks at the
packet data registration; on Android 10 that is null, so `inService` false means only "no voice".
Android 10 is `minSdk`. Rule 7 asks for a platform that reported no service, and here it did not.

Case, run in a throwaway clone with `SDK_INT` set by reflection: voice out of service, packet
data registered on LTE, data `CONNECTED` on LTE, a fresh LTE serving cell.

| SDK_INT | Reading |
|---|---|
| 36 | `LTE`, `in_service: true`, `connected` |
| 29 | `NONE`, `false`, `connected` |

A data-only SIM, or a phone without voice over LTE where only LTE is left, would show a dropout
for the whole ride. How common such phones are was not checked.

Smallest fix: a flag on `ServiceSnapshot` that says the answer is voice only (set below Android
11). In the builder, a voice-only `false` together with data `CONNECTED` and a mobile network type
counts as in service. With data not connected it stays no service, so a real loss still goes out.
A serving cell alone should not be enough, since a phone limited to emergency calls may list one.
Add a row to the case table, since its first Android row does not make this difference.

### 2. note, iOS: "no service" goes out before the cellular path has reported

`Core/ReceptionModel/Raw/RadioMapping.swift:89`.

An identifier, no technology and `cellularPath == .unknown` give `NONE`, `false`, `unknown`
(asserted in `noTechnologyMeansNoService`). The settled paragraph leaves the group out when the
path contradicts the missing technology. With `.unknown` nobody knows yet whether it does. The
report names this case and reads "not satisfied" as including it.

It should be rare: the reader is made at app launch, a recording starts only from a tap, and iOS
does not resume a recording after a restart. I have no case from a device.

Smallest fix, if the conductor agrees: leave the group out for `.unknown` too, and move that row
in the test. It costs at most the ticks before the monitor's first report.

### 3. note, iOS: the stored tick cannot answer the report's own device question

`Core/ReceptionModel/Raw/RadioMapping.swift:87` and `:89`.

"No identifier" and "identifier, no technology, path satisfied" are both stored as
`RadioSnapshot(reading: nil)` with no raw string; the tests assert the same value for both. Item 3
under "What Xcode or a device still has to show" asks whether the second one happens. If the path
stays satisfied in a tunnel, a real dropout becomes unknown, and the recording would not show why.

Smallest fix, before the first device ride: keep a local reason next to `rawTechnology`. It must
stay out of the sample, as `rawTechnology` does.

### 4. note, both: two differences between the apps that no report states

- No SIM, or the data SIM switched off during a ride. Android listens on the default subscription
  (`recorder/radio/AndroidTelephonyPort.kt`, `dataSubscriptionId`), and a platform answer of out
  of service goes out as a dropout. iOS without an identifier sends no group. A whole Android ride
  without a SIM is not sent, since it has no operator.
- The platform says no service and data is up. iOS leaves the group out (the settled
  contradiction); Android sends `NONE`, `false`, `connected` (first row of the table).

Both follow the rules as written. Smallest fix: two lines in `T0027.md`.

### 5. note, Android: a timeout now hides a real loss of service (ticket 0013)

`recorder/session/RecordingSession.kt:95`, 2 s around the whole `sample()`, of which up to 1.5 s
is the wait for cells.

When the limit hits, a "no service" the listener has already reported is dropped with the rest.
Before this ticket such a tick went out as `NONE`, `false` by accident; now it is unknown, as the
table says. If most ticks of a tunnel time out, the dropout shrinks or disappears. This comes from
reading the code; how often it happens needs the device check of ticket 0013.

Smallest fix: none here. Add this consequence to ticket 0013 and settle it before dropout numbers
are used.

### 6. note, Android: the export's README is wrong for the owner's existing recordings

`android/app/src/debug/java/com/rzailabs/receptionmonitor/export/ExportZipWriter.kt:167`: "No
service is "inService":false."

In a recording of the field build, `false` can also be inferred: no service state, no cell, data
not connected. The Android report says so, the README in the zip does not. The same recordings can
hold `NONE` with `inService` true, which the upload preview leaves out and `raw_ticks.jsonl` shows.

Smallest fix: one more README line: "In recordings made before ticket 0027, false may also mean
that the service state was missing."

## Checked and found right, by reading unless said otherwise

Case table, Android:

| Situation | What goes out |
|---|---|
| Listener not called yet, or refused | No group, unless a serving cell of at most 30 s or connected data proves service |
| After a change of the data SIM | All old values are dropped, and late callbacks of the old SIM are ignored by generation. No group until the new SIM answers |
| Stale cells | Older than 30 s: neither proof nor a type. Never used when the platform says no service |
| Airplane mode | The platform's own "no service" |
| Data over Wi-Fi | IWLAN maps to no type, so it cannot invent one. `transport` is `wifi` |
| Service lost in a tunnel | `NONE`, `false` as soon as the listener says so, without cell or signal values |
| Process restarted during a ride | An empty listener state, so no group instead of a false dropout |

Case table, iOS: each row matches `RadioMapping.snapshot`. A known technology counts as service in
every path state. Whether iOS keeps an old technology after a loss is an open device question in
the report, and so is airplane mode.

- **Partial groups.** Android has one place that builds a `Sample`, and it takes all 22 radio
  fields from one optional reading. iOS sets the four only through `init`, and `ChunkBuilder`
  checks every chunk against the contract. Its 18 detail fields are those of the schema.
- **Stored ticks, Android.** The JSON format did not change, so recordings of the field build
  decode. `NONE` in service becomes not read, details included. An inferred `false` cannot be
  repaired. Those recordings are not uploaded: `UploadCoordinator.eligible` needs a start after the
  upload switch went on, and the field build had no uploads.
- **Stored ticks, iOS.** The keys of the old format are those the old synthesized coder wrote. Old
  `NONE` becomes not read, so a real dropout in such a tick is lost and none is invented. This
  differs from Android, which keeps an old `false`. Uploads are off on iOS (`consent: { false }`).
- **"Not read" apart from "no service"** in the stored tick, the chunk JSON and the raw Android
  export, and on the screens: iOS says "Not read", Android shows a dash against "No".
- **Privacy filter.** No file of either filter or adapter is in the diffs. No raw technology string
  reaches a sample, and an iOS test looks for it in every sent body.
- **The operator in an unread Android tick: right, keep it.** It is read live from the same SIM at
  the same tick and does not depend on the reading. It does change which rides get a header: a
  ride whose radio was never read now has one and is sent, which the rule "a ride that is all
  unknown is accepted" expects. In a mixed ride the unread ticks now count in the vote for the
  operator. Without this, the stricter rules would have taken headers away from rides that had
  one. A ride that never reported an operator is still refused. After a timeout the operator is
  still lost.
- **iOS files not compiled here.** In `CoreTelephonyRadioReader.swift` the types fit
  (`dataServiceIdentifier` is `String?`, the dictionary `[String: String]?`), and `service` is set
  once on every branch. In `RecordingViewModel.swift` `lastTick` is optional and `radio` is not, as
  the two guards need. No other file under `ios/App` uses a changed interface. I found no compile
  error.
- **`.none` on an optional in Swift.** `rat` and `transport` are now optional in `Sample`, where
  `== .none` would mean nil. The new tests write `RadioAccess.none` and `Transport.none`, and no
  other place compares them.
- **Tests.** They test the rules: the Android table row by row, 3000 random readings against what
  the platform reported, the details against the schema, and iOS through the filter to the sent
  bodies. Gaps: Android 10 (finding 1), and a timeout while the listener says no service.

## Not checked

- The full suites were not run again. One Gradle run of one temporary test for finding 1 passed,
  in a clone under `/tmp` that is deleted. Nothing was run for iOS.
- No Xcode build, no device, no emulator, no Robolectric on SDK 29 or 30.
- Not the later work in `w0027-android`, and not the merge of the two branches.
- The server and website half, reviewed in `T0027-review.md`.
