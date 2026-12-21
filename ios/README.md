# ReceptionMonitor for iPhone

- `ReceptionCore/`: Swift package with the app's logic. `ReceptionModel` (data contract,
  raw tick types, mappings) and `ReceptionRecorder` (clock, tick loop, end rules, ride
  store) build and test on Linux. Apple-only code (`Sources/ReceptionRecorder/Apple/`,
  `AppleStorageProtection`) sits behind `#if canImport(...) && os(iOS)`.
  `ReceptionFakes` holds the fakes the tests use (clock, location, radio, device, store).
  `ReceptionNetTest` runs the latency and throughput tests beside a recording: an
  HTTP/1.1 client over a cellular-only `NWConnection` (`Transport/NWByteConnection.swift`,
  Apple only), a portable `URLSession` client, the Budget Manager and the scheduler.
- `ReceptionPrivacy` is the privacy filter of `schema/privacy/SPEC.md` with the phone
  geometry in `Resources/phone_bundle.json` (a copy of the LATEST bundle; a test keeps
  them equal), the stored-tick adapter, the upload packager and `CorridorFixJudge` for
  the end rules. `scripts/privacy-property-cases.sh` runs freshly generated cases.
- `App/ReceptionMonitor/`: the SwiftUI app: plain screens, Info.plist, purpose strings
  in English and Hebrew, and a draft `PrivacyInfo.xcprivacy`.
- `project.yml`: XcodeGen spec. The generated `.xcodeproj` is not committed.

## Tests on Linux (Docker)

From the repo root:

```
docker run --rm -u $(id -u):$(id -g) -e HOME=/tmp -v "$PWD":/src -w /src swift:6.4 \
  swift test --package-path ios/ReceptionCore
```

The tests read the shared fixtures in `schema/fixtures/v1`. With `RC_EXPORT_DIR` set,
`builtChunkValidatesAndExports` also writes a Swift-built chunk, finish and delete for
`node schema/scripts/validate.mjs`.

Probes against a local `wrangler dev` of `worker/` (run `npm ci` in `worker/` once):

```
ios/ReceptionCore/scripts/wrangler-probes.sh
```

The test endpoint is the `RM_NETTEST_ENDPOINT` build setting in `project.yml`
(placeholder `https://rm-test.rzailabs.com` until the hostname is chosen). On a phone
the tests require cellular, so a LAN `http://` endpoint only works on the simulator.

## On the Mac

```
brew install xcodegen
cd ios && xcodegen generate     # then open ReceptionMonitor.xcodeproj in Xcode
swift test --package-path ios/ReceptionCore   # also builds for macOS
```

Signing: set the team in Xcode. Bundle ID `com.rzailabs.receptionmonitor` (decision 16,
final check in W00).
