import BackgroundTasks
import Foundation
import Observation
import ReceptionPrivacy
import ReceptionRecorder
import ReceptionUpload

/// Decides when the upload flow runs: at launch, when the app becomes active, when a
/// recording starts or ends, after a rider action, and when the next retry is due while
/// the app is open. What may be sent is decided by `UploadCycle` in the core.
@MainActor
@Observable
final class UploadCoordinator {
    /// Also in Info.plist, `BGTaskSchedulerPermittedIdentifiers`.
    nonisolated static let refreshTaskID = "com.rzailabs.receptionmonitor.upload-refresh"

    private(set) var rides: [QueuedRide] = []
    private(set) var isOn = false
    private(set) var hasConsent = false
    /// False when this build has no ingest address, or the queue could not be opened.
    let isAvailable: Bool

    private let cycle: UploadCycle?
    private let store: FileRideStore
    private var wake: Task<Void, Never>?

    init(store: FileRideStore, filterParams: FilterParams, support: URL, appVersion: String,
         consent: @escaping @Sendable () async -> Bool, recording: @escaping @Sendable () async -> Bool) {
        self.store = store
        let protection = AppleStorageProtection()
        let dir = support.appendingPathComponent("Uploads", isDirectory: true)
        // No geometry bundle means no filter: nothing is queued (fail closed).
        let filter = (try? PhoneBundle.bundled()).flatMap { try? TrackGeometry(bundle: $0) }
            .map { PrivacyFilter(geometry: $0, params: filterParams) }
        var background: BackgroundUploadTransport?
        let cycle = try? UploadCycle.open(
            ingestBase: Bundle.main.object(forInfoDictionaryKey: "RMIngestEndpoint") as? String,
            directory: dir, protection: protection, clock: SystemRecorderClock(), params: Self.uploadParams(),
            filter: filter, recordings: store, appVersion: appVersion, consent: consent, recording: recording
        ) { endpoint in
            let journal = LateResultJournal(url: dir.appendingPathComponent("late-results.json"), protection: protection)
            let transport = BackgroundUploadTransport(endpoint: endpoint, journal: journal)
            background = transport
            return transport
        }
        self.cycle = cycle
        isAvailable = cycle != nil
        guard let transport = background else { return }
        AppDelegate.backgroundEvents = { [weak self] identifier, done in
            guard identifier == BackgroundUploadTransport.sessionIdentifier else { return done() }
            transport.handleEvents(completion: done)
            self?.kick()
        }
    }

    /// Runs the upload flow in the background of the app.
    func kick() {
        Task { await runOnce() }
    }

    func runOnce() async {
        guard let cycle else { return }
        let due = await cycle.runOnce(prepared: { [weak self] in await self?.refresh() })
        await refresh()
        scheduleWake(after: due)
        scheduleRefresh(after: due)
    }

    /// The system woke the app for owed deletes and due retries. Returns when the run
    /// ended or the system's time is up; `runOnce` asks for the next wake.
    func backgroundRefresh() async {
        guard isAvailable else { return }
        // Asked for first, so a run that is cut off is followed by another.
        scheduleRefresh(after: 3600)
        await UploadWake.waitUnlessCancelled(for: Task { await runOnce() })
    }

    func setEnabled(_ on: Bool) async throws {
        defer { kick() }
        do { try await cycle?.setEnabled(on) } catch {
            await refresh()
            throw error
        }
        await refresh()
    }

    /// Throws when the delete could not be saved; the list then still shows the ride as it
    /// is, and a later run finishes the delete.
    func delete(_ ride: QueuedRide) async throws {
        defer { kick() }
        do { try await cycle?.delete(rideId: ride.rideId) } catch {
            await refresh()
            throw error
        }
        await refresh()
    }

    /// Deletes a recording with every ride made from it, on the server too.
    func deleteRecording(_ id: RecordingID) async throws {
        guard let cycle else { return try await store.discard(id) }
        defer { kick() }
        try await cycle.deleteRecording(id)
        await refresh()
    }

    func refresh() async {
        guard let cycle else { return }
        rides = await cycle.rides()
        let gate = await cycle.gate()
        isOn = gate.uploadsOn
        hasConsent = gate.consent
    }

    /// Asks the system to wake the app when the next request is due and the app is closed.
    /// A new request replaces the pending one. The system decides the real time.
    private func scheduleRefresh(after due: Double?) {
        guard let begin = UploadWake.earliestBegin(after: due, now: Date()) else {
            BGTaskScheduler.shared.cancel(taskRequestWithIdentifier: Self.refreshTaskID)
            return
        }
        let request = BGAppRefreshTaskRequest(identifier: Self.refreshTaskID)
        request.earliestBeginDate = begin
        try? BGTaskScheduler.shared.submit(request)
    }

    /// While the app is open, run again when the earliest request is due.
    private func scheduleWake(after due: Double?) {
        wake?.cancel()
        guard let due else { return }
        wake = Task { [weak self] in
            try? await Task.sleep(nanoseconds: UInt64(min(max(1, due), 86_400) * 1_000_000_000))
            guard !Task.isCancelled else { return }
            // Its own task, so the next scheduleWake cannot cancel the run it came from.
            self?.kick()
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
