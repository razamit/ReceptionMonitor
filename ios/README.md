# ReceptionMonitor for iPhone

- `ReceptionCore/`: Swift package with the app's logic. `ReceptionModel` (data contract,
  raw tick types, mappings) and `ReceptionRecorder` (clock, tick loop, end rules, ride
  store) build and test on Linux. Apple-only code (`Sources/ReceptionRecorder/Apple/`,
  `AppleStorageProtection`) sits behind `#if canImport(...) && os(iOS)`.
  `ReceptionFakes` holds the fakes the tests use (clock, location, radio, device, store).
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

## On the Mac

```
brew install xcodegen
cd ios && xcodegen generate     # then open ReceptionMonitor.xcodeproj in Xcode
swift test --package-path ios/ReceptionCore   # also builds for macOS
```

Signing: set the team in Xcode. Bundle ID `com.rzailabs.receptionmonitor` (decision 16,
final check in W00).
