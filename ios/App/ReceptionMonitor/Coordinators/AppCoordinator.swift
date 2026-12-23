import Foundation
import Observation
import ReceptionModel
import ReceptionNetTest
import ReceptionPrivacy
import ReceptionRecorder
import ReceptionUpload

/// Builds the recorder with the Apple implementations, owns navigation state and runs
/// launch housekeeping (close interrupted recordings, purge raw ticks after 7 days).
@MainActor
@Observable
final class AppCoordinator {
    enum Tab: Hashable {
        case record
        case rides
        case settings
    }

    var tab: Tab = .record
    let recording: RecordingViewModel
    let rides: RidesViewModel
    let uploads: UploadCoordinator
    let myRides: MyRidesViewModel
    let settings: SettingsViewModel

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
            // End rules count a fix as on track only when the privacy filter would (F1 and
            // F2 "on", ticket 0006 item 5). Without a readable bundle the recorder falls
            // back to F1; the filter then fails closed, so nothing is uploaded either way.
            judge: CorridorFixJudge.bundled(params: Self.loadFilterParams()).map { $0 as TrackFixJudge },
            activeTests: activeTests
        )
        recording = RecordingViewModel(manager: manager, location: location, appVersion: Self.appVersion)
        uploads = UploadCoordinator(
            store: store, filterParams: Self.loadFilterParams(), support: support, appVersion: Self.fullVersion,
            // No consent is stored on iOS yet, so nothing is uploaded (fail closed). W22 adds
            // the consent screen and gives its stored answer here.
            consent: { false },
            recording: { await manager.isRecording }
        )
        rides = RidesViewModel(store: store, uploads: uploads)
        myRides = MyRidesViewModel(uploads: uploads)
        settings = SettingsViewModel(uploads: uploads)
        // A recording that starts stops uploads in flight.
        recording.onRecordingStarted = { [weak self] in self?.uploads.kick() }
        // A recording that ends is filtered and queued at once, when uploads are on.
        recording.onRecordingEnded = { [weak self] in
            Task { await self?.rides.reload() }
            self?.uploads.kick()
        }
    }

    func launch() async {
        _ = try? await store.recoverInterrupted(now: Date())
        _ = try? await store.purge(olderThanDays: params.rawTickRetentionDays, now: Date())
        recording.markReady()
        await rides.reload()
        uploads.kick()
        await recording.observe()
    }

    static var appVersion: String {
        Bundle.main.object(forInfoDictionaryKey: "CFBundleShortVersionString") as? String ?? "0.0.0"
    }

    /// Version and build, to notice an update (rides held by a 426 answer go again).
    private static var fullVersion: String {
        "\(appVersion) (\(Bundle.main.object(forInfoDictionaryKey: "CFBundleVersion") as? String ?? "0"))"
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

    private static func loadFilterParams() -> FilterParams {
        guard let url = Bundle.main.url(forResource: "params", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let params = try? FilterParams(paramsJSON: data)
        else { return FilterParams() }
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
