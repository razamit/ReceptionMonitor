import Foundation
import ReceptionRecorder

/// The phone's upload queue (plan section 2, Upload format), tested against the reference
/// model `tools/ingest_ref/ingest_ref/client.py` (INTERFACE.md section 4, decision 11).
///
/// Serial: each run first sends the owed delete calls in the order they became owed, then
/// works through the rides in queue order, one request at a time. The state is saved
/// before every request is handed over and at the end of the run, so after an app kill
/// the queue resumes from the last handled answer. Time is queue clock time, which a wall
/// clock change does not move.
///
/// Rider actions (`userDelete`) can arrive while a request is in flight: the ride is
/// marked deleted and its requests are cancelled, and the run sends nothing more for it.
public actor UploadQueue {
    public enum RunResult: Sendable, Equatable {
        case done
        /// The transport stopped the run (app suspended or killed). Nothing after the last
        /// save was recorded.
        case aborted
        /// Another run was going on; it will run once more before it ends.
        case coalesced
    }

    private let store: UploadStore
    private let transport: UploadTransport
    private let params: UploadParams
    private var clock: QueueClock
    private var state: QueueState
    private var running = false
    private var rerun = false

    /// Opens the queue from its store. Body folders of rides the state does not know are
    /// removed (an enqueue cut short by a kill).
    init(store: UploadStore, transport: UploadTransport, clock source: any MonotonicSource,
         params: UploadParams = UploadParams()) throws {
        self.store = store
        self.transport = transport
        self.params = params
        let loaded = try store.loadState()
        state = loaded
        clock = QueueClock(source: source, state: loaded)
        state.clockOffset = clock.offset
        try store.removeOrphans(keeping: Set(loaded.entries.map(\.rideId)))
    }

    /// The queue in `directory`, excluded from backups by `protection`.
    public init(directory: URL, protection: StorageProtection, transport: UploadTransport,
                clock source: any MonotonicSource, params: UploadParams = UploadParams()) throws {
        try self.init(store: FileUploadStore(root: directory, protection: protection), transport: transport,
                      clock: source, params: params)
    }

    // MARK: rider and app actions

    /// Queues a ride built by `ChunkBuilder`. A ride ID already in the queue is ignored.
    @discardableResult
    public func enqueue(_ ride: PreparedRide) throws -> String {
        try enqueue([ride], recording: nil)
        return ride.rideId
    }

    /// Queues the rides of one recording in one save, and marks the recording submitted.
    /// No ride gives a `too_short` entry, shown in My rides and never sent.
    public func enqueue(_ rides: [PreparedRide], recording: String?) throws {
        if let recording, state.submittedRecordings.contains(recording) { return }
        let fresh = rides.filter { r in !state.entries.contains { $0.rideId == r.rideId } }
        for ride in fresh { try store.writeBodies(of: ride) }
        let now = clock.now()
        for ride in fresh {
            state.entries.append(QueueEntry(rideId: ride.rideId, rideSecret: ride.rideSecret, summary: ride.summary,
                                            chunkCount: ride.chunkCount, status: .queued, queuedAt: now, nextAt: now))
        }
        if let recording {
            if rides.isEmpty {
                state.entries.append(QueueEntry(rideId: "recording-" + recording, rideSecret: nil,
                                                summary: RideSummary(), chunkCount: 0, status: .tooShort,
                                                queuedAt: now, nextAt: now))
            }
            state.submittedRecordings.insert(recording)
        }
        try save()
    }

    /// A too_short entry without a recording (the reference scripts' `too_short` rides).
    func recordTooShort(id: String) throws {
        guard !state.entries.contains(where: { $0.rideId == id }) else { return }
        let now = clock.now()
        state.entries.append(QueueEntry(rideId: id, rideSecret: nil, summary: RideSummary(), chunkCount: 0,
                                        status: .tooShort, queuedAt: now, nextAt: now))
        try save()
    }

    public func isSubmitted(recording: String) -> Bool { state.submittedRecordings.contains(recording) }

    /// The rider deleted the ride. It shows as deleted at once; a delete call is owed when
    /// a chunk was ever handed over. Requests in flight are cancelled first; the delete
    /// call goes out in the next run.
    public func userDelete(rideId: String) async throws {
        guard let i = index(of: rideId) else { return }
        if state.entries[i].status == .deleted || state.entries[i].status == .deleteFailed { return }
        state.entries[i].status = .deleted
        state.entries[i].reason = "user"
        state.entries[i].waitingUpdate = false
        if state.entries[i].attempted && !state.entries[i].deletePending { oweDelete(i) }
        try save()
        await transport.cancel(rideId: rideId)
        try store.removeBodies(rideId: rideId, keepDelete: state.entries[i].deletePending)
    }

    /// After an app update: rides waiting after 426 try again now.
    public func appUpdated() throws {
        let now = clock.now()
        for i in state.entries.indices where state.entries[i].waitingUpdate {
            state.entries[i].waitingUpdate = false
            state.entries[i].nextAt = now
            if state.entries[i].deletePending { state.entries[i].deleteNextAt = now }
        }
        try save()
    }

    public func rides() -> [QueuedRide] { state.entries.map(QueuedRide.init) }

    /// Queue clock time of the earliest pending request, or nil when nothing waits.
    public func nextDueAt() -> Double? {
        let times = state.entries.flatMap { e -> [Double] in
            var t: [Double] = []
            if e.deletePending && !e.waitingUpdate, let d = e.deleteNextAt { t.append(d) }
            if !e.status.isFinal && !e.waitingUpdate { t.append(e.nextAt) }
            return t
        }
        return times.min()
    }

    public func now() -> Double { clock.now() }

    // MARK: running

    /// One pass over the queue (more when a rider action asked for one during it).
    public func run() async -> RunResult {
        if running {
            rerun = true
            return .coalesced
        }
        running = true
        defer { running = false }
        repeat {
            rerun = false
            do {
                try await pass()
                try save()
            } catch {
                return .aborted
            }
        } while rerun
        return .done
    }

    private func pass() async throws {
        for id in state.deleteOrder {
            guard let i = index(of: id) else { continue }
            let e = state.entries[i]
            if e.deletePending && !e.waitingUpdate, let at = e.deleteNextAt, at <= clock.now() {
                try await sendDelete(id)
            }
        }
        var i = 0
        while i < state.entries.count {
            defer { i += 1 }
            if state.entries[i].status.isFinal || expire(i) { continue }
            if !state.entries[i].waitingUpdate && state.entries[i].nextAt <= clock.now() {
                try await upload(state.entries[i].rideId)
            }
        }
    }

    /// Gives up a ride past its age limit: 30 days, or 14 once it met a 5xx other than 503.
    private func expire(_ i: Int) -> Bool {
        let e = state.entries[i]
        let days = e.other5xx ? params.giveUpAfterOther5xxDays : params.keepIfOnly429503NetworkDays
        guard clock.now() - e.queuedAt > days * 86_400 else { return false }
        state.entries[i].status = .rejected
        state.entries[i].reason = "expired"
        state.entries[i].waitingUpdate = false
        if e.attempted { oweDelete(i) }
        return true
    }

    private func upload(_ rideId: String) async throws {
        for _ in 0..<40 {  // a bound only; each answer either stops or moves the ride on
            guard let i = index(of: rideId), !state.entries[i].status.isFinal else { return }
            let e = state.entries[i]
            let seq = (0..<e.chunkCount).first { !e.acked.contains($0) }
            let call: UploadCall = seq == nil ? .finish : .chunk
            if call == .chunk { state.entries[i].attempted = true }
            let outcome = try await hand(rideId: rideId, call: call, seq: seq)
            // Deleted by the rider while the request was out: nothing more for this ride.
            guard let j = index(of: rideId), !state.entries[j].status.isFinal else { return }
            guard UploadRules.handle(&state.entries[j], call: call, seq: seq, outcome: outcome,
                                     now: clock.now(), params: params) == .next else { return }
        }
    }

    private func sendDelete(_ rideId: String) async throws {
        let outcome = try await hand(rideId: rideId, call: .delete, seq: nil)
        guard let i = index(of: rideId), state.entries[i].deletePending else { return }
        switch UploadRules.handleDelete(&state.entries[i], outcome: outcome, now: clock.now(), params: params) {
        case .retry, .waitForUpdate:
            break
        case .done:
            state.deleteOrder.removeAll { $0 == rideId }
            // A ride the rider deleted is done for good: drop its code and bodies. A ride
            // given up or refused keeps its delete body, since a later rider delete owes
            // another call (client.py), and delete_failed keeps the code for the form.
            let gone = state.entries[i].status == .deleted
            if gone { state.entries[i].rideSecret = nil }
            try store.removeBodies(rideId: rideId, keepDelete: !gone)
        }
    }

    /// Saves, then hands the stored body over. A body that cannot be read (storage damaged)
    /// counts as no answer, so the ride backs off instead of sending anything else.
    private func hand(rideId: String, call: UploadCall, seq: Int?) async throws -> TransportOutcome {
        try save()
        guard let body = try? store.body(rideId: rideId, call: call, seq: seq) else { return .noAnswer }
        let request = UploadRequest(call: call, rideId: rideId, seq: seq, body: body,
                                    bodyFile: store.bodyFile(rideId: rideId, call: call, seq: seq))
        return try await transport.send(request)
    }

    private func oweDelete(_ i: Int) {
        state.entries[i].deletePending = true
        state.entries[i].deleteNextAt = clock.now()
        state.entries[i].deleteFails = 0
        state.deleteOrder.append(state.entries[i].rideId)
    }

    private func index(of rideId: String) -> Int? { state.entries.firstIndex { $0.rideId == rideId } }

    private func save() throws {
        state.lastNow = max(state.lastNow, clock.now())
        state.clockOffset = clock.offset
        try store.saveState(state)
    }
}
