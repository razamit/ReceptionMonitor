import Foundation
import ReceptionRecorder

/// The phone's upload queue (plan section 2, Upload format), tested against the reference
/// model `tools/ingest_ref/ingest_ref/client.py` (INTERFACE.md section 4, decision 11).
///
/// Serial: each run first sends the owed delete calls in the order they became owed, then
/// works through the rides in queue order, one request at a time. Time is queue clock
/// time, which a wall clock change does not move.
///
/// Every change goes through `commit`: saved first, in memory only when the save held. So
/// memory equals the file at all times, after an app kill the queue resumes from the last
/// handled answer, and nothing is shown that a restart would undo. A delete that cannot be
/// saved is noted beside the ride's bodies and finished by the next run or start.
///
/// Deletes can arrive while a request is in flight: the ride is marked deleted and its
/// requests are cancelled, and the run sends nothing more for it.
///
/// The app cannot run or fill the queue itself: those calls are internal, and only
/// `UploadCycle` makes them, after it asked the upload rules.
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
    /// The newest run's answer to "may uploads go out now?".
    private var mayUpload: @Sendable () async -> Bool = { false }
    /// Goes up with every withdrawal of consent. A recording being filtered while the
    /// rider withdraws carries the old number, and `enqueue` refuses it.
    private(set) var generation = 0

    /// Opens the queue from its store. Body folders of rides the state does not know are
    /// removed (an enqueue cut short by a kill), and so are bodies of final rides (a kill
    /// between the save and the removal).
    init(store: UploadStore, transport: UploadTransport, clock source: any MonotonicSource,
         params: UploadParams = UploadParams()) throws {
        self.store = store
        self.transport = transport
        self.params = params
        var loaded = try store.loadState()
        clock = QueueClock(source: source, state: loaded)
        loaded.clockOffset = clock.offset
        var finished = loaded
        if !finished.takeNotedDeletes(now: clock.now(), reason: store.notedDelete).isEmpty,
           (try? store.saveState(finished)) != nil { loaded = finished }
        state = loaded
        try store.removeOrphans(keeping: Set(loaded.entries.map(\.rideId)))
        for e in loaded.entries where e.status.isFinal {
            try? store.removeBodies(rideId: e.rideId, keepDelete: e.needsDeleteBody)
        }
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
    func enqueue(_ ride: PreparedRide) throws -> String {
        try enqueue([ride], recording: nil)
        return ride.rideId
    }

    /// Queues the rides of one recording in one save, and marks the recording submitted.
    /// No ride gives a `too_short` entry, shown in My rides and never sent.
    ///
    /// Returns false and queues nothing when the recording was submitted or deleted
    /// before, or when consent was withdrawn since `generation` was read.
    @discardableResult
    func enqueue(_ rides: [PreparedRide], recording: String?, generation asked: Int? = nil) throws -> Bool {
        if let recording, state.submittedRecordings.contains(recording) { return false }
        if let asked, asked != generation { return false }
        let fresh = rides.filter { r in !state.entries.contains { $0.rideId == r.rideId } }
        let now = clock.now()
        do {
            for ride in fresh { try store.writeBodies(of: ride) }
            try commit { s in
                for ride in fresh {
                    s.entries.append(QueueEntry(rideId: ride.rideId, rideSecret: ride.rideSecret,
                                                recordingId: recording, summary: ride.summary,
                                                chunkCount: ride.chunkCount, status: .queued, queuedAt: now, nextAt: now))
                }
                guard let recording else { return }
                if rides.isEmpty {
                    s.entries.append(.tooShort(id: "recording-" + recording, recording: recording, at: now))
                }
                s.submittedRecordings.insert(recording)
            }
        } catch {
            for ride in fresh { try? store.removeBodies(rideId: ride.rideId, keepDelete: false) }
            throw error
        }
        return true
    }

    /// A too_short entry without a recording (the reference scripts' `too_short` rides).
    func recordTooShort(id: String) throws {
        guard index(of: id) == nil else { return }
        let now = clock.now()
        try commit { $0.entries.append(.tooShort(id: id, recording: nil, at: now)) }
    }

    func isSubmitted(recording: String) -> Bool { state.submittedRecordings.contains(recording) }

    /// The rider deleted the ride. It shows as deleted at once; a delete call is owed when
    /// a chunk was ever handed over, and goes out in the next run.
    ///
    /// Throws when the delete could not be saved: the ride then keeps its state, and the
    /// caller must tell the rider that the delete is not finished. The wish is kept all the
    /// same: the request in flight is cancelled, the chunk and finish bodies are removed, so
    /// nothing more of the ride can be sent, and the next run or start with room on the disk
    /// finishes the delete.
    func userDelete(rideId: String) async throws {
        guard let e = entry(rideId), e.status != .deleted, e.status != .deleteFailed else { return }
        try await markDeleted([rideId], reason: "user")
    }

    /// The rider deleted a recording: every ride from it is deleted too, and it counts as
    /// submitted, so a submit running at the same time cannot queue it again. Throws like
    /// `userDelete`.
    func deleteRecording(_ recording: String) async throws {
        let ids = state.entries.filter { $0.recordingId == recording && $0.status != .deleted && $0.status != .deleteFailed }
            .map(\.rideId)
        try await markDeleted(ids, reason: "user", submitted: recording)
    }

    /// The rider withdrew consent (decision 28): every ride that was not fully uploaded is
    /// dropped, and one that was partly sent owes a delete call. Uploaded rides stay until
    /// the rider deletes them. Throws like `userDelete`; call again until it succeeds.
    func withdrawConsent() async throws {
        generation += 1
        let ids = state.entries.filter { [.queued, .uploading, .rejected].contains($0.status) }.map(\.rideId)
        try await markDeleted(ids, reason: "withdrawn")
    }

    private func markDeleted(_ ids: [String], reason: String, submitted recording: String? = nil) async throws {
        guard !ids.isEmpty || recording != nil else { return }
        let now = clock.now()
        let saved = Result {
            try commit { s in
                s.markDeleted(ids, reason: reason, now: now)
                if let recording { s.submittedRecordings.insert(recording) }
            }
        }
        if case .failure = saved {
            // Neither needs free space. The bodies go even when the note fails: a ride
            // without them cannot be sent, and stays in the list until the rider deletes it
            // again or it is given up.
            for id in ids {
                try? store.noteDelete(rideId: id, reason: reason)
                try? store.removeBodies(rideId: id, keepDelete: true)
            }
        }
        for id in ids { await transport.cancel(rideId: id) }
        try saved.get()
        for id in ids { dropUnneededBodies(id) }
    }

    /// Finishes the deletes that could not be saved when the rider asked. Still no room:
    /// the next run tries again, and owed delete calls go out meanwhile.
    private func finishNotedDeletes() {
        var next = state
        let ids = next.takeNotedDeletes(now: clock.now(), reason: store.notedDelete)
        guard !ids.isEmpty, (try? commit { $0 = next }) != nil else { return }
        for id in ids { dropUnneededBodies(id) }
    }

    /// Uploads may not go out now (switch off, no consent, a recording runs): cancels
    /// chunk and finish requests in flight. A background session can hold a request until
    /// the network is back, which would be in the middle of a recording. Deletes go on.
    func stopUploads() async { await transport.cancelUploads() }

    /// After an app update: rides waiting after 426 try again now.
    func appUpdated() throws {
        let now = clock.now()
        try commit { s in
            for i in s.entries.indices where s.entries[i].waitingUpdate {
                s.entries[i].waitingUpdate = false
                s.entries[i].nextAt = now
                if s.entries[i].deletePending { s.entries[i].deleteNextAt = now }
            }
        }
    }

    public func rides() -> [QueuedRide] { state.entries.map(QueuedRide.init) }

    /// Queue clock time of the earliest pending request, or nil when nothing waits. With
    /// `uploads` false only owed deletes count.
    public func nextDueAt(uploads: Bool = true) -> Double? {
        let times = state.entries.flatMap { e -> [Double] in
            var t: [Double] = []
            if e.deletePending && !e.waitingUpdate, let d = e.deleteNextAt { t.append(d) }
            if uploads && !e.status.isFinal && !e.waitingUpdate { t.append(e.nextAt) }
            return t
        }
        return times.min()
    }

    public func now() -> Double { clock.now() }

    // MARK: running

    /// One pass over the queue (more when a rider action asked for one during it). Owed
    /// delete calls always go out. `mayUpload` is asked before every chunk and finish, so
    /// `{ false }` sends deletes only, and a run stops when the answer changes. A call
    /// while a run is going on hands its `mayUpload` to that run.
    func run(mayUpload: @escaping @Sendable () async -> Bool = { true }) async -> RunResult {
        self.mayUpload = mayUpload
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
                try commit { _ in }  // keeps the saved queue time current (QueueClock)
            } catch {
                return .aborted
            }
        } while rerun
        return .done
    }

    private func pass() async throws {
        finishNotedDeletes()
        for id in state.deleteOrder {
            guard let e = entry(id) else { continue }
            if e.deletePending && !e.waitingUpdate, let at = e.deleteNextAt, at <= clock.now() {
                try await sendDelete(id)
            }
        }
        // Entries are only ever appended, so `i` stays right across the awaits.
        var i = 0
        var open = true
        while i < state.entries.count {
            defer { i += 1 }
            if state.entries[i].status.isFinal { continue }
            // Giving a ride up sends no ride data, so it does not wait for the gate, and the
            // delete call it owes goes out (Android asks the gate first).
            if try expire(i) { continue }
            if open { open = await mayUpload() }
            if !open { continue }
            if !state.entries[i].waitingUpdate && state.entries[i].nextAt <= clock.now() {
                try await upload(state.entries[i].rideId)
            }
        }
    }

    /// Gives up a ride past its age limit: 30 days, or 14 once it met a 5xx other than 503.
    private func expire(_ i: Int) throws -> Bool {
        let e = state.entries[i]
        let days = e.other5xx ? params.giveUpAfterOther5xxDays : params.keepIfOnly429503NetworkDays
        let now = clock.now()
        guard now - e.queuedAt > days * 86_400 else { return false }
        try commit { s in
            s.entries[i].status = .rejected
            s.entries[i].reason = "expired"
            s.entries[i].waitingUpdate = false
            if e.attempted { s.oweDelete(i, now: now) }
        }
        dropUnneededBodies(e.rideId)
        return true
    }

    private func upload(_ rideId: String) async throws {
        for _ in 0..<40 {  // a bound only; each answer either stops or moves the ride on
            // Before the gate is asked, so a `stopUploads` after the answer refuses the request.
            let ticket = transport.uploadTicket()
            guard await mayUpload() else { return }
            guard let i = index(of: rideId), !state.entries[i].status.isFinal else { return }
            let e = state.entries[i]
            let seq = (0..<e.chunkCount).first { !e.acked.contains($0) }
            let call: UploadCall = seq == nil ? .finish : .chunk
            // Saved before the request: a restart must know that the server may hold the ride.
            try commit { if call == .chunk { $0.entries[i].attempted = true } }
            let outcome = try await hand(rideId: rideId, call: call, seq: seq, ticket: ticket)
            // No answer because the app itself cancelled the request (`stopUploads`): not a
            // failure of the ride, so it does not back off.
            if outcome == .noAnswer, await !mayUpload() { return }
            // Deleted by the rider while the request was out: nothing more for this ride.
            guard !state.entries[i].status.isFinal else { return }
            let now = clock.now()
            let next = try commit {
                UploadRules.handle(&$0.entries[i], call: call, seq: seq, outcome: outcome, now: now, params: params)
            }
            if state.entries[i].status.isFinal { dropUnneededBodies(rideId) }
            guard next == .next else { return }
        }
    }

    private func sendDelete(_ rideId: String) async throws {
        let outcome = try await hand(rideId: rideId, call: .delete, seq: nil, ticket: nil)
        guard let i = index(of: rideId), state.entries[i].deletePending else { return }
        let now = clock.now()
        // Saved before the delete body goes: a kill in between must not leave a delete
        // owed that has nothing to send.
        let next = try commit { s in
            let next = UploadRules.handleDelete(&s.entries[i], outcome: outcome, now: now, params: params)
            if next == .done {
                s.deleteOrder.removeAll { $0 == rideId }
                // A ride the rider deleted is done for good: drop its code too. A ride given
                // up or refused keeps its delete body, since a later rider delete owes
                // another call (client.py), and delete_failed keeps the code for the form.
                if s.entries[i].status == .deleted { s.entries[i].rideSecret = nil }
            }
            return next
        }
        if next == .done { dropUnneededBodies(rideId) }
    }

    /// Hands the stored body over. A body that cannot be read (storage damaged) counts as
    /// no answer, so the ride backs off instead of sending anything else.
    private func hand(rideId: String, call: UploadCall, seq: Int?, ticket: Int?) async throws -> TransportOutcome {
        guard let body = try? store.body(rideId: rideId, call: call, seq: seq) else { return .noAnswer }
        let request = UploadRequest(call: call, rideId: rideId, seq: seq, body: body,
                                    bodyFile: store.bodyFile(rideId: rideId, call: call, seq: seq), ticket: ticket)
        return try await transport.send(request)
    }

    /// A final ride's chunk and finish bodies (filtered positions) go at once. Called
    /// after the state was saved; what cannot be removed now goes at the next start.
    private func dropUnneededBodies(_ rideId: String) {
        guard let e = entry(rideId), e.status.isFinal else { return }
        try? store.removeBodies(rideId: rideId, keepDelete: e.needsDeleteBody)
    }

    private func index(of rideId: String) -> Int? { state.entries.firstIndex { $0.rideId == rideId } }

    private func entry(_ rideId: String) -> QueueEntry? { index(of: rideId).map { state.entries[$0] } }

    /// Changes a copy, saves it, and only then takes it over. When the save throws, the
    /// queue in memory is what it was, which is what the file holds.
    private func commit<T>(_ change: (inout QueueState) throws -> T) throws -> T {
        var next = state
        let result = try change(&next)
        next.lastNow = max(next.lastNow, clock.now())
        next.clockOffset = clock.offset
        try store.saveState(next)
        state = next
        return result
    }
}
