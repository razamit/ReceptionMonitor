import Foundation
import Observation
import ReceptionPrivacy
import ReceptionRecorder
import ReceptionUpload

/// Runs the upload flow: submits ended recordings, runs the queue at launch, when the app
/// becomes active, after a recording ends and when the next retry is due while the app
/// is open. The queue and the manager hold the logic; this only decides when.
@MainActor
@Observable
final class UploadCoordinator {
    private(set) var rides: [QueuedRide] = []
    private let queue: UploadQueue?
    private let manager: RideUploadManager?
    private let store: FileRideStore
    private var wake: Task<Void, Never>?

    init(store: FileRideStore, filterParams: FilterParams, support: URL) {
        self.store = store
        let protection = AppleStorageProtection()
        let dir = support.appendingPathComponent("Uploads", isDirectory: true)
        let endpoint = (Bundle.main.object(forInfoDictionaryKey: "RMIngestEndpoint") as? String)
            .flatMap(IngestEndpoint.init(baseURL:))
        var queue: UploadQueue?
        if let endpoint {
            try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
            let transport = BackgroundUploadTransport(
                endpoint: endpoint,
                journal: LateResultJournal(url: dir.appendingPathComponent("late-results.json"), protection: protection))
            AppDelegate.backgroundEvents = { [weak self] identifier, done in
                guard identifier == BackgroundUploadTransport.sessionIdentifier else { return done() }
                transport.handleEvents(completion: done)
                self?.kick()
            }
            queue = try? UploadQueue(directory: dir, protection: protection, transport: transport,
                                     clock: SystemRecorderClock(), params: Self.uploadParams())
        }
        self.queue = queue
        // No geometry bundle means no filter: nothing is queued (fail closed).
        let filter = (try? PhoneBundle.bundled()).flatMap { try? TrackGeometry(bundle: $0) }
            .map { PrivacyFilter(geometry: $0, params: filterParams) }
        manager = queue.map { RideUploadManager(queue: $0, filter: filter, params: Self.uploadParams()) }
    }

    /// Submits pending recordings and runs the queue in the background of the app.
    func kick() {
        Task { await runOnce() }
    }

    func runOnce() async {
        guard let queue, let manager else { return }
        _ = await manager.submitPending(store: store)
        await refresh()
        _ = await queue.run()
        await refresh()
        scheduleWake()
    }

    func delete(_ ride: QueuedRide) async {
        guard let queue else { return }
        try? await queue.userDelete(rideId: ride.rideId)
        await refresh()
        kick()
    }

    func refresh() async {
        rides = await queue?.rides() ?? []
    }

    /// While the app is open, run again when the earliest retry is due.
    private func scheduleWake() {
        wake?.cancel()
        guard let queue else { return }
        wake = Task { [weak self] in
            guard let due = await queue.nextDueAt() else { return }
            let wait = max(1, due - (await queue.now()))
            try? await Task.sleep(nanoseconds: UInt64(min(wait, 86_400) * 1_000_000_000))
            guard !Task.isCancelled else { return }
            await self?.runOnce()
        }
    }

    private static func uploadParams() -> UploadParams {
        guard let url = Bundle.main.url(forResource: "params", withExtension: "json"),
              let data = try? Data(contentsOf: url),
              let params = try? UploadParams(paramsJSON: data)
        else { return UploadParams() }
        return params
    }
}
