import Foundation
import ReceptionFakes
import ReceptionModel
@testable import ReceptionRecorder

/// A recorder wired to fakes.
struct Rig {
    let clock = FakeClock()
    let location = FakeLocationSource()
    let radio: RadioReader
    let device = FakeDeviceStateReader()
    let store: RideStore
    let manager: RecordingManager

    static let startInfo = RecordingStartInfo(appVersion: "1.0.0", budgetProfile: .light, consentVersion: 1, operatorMccmnc: "42502")

    init(store: RideStore = InMemoryRideStore(), radio: RadioReader = FakeRadioReader(),
         params: RecordingParams = RecordingParams()) {
        self.store = store
        self.radio = radio
        manager = RecordingManager(clock: clock, location: location, radio: radio, device: device,
                                   store: store, deviceInfo: FakeDeviceInfoReader(), params: params)
    }

    var memoryStore: InMemoryRideStore { store as! InMemoryRideStore }

    /// Starts and waits until tick 0 is stored and the loop sleeps for tick 1.
    func startAndTakeFirstTick() async throws -> RecordingID {
        let calls = clock.sleepCallCount
        let id = try await manager.start(Self.startInfo)
        await clock.waitForSleepCalls(calls + 2)
        return id
    }

    /// A reading taken `ageS` seconds before the fake wall clock's now.
    func reading(lat: Double = 32.79412, accuracyM: Double = 8, ageS: Double = 0, simulated: Bool = false) -> LocationReading {
        LocationReading(lat: lat, lon: 35.00231, accuracyM: accuracyM, speedMps: 21,
                        timestamp: clock.wallNow().addingTimeInterval(-ageS), isSimulated: simulated)
    }
}
