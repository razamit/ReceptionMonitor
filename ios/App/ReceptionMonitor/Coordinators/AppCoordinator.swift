import Foundation
import Observation
import ReceptionModel
import ReceptionNetTest
import ReceptionRecorder

/// Builds the recorder with the Apple implementations, owns navigation state and runs
/// launch housekeeping (close interrupted recordings, purge raw ticks after 7 days).
@MainActor
@Observable
final class AppCoordinator {
    enum Tab: Hashable {
        case record
        case rides
    }

    var tab: Tab = .record
    let recording: RecordingViewModel
    let rides: RidesViewModel

    private let store: FileRideStore
    private let params: RecordingParams

    init() {
        params = Self.loadParams()
        let support = FileManager.default.urls(for: .applicationSupportDirectory, in: .userDomainMask)[0]
        store = FileRideStore(root: support.appendingPathComponent("Recordings", isDirectory: true),
                              protection: AppleStorageProtection())
        let location = CoreLocationSource()
        let clock = SystemRecorderClock()
        let device = UIKitDeviceStateReader()
        let activeTests = NetTestManager(
            client: HTTP1NetTestClient(endpoint: Self.netTestEndpoint, factory: Self.connectionFactory),
            clock: clock,
            device: device,
            params: Self.loadNetTestParams()
        )
        let manager = RecordingManager(
            clock: clock,
            location: location,
            radio: CoreTelephonyRadioReader(),
            device: device,
            store: store,
            deviceInfo: SystemDeviceInfoReader(),
            params: params,
            activeTests: activeTests
        )
        recording = RecordingViewModel(manager: manager, location: location, appVersion: Self.appVersion)
        rides = RidesViewModel(store: store)
    }

    func launch() async {
        _ = try? await store.recoverInterrupted(now: Date())
        _ = try? await store.purge(olderThanDays: params.rawTickRetentionDays, now: Date())
        recording.markReady()
        await rides.reload()
        await recording.observe()
    }

    static var appVersion: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.0.0"
    }

    /// From the `RMNetTestEndpoint` Info.plist key (build setting `RM_NETTEST_ENDPOINT`).
    private static var netTestEndpoint: NetTestEndpoint {
        (Bundle.main.object(forInfoDictionaryKey: "RMNetTestEndpoint") as? String)
            .flatMap(NetTestEndpoint.init(baseURL:)) ?? .placeholder
    }

    /// Cellular only on a phone; the simulator has no cellular path.
    private static var connectionFactory: CellularConnectionFactory {
        #if targetEnvironment(simulator)
        CellularConnectionFactory(requireCellular: false)
        #else
        CellularConnectionFactory(requireCellular: true)
        #endif
    }

    private static func loadNetTestParams() -> NetTestParams {
        guard let url = Bundle.main.url(forResource: "params", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let params = try? NetTestParams(paramsJSON: data)
        else { return NetTestParams() }
        return params
    }

    private static func loadParams() -> RecordingParams {
        guard let url = Bundle.main.url(forResource: "params", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let params = try? RecordingParams(paramsJSON: data)
        else { return RecordingParams() }
        return params
    }
}
