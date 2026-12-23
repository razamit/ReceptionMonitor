import Foundation
import ReceptionRecorder
import Testing
@testable import ReceptionModel
@testable import ReceptionUpload

/// Queue behaviour the model scripts do not reach: a rider delete while a request is out,
/// reboots, the Retry-After header, storage protection and body cleanup.
@Suite struct UploadQueueTests {
    static func ride(chunks: Int = 2) throws -> PreparedRide {
        var rng = SystemRandomNumberGenerator()
        let id = RideIdentity.make(using: &rng)
        let p = ChunkBuilderTests.packaged(chunks * 500 - 10)
        return try ChunkBuilder.build(p, template: TestSupport.template, identity: id)
    }

    static func answer(_ code: Int, _ body: String = "{}", header: String? = nil) -> TransportOutcome {
        .answered(status: code, body: Data(body.utf8), retryAfterHeader: header)
    }

    /// A transport whose answers come from a closure, and that can hold a request until
    /// the test lets it go.
    final class ScriptedTransport: UploadTransport, @unchecked Sendable {
        private let lock = NSLock()
        private var answers: (UploadRequest) -> TransportOutcome
        private var hold: ((UploadRequest) -> Bool)?
        private var held: CheckedContinuation<Void, Never>?
        private var heldStopped = false
        private var heldStarted: CheckedContinuation<Void, Never>?
        private(set) var sent: [UploadRequest] = []
        private(set) var cancelled: [String] = []

        init(_ answers: @escaping (UploadRequest) -> TransportOutcome) { self.answers = answers }

        func holdWhen(_ rule: @escaping (UploadRequest) -> Bool) { lock.withLock { hold = rule } }

        /// Waits until a held request has been handed over.
        func waitForHeld() async {
            await withCheckedContinuation { c in
                let ready = lock.withLock { () -> Bool in
                    if held != nil { return true }
                    heldStarted = c
                    return false
                }
                if ready { c.resume() }
            }
        }

        func release() { lock.withLock { () -> CheckedContinuation<Void, Never>? in
            defer { held = nil }
            return held
        }?.resume() }

        func send(_ request: UploadRequest) async throws -> TransportOutcome {
            let (rule, answer) = lock.withLock { () -> (Bool, TransportOutcome) in
                sent.append(request)
                return (hold?(request) ?? false, answers(request))
            }
            if rule {
                await withCheckedContinuation { c in
                    let started = lock.withLock { () -> CheckedContinuation<Void, Never>? in
                        held = c
                        hold = nil
                        defer { heldStarted = nil }
                        return heldStarted
                    }
                    started?.resume()
                }
                let wasCancelled = lock.withLock { () -> Bool in
                    defer { heldStopped = false }
                    return heldStopped || cancelled.contains(request.rideId)
                }
                return wasCancelled ? .noAnswer : answer
            }
            return answer
        }

        func cancel(rideId: String) async {
            let c = lock.withLock { () -> CheckedContinuation<Void, Never>? in
                cancelled.append(rideId)
                defer { held = nil }
                return held
            }
            c?.resume()
        }

        /// Tests hold only chunks and finishes, so whatever is held is an upload.
        func cancelUploads() async {
            let c = lock.withLock { () -> CheckedContinuation<Void, Never>? in
                defer { held = nil }
                if held != nil { heldStopped = true }
                return held
            }
            c?.resume()
        }
    }

    static func healthy(_ r: UploadRequest) -> TransportOutcome {
        switch r.call {
        case .chunk: return answer(200, #"{"status":"stored"}"#)
        case .finish: return answer(200, #"{"status":"accepted","release_not_before":"2027-01-18"}"#)
        case .delete: return answer(200, #"{"status":"deleted"}"#)
        }
    }

    /// The plan: a delete cancels the ride's requests in flight first, then sends the
    /// delete call; no chunk goes out after it.
    @Test func riderDeleteDuringAnUploadCancelsAndSendsNothingMore() async throws {
        let transport = ScriptedTransport(Self.healthy)
        transport.holdWhen { $0.call == .chunk && $0.seq == 0 }
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: transport, clock: ManualClock())
        let ride = try Self.ride()
        try await queue.enqueue(ride)
        async let first = queue.run()
        await transport.waitForHeld()
        try await queue.userDelete(rideId: ride.rideId)
        #expect(await first == .done)
        #expect(transport.cancelled == [ride.rideId])
        #expect(transport.sent.map(\.call) == [.chunk])
        let state = try #require(await queue.rides().first)
        #expect(state.status == .deleted && state.deletePending)
        #expect(await queue.run() == .done)
        #expect(transport.sent.map(\.call) == [.chunk, .delete])
        let after = try #require(await queue.rides().first)
        #expect(after.status == .deleted && !after.deletePending && after.rideSecret == nil)
    }

    /// A run asked for while one is going on is done by the running one.
    @Test func overlappingRunsCoalesce() async throws {
        let transport = ScriptedTransport(Self.healthy)
        transport.holdWhen { $0.call == .finish }
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: transport, clock: ManualClock())
        try await queue.enqueue(try Self.ride(chunks: 1))
        async let first = queue.run()
        await transport.waitForHeld()
        try await queue.enqueue(try Self.ride(chunks: 1))
        #expect(await queue.run() == .coalesced)
        transport.release()
        #expect(await first == .done)
        #expect(await queue.rides().map(\.status) == [.uploaded, .uploaded])
        #expect(transport.sent.map(\.call) == [.chunk, .finish, .chunk, .finish])
    }

    /// The longer of the backoff step and Retry-After wins; the header counts too.
    @Test func retryAfterHeaderIsHonoured() async throws {
        var first = true
        let transport = ScriptedTransport { r in
            if r.call == .chunk && first {
                first = false
                return Self.answer(429, #"{"status":"rate_limited","retry_after_s":120}"#, header: "3600")
            }
            return Self.healthy(r)
        }
        let clock = ManualClock()
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: transport, clock: clock)
        try await queue.enqueue(try Self.ride(chunks: 1))
        _ = await queue.run()
        let t0 = await queue.now()
        #expect(await queue.nextDueAt() == t0 + 3600)
        clock.advance(3599)
        _ = await queue.run()
        #expect(transport.sent.count == 1)
        clock.advance(1)
        _ = await queue.run()
        #expect(await queue.rides().first?.status == .uploaded)
    }

    /// After a reboot the monotonic clock starts near zero; queue time carries on from
    /// the last save, so a pending retry is not pushed back by the clock's restart.
    @Test func rebootKeepsQueueTimeMoving() async throws {
        let dir = TestSupport.tempDir()
        let transport = ScriptedTransport { _ in .noAnswer }
        let clock = ManualClock(mono: 900_000)
        let queue = try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport, clock: clock)
        try await queue.enqueue(try Self.ride(chunks: 1))
        _ = await queue.run()
        let due = try #require(await queue.nextDueAt())
        let before = await queue.now()
        clock.reboot(to: 20)
        let reopened = try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport,
                                       clock: clock)
        #expect(await reopened.now() == before)
        #expect(await reopened.nextDueAt() == due)
        clock.advance(60)
        _ = await reopened.run()
        #expect(transport.sent.count == 2)
    }

    /// A wall clock change does nothing (the queue never reads it).
    @Test func wallClockJumpChangesNothing() async throws {
        let transport = ScriptedTransport { _ in .noAnswer }
        let clock = ManualClock()
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: transport, clock: clock)
        try await queue.enqueue(try Self.ride(chunks: 1))
        _ = await queue.run()
        clock.jumpWall(40 * 86_400)
        _ = await queue.run()
        #expect(transport.sent.count == 1)
        #expect(await queue.rides().first?.status == .queued)
    }

    /// The queue folder, the state file and every body file get the platform protection
    /// (excluded from backup on iOS).
    @Test func everyFileIsProtected() async throws {
        final class Spy: StorageProtection, @unchecked Sendable {
            let lock = NSLock()
            var dirs: Set<String> = []
            var files: Set<String> = []
            func protect(directory: URL) throws { lock.withLock { _ = dirs.insert(directory.lastPathComponent) } }
            func protect(file: URL) throws { lock.withLock { _ = files.insert(file.lastPathComponent) } }
        }
        let spy = Spy()
        let dir = TestSupport.tempDir()
        let queue = try UploadQueue(directory: dir, protection: spy, transport: ScriptedTransport(Self.healthy),
                                    clock: ManualClock())
        let ride = try Self.ride(chunks: 2)
        try await queue.enqueue(ride)
        #expect(spy.dirs == [dir.lastPathComponent, ride.rideId])
        #expect(spy.files == ["state.json", "chunk-0.json.gz", "chunk-1.json.gz", "finish.json.gz", "delete.json.gz"])
    }

    /// Bodies go once they are no longer needed; a folder left by a cut-short enqueue is
    /// removed at the next start.
    @Test func bodiesAreRemovedWhenDone() async throws {
        let dir = TestSupport.tempDir()
        let fm = FileManager.default
        try fm.createDirectory(at: dir.appendingPathComponent("orphan"), withIntermediateDirectories: true)
        let queue = try UploadQueue(directory: dir, protection: NoStorageProtection(),
                                    transport: ScriptedTransport(Self.healthy), clock: ManualClock())
        #expect(!fm.fileExists(atPath: dir.appendingPathComponent("orphan").path))
        let never = try Self.ride(chunks: 1)
        try await queue.enqueue(never)
        try await queue.userDelete(rideId: never.rideId)
        #expect(!fm.fileExists(atPath: dir.appendingPathComponent(never.rideId).path))
        let sent = try Self.ride(chunks: 1)
        try await queue.enqueue(sent)
        _ = await queue.run()
        try await queue.userDelete(rideId: sent.rideId)
        let left = try fm.contentsOfDirectory(atPath: dir.appendingPathComponent(sent.rideId).path)
        #expect(left == ["delete.json.gz"])
        _ = await queue.run()
        #expect(!fm.fileExists(atPath: dir.appendingPathComponent(sent.rideId).path))
    }

    /// The delete answer rules of client.py: 403 ends in delete_failed and keeps the code
    /// for the privacy page form; 426 waits for an update.
    @Test func deleteAnswerRules() async throws {
        var code = 403
        let transport = ScriptedTransport { r in r.call == .delete ? Self.answer(code) : Self.healthy(r) }
        let queue = try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(),
                                    transport: transport, clock: ManualClock())
        let a = try Self.ride(chunks: 1)
        try await queue.enqueue(a)
        _ = await queue.run()
        try await queue.userDelete(rideId: a.rideId)
        _ = await queue.run()
        let failed = try #require(await queue.rides().first)
        #expect(failed.status == .deleteFailed && failed.reason == "403" && failed.rideSecret == a.rideSecret)
        code = 426
        let b = try Self.ride(chunks: 1)
        try await queue.enqueue(b)
        _ = await queue.run()
        try await queue.userDelete(rideId: b.rideId)
        _ = await queue.run()
        let waiting = await queue.rides()[1]
        #expect(waiting.waitingUpdate && waiting.deletePending)
        code = 200
        _ = await queue.run()
        let stillWaiting = await queue.rides()[1]
        #expect(stillWaiting.deletePending)
        try await queue.appUpdated()
        _ = await queue.run()
        let done = await queue.rides()[1]
        #expect(!done.deletePending && done.status == .deleted)
    }

    /// B2 beyond the review's tests: once the disk has room again the same Delete works,
    /// and until then the ride keeps the state the file has.
    @Test func aDeleteThatFailedToSaveCanBeRepeated() async throws {
        let dir = TestSupport.tempDir()
        let store = try FaultyStore(root: dir)
        let transport = ScriptedTransport(Self.healthy)
        let queue = try UploadQueue(store: store, transport: transport, clock: ManualClock())
        let ride = try Self.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        store.diskFull(fromSave: store.saves + 1)
        await #expect(throws: FaultyStore.DiskFull.self) { try await queue.userDelete(rideId: ride.rideId) }
        await #expect(throws: FaultyStore.DiskFull.self) { try await queue.deleteRecording("some recording") }
        #expect(await queue.rides().first?.status == .uploaded)
        #expect(await queue.rides() == (try UploadQueue(store: store, transport: transport, clock: ManualClock()).rides()))
        store.diskFull(fromSave: nil)
        try await queue.userDelete(rideId: ride.rideId)
        _ = await queue.run()
        #expect(transport.sent.map(\.call) == [.chunk, .finish, .delete])
        #expect(await queue.rides().first?.deletePending == false)
    }

    /// An enqueue that cannot be saved leaves no body behind and can be repeated.
    @Test func anEnqueueThatFailsLeavesNothing() async throws {
        let dir = TestSupport.tempDir()
        let store = try FaultyStore(root: dir)
        let queue = try UploadQueue(store: store, transport: ScriptedTransport(Self.healthy), clock: ManualClock())
        let ride = try Self.ride(chunks: 1)
        store.diskFull(fromSave: 1)
        await #expect(throws: FaultyStore.DiskFull.self) { try await queue.enqueue([ride], recording: "r") }
        #expect(await queue.rides().isEmpty)
        #expect(!FileManager.default.fileExists(atPath: dir.appendingPathComponent(ride.rideId).path))
        store.diskFull(fromSave: nil)
        #expect(try await queue.enqueue([ride], recording: "r"))
    }
}
