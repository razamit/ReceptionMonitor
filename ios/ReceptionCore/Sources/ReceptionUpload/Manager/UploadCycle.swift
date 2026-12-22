import Foundation
import ReceptionPrivacy
import ReceptionRecorder

/// The app's only way to the upload queue (Android: `UploadCycle` and the app's
/// `UploadCoordinator`). Holds the rules for what may be sent and when:
///
/// - the switch is off by default and cannot go on without consent;
/// - without consent, with the switch off or while a recording runs, no ride data goes
///   out; owed delete calls still do;
/// - only ended recordings that started after the switch went on are filtered and queued;
/// - a build without an ingest address has no cycle at all, and no transport is made.
public actor UploadCycle {
    public enum Failure: Error, Equatable {
        case noConsent
    }

    /// Wait after a run that stopped early (the queue file could not be written).
    static let retryAfterAbortS: Double = 300

    /// The parts of the rules that change while a run goes on.
    struct Rules: Sendable {
        let settings: UploadSettings
        let consent: @Sendable () async -> Bool
        let recording: @Sendable () async -> Bool

        /// The switch is read last, so switching off during the awaits counts.
        func gate() async -> UploadGate {
            let consent = await consent()
            let recording = await recording()
            return UploadGate(uploadsOn: settings.isOn, consent: consent, recording: recording)
        }
    }

    private let queue: UploadQueue
    private let manager: RideUploadManager
    private let recordings: RideStore
    private let rules: Rules
    private let appVersion: String
    private var settings: UploadSettings { rules.settings }

    init(queue: UploadQueue, manager: RideUploadManager, recordings: RideStore, settings: UploadSettings,
         appVersion: String, consent: @escaping @Sendable () async -> Bool,
         recording: @escaping @Sendable () async -> Bool) {
        self.queue = queue
        self.manager = manager
        self.recordings = recordings
        self.appVersion = appVersion
        rules = Rules(settings: settings, consent: consent, recording: recording)
    }

    /// Opens the queue in `directory`. Returns nil when `ingestBase` is empty or not an
    /// address: upload is not available in this build, and `transport` is not called.
    public static func open(ingestBase: String?, directory: URL, protection: StorageProtection,
                            clock: any MonotonicSource, params: UploadParams = UploadParams(),
                            filter: PrivacyFilter?, recordings: RideStore, appVersion: String,
                            consent: @escaping @Sendable () async -> Bool,
                            recording: @escaping @Sendable () async -> Bool,
                            transport: (IngestEndpoint) -> UploadTransport) throws -> UploadCycle? {
        guard let endpoint = ingestBase.flatMap(IngestEndpoint.init(baseURL:)) else { return nil }
        try FileManager.default.createDirectory(at: directory, withIntermediateDirectories: true)
        let queue = try UploadQueue(directory: directory, protection: protection, transport: transport(endpoint),
                                    clock: clock, params: params)
        let settings = UploadSettings(store: FileUploadSettingsStore(
            url: directory.appendingPathComponent("settings.json"), protection: protection))
        return UploadCycle(queue: queue, manager: RideUploadManager(queue: queue, filter: filter, params: params),
                           recordings: recordings, settings: settings, appVersion: appVersion,
                           consent: consent, recording: recording)
    }

    // MARK: what the screens read

    public var isOn: Bool { settings.isOn }
    public func gate() async -> UploadGate { await rules.gate() }
    public func rides() async -> [QueuedRide] { await queue.rides() }

    // MARK: one run

    /// Queues what may be queued, then sends what may be sent. Safe to call at any time.
    /// `prepared` runs between the two, so the screen can show new rides. Returns the
    /// seconds until the next request is due, or nil when nothing waits.
    @discardableResult
    public func runOnce(prepared: @Sendable () async -> Void = {}) async -> Double? {
        if settings.withdrawalPending { try? await finishWithdrawal() }
        // Rides held by a 426 answer go again once the app is a newer one. A failure here
        // must not hold back deletes; the version is then noted by a later run.
        try? await settings.onNewVersion(appVersion) { [queue] in try await queue.appUpdated() }
        // Read before the gate: a withdrawal after this line makes the queue refuse
        // everything filtered below.
        let generation = await queue.generation
        if await rules.gate().uploadsAllowed, let since = settings.enabledSince {
            await manager.submitPending(store: recordings, startedSince: since, generation: generation)
        } else {
            await queue.stopUploads()
        }
        await prepared()
        let rules = rules
        let result = await queue.run(mayUpload: { await rules.gate().uploadsAllowed })
        let uploads = await rules.gate().uploadsAllowed
        guard let due = await queue.nextDueAt(uploads: uploads) else { return nil }
        let wait = max(0, due - (await queue.now()))
        return result == .aborted ? max(wait, Self.retryAfterAbortS) : wait
    }

    // MARK: rider actions

    /// Off: cancels uploads in flight and leaves queued rides waiting. Throws when the
    /// change could not be saved; the screen must then show the switch as it is.
    public func setEnabled(_ on: Bool) async throws {
        guard on else {
            let saved = Result { try settings.switchOff() }
            await queue.stopUploads()
            return try saved.get()
        }
        guard await rules.consent() else { throw Failure.noConsent }
        if settings.withdrawalPending { try await finishWithdrawal() }
        try settings.switchOn()
    }

    /// Deletes one ride here and, when it was ever sent, on the server. Throws when the
    /// delete could not be saved: the rider must see that it is not finished. Nothing more
    /// of the ride is sent, and the next run with room on the disk finishes the delete.
    public func delete(rideId: String) async throws { try await queue.userDelete(rideId: rideId) }

    /// Deletes a recording and every ride made from it, on the server too. The rides go
    /// first: when that cannot be saved, the recording stays and the call throws.
    public func deleteRecording(_ id: RecordingID) async throws {
        if try await recordings.meta(id)?.state == .recording { throw RideStoreError.stillRecording(id) }
        try await queue.deleteRecording(id.description)
        try await recordings.discard(id)
    }

    /// The rider withdrew consent (decision 28): uploads go off, every ride that was not
    /// fully uploaded is dropped, and a partly sent one owes a delete call. Rides already
    /// uploaded stay until the rider deletes them by ID; the screen says so (W22).
    ///
    /// Call it once the withdrawal itself is stored. A throw means the drop is not saved
    /// yet: uploads are off all the same, the dropped rides cannot be sent any more, and the
    /// next run or start tries again, but the screen should say it is not finished.
    public func withdrawConsent() async throws {
        let off = Result { try settings.switchOff(withdrawing: true) }
        try await finishWithdrawal()
        try off.get()
    }

    private func finishWithdrawal() async throws {
        try await queue.withdrawConsent()
        try settings.withdrawalDone()
    }
}
