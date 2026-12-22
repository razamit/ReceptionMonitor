import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import ReceptionRecorder
import Testing
@testable import ReceptionModel
@testable import ReceptionUpload

// Fault injection written by the W12 and W21 review (docs/reviews/W12-W21-review.md).
// Each test states the behaviour the review asks for: they failed on the reviewed code
// (main at fac8c5b) and pass since the fix round. Every test prints one line that starts
// with "OBSERVED" and says what the code did. The fakes are in FaultInjectionSupport.swift.

@Suite(.serialized) struct ReviewFaultInjectionTests {
    enum Step: Sendable {
        case run
        case delete
        case advance(Double)
    }

    /// The rider's story, one ride of two chunks. In every script the rider presses Delete.
    static let scripts: [(name: String, lostChunk1Once: Bool, steps: [Step])] = [
        ("delete in the middle of an upload", true, [.run, .delete, .run]),
        ("delete after the upload", false, [.run, .delete, .run]),
        ("given up after 31 days, then delete", true, [.run, .advance(31 * 86_400), .run, .run, .delete, .run]),
    ]

    static func transport(lostChunk1Once: Bool) -> WireTransport {
        WireTransport { r, attempt in
            lostChunk1Once && r.call == .chunk && r.seq == 1 && attempt == 1 ? .noAnswer : nil
        }
    }

    static func open(_ dir: URL, _ fuse: Fuse, _ transport: WireTransport, _ clock: ManualClock) throws
        -> (UploadQueue, FaultyStore) {
        transport.fuse = fuse
        let store = try FaultyStore(root: dir, fuse: fuse)
        return (try UploadQueue(store: store, transport: transport, clock: clock, params: UploadParams()), store)
    }

    static func status(_ q: UploadQueue, _ id: String) async -> QueuedRide? {
        await q.rides().first { $0.rideId == id }
    }

    /// Effects of a script without a fault, for choosing where to kill.
    static func effects(_ k: Int) async throws -> [String] {
        let s = scripts[k]
        let dir = TestSupport.tempDir("fi")
        defer { try? FileManager.default.removeItem(at: dir) }
        let clock = ManualClock()
        let transport = Self.transport(lostChunk1Once: s.lostChunk1Once)
        let ride = try UploadQueueTests.ride(chunks: 2)
        let (first, _) = try open(dir, Fuse(), transport, clock)
        try await first.enqueue(ride)
        let fuse = Fuse()
        let (q, _) = try open(dir, fuse, transport, clock)
        for step in s.steps {
            switch step {
            case .run: _ = await q.run()
            case .delete: try await q.userDelete(rideId: ride.rideId)
            case let .advance(t): clock.advance(t)
            }
        }
        return fuse.log
    }

    /// Plays a script with the app dying at one effect. After a death the app starts
    /// again; when the ride the rider deleted is still listed, the rider deletes it again.
    /// Then eight more days pass with a run a day against a healthy server.
    static func playWithKill(_ k: Int, _ mode: Fuse.Mode) async throws -> [String] {
        let s = scripts[k]
        let dir = TestSupport.tempDir("fi")
        defer { try? FileManager.default.removeItem(at: dir) }
        let clock = ManualClock()
        let transport = Self.transport(lostChunk1Once: s.lostChunk1Once)
        let ride = try UploadQueueTests.ride(chunks: 2)
        let id = ride.rideId
        let (first, _) = try open(dir, Fuse(), transport, clock)
        try await first.enqueue(ride)

        var fuse = Fuse(mode)
        var (q, _) = try open(dir, fuse, transport, clock)
        var asked = false
        var shownAt: Int?
        for step in s.steps {
            switch step {
            case .run: _ = await q.run()
            case .delete:
                asked = true
                try? await q.userDelete(rideId: id)
            case let .advance(t): clock.advance(t)
            }
            if fuse.dead {
                fuse = Fuse()
                (q, _) = try open(dir, fuse, transport, clock)
                if asked, await status(q, id)?.status != .deleted { try await q.userDelete(rideId: id) }
            }
            if asked, shownAt == nil, await status(q, id)?.status == .deleted { shownAt = transport.wire.count }
        }
        let tailFrom = transport.wire.count
        for _ in 0..<8 {
            clock.advance(86_400)
            _ = await q.run()
        }
        var bad: [String] = []
        let end = await status(q, id)
        if end?.status != .deleted { bad.append("ends \(end?.status.rawValue ?? "missing"), not deleted") }
        if end?.deletePending == true {
            let tried = transport.wire[tailFrom...].filter { $0.call == .delete }.count
            bad.append("delete still owed after 8 days of daily runs (\(tried) delete calls sent in them)")
        }
        if transport.held.contains(id) { bad.append("the server still holds the ride") }
        if let shownAt {
            let after = transport.wire[shownAt...].filter { $0.call != .delete }
            if !after.isEmpty { bad.append("sent after it showed as deleted: \(after)") }
        } else {
            bad.append("never showed as deleted")
        }
        return bad
    }

    // MARK: process death at every effect (should-fix 10 and anything like it)

    /// The app is killed before and after every store write and every request of three
    /// rider stories. Whatever the kill point: the ride ends deleted, the delete call is
    /// not owed for good, the server does not hold the ride, and nothing but the delete
    /// call leaves the phone once My rides showed the ride as deleted.
    @Test func aKillAtAnyEffectStillEndsInACleanDelete() async throws {
        var bad: [String] = []
        var points = 0
        for k in Self.scripts.indices {
            let log = try await Self.effects(k)
            for n in 1...log.count {
                for mode in [Fuse.Mode.before(n), .after(n)] {
                    points += 1
                    let found = try await Self.playWithKill(k, mode)
                    if !found.isEmpty {
                        bad.append("\"\(Self.scripts[k].name)\", \(mode) (\(log[n - 1])): \(found.joined(separator: "; "))")
                    }
                }
            }
        }
        print("OBSERVED kill sweep: \(points) kill points, \(bad.count) end badly")
        bad.forEach { print("OBSERVED kill sweep: \($0)") }
        #expect(bad.isEmpty, "\(bad.count) of \(points) kill points end badly")
    }

    /// Should-fix 10 by itself: the app dies around the removal of the delete body. The
    /// reviewed code removed the body first and saved later; the fix saves first, so the
    /// order of effects is now answer, save, removal, and every kill point from the answer
    /// on must end clean.
    @Test func aKillRightAfterAConfirmedDeleteDoesNotLeaveADeleteOwedForGood() async throws {
        let log = try await Self.effects(1)
        let n = try #require(log.lastIndex(of: "removeBodies")) + 1
        #expect(log[n - 2] == "save")
        #expect(log[n - 3] == "send delete")
        for mode in [Fuse.Mode.after(n - 2), .before(n - 1), .after(n - 1), .before(n), .after(n)] {
            let found = try await Self.playWithKill(1, mode)
            print("OBSERVED \(mode) around the delete answer: \(found.isEmpty ? "clean" : found.joined(separator: "; "))")
            #expect(found.isEmpty)
        }
    }

    // MARK: full disk (blocker B2)

    /// B2 as the review describes it: a chunk is out, the rider presses Delete, the state
    /// cannot be saved. The delete must fail loudly: the ride is not shown as deleted, or,
    /// when it is, it is never sent again. The request in flight is cancelled either way.
    @Test func aDeleteThatCannotBeSavedIsNotShownAsDoneAndTheRideDoesNotComeBack() async throws {
        let dir = TestSupport.tempDir("fi")
        defer { try? FileManager.default.removeItem(at: dir) }
        let clock = ManualClock()
        let transport = UploadQueueTests.ScriptedTransport(UploadQueueTests.healthy)
        transport.holdWhen { $0.call == .chunk && $0.seq == 0 }
        let store = try FaultyStore(root: dir)
        let queue = try UploadQueue(store: store, transport: transport, clock: clock, params: UploadParams())
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        async let first = queue.run()
        await transport.waitForHeld()

        store.diskFull(fromSave: store.saves + 1)
        var threw = false
        do { try await queue.userDelete(rideId: ride.rideId) } catch { threw = true }
        let shown = try #require(await queue.rides().first)
        let cancelled = transport.cancelled
        transport.release()
        let firstResult = await first

        // The app is started again later, with room on the disk.
        let wire = WireTransport()
        let (reopened, _) = try Self.open(dir, Fuse(), wire, clock)
        for _ in 0..<3 {
            clock.advance(86_400)
            _ = await reopened.run()
        }
        let end = try #require(await reopened.rides().first)
        print("OBSERVED full disk during Delete: userDelete threw \(threw); My rides then showed "
            + "\(shown.status.rawValue) (delete owed \(shown.deletePending)); cancel calls \(cancelled.count); "
            + "the run ended \(firstResult); after a restart the phone sent \(wire.wire) and shows "
            + "\(end.status.rawValue); server holds the ride: \(wire.held.contains(ride.rideId))")
        #expect(threw, "the failure reaches the caller")
        if shown.status == .deleted {
            #expect(wire.wire.allSatisfy { $0.call == .delete }, "shown as deleted, then sent: \(wire.wire)")
            #expect(end.status == .deleted)
            #expect(!wire.held.contains(ride.rideId))
        }
        #expect(cancelled == [ride.rideId], "the request in flight is cancelled even when the save fails")
    }

    /// The same without a request in flight, for every state save of the three stories:
    /// the disk is full from that save until the app is started again. What My rides
    /// showed as deleted must stay deleted, must not be sent, and must not stay on the
    /// server; a delete that threw must not be shown as done.
    @Test func aFullDiskAtAnySaveNeverShowsADeleteThatDoesNotHold() async throws {
        var bad: [String] = []
        var points = 0
        for (k, s) in Self.scripts.enumerated() {
            let saves = try await Self.effects(k).filter { $0 == "save" }.count
            for n in 1...saves {
                points += 1
                let dir = TestSupport.tempDir("fi")
                defer { try? FileManager.default.removeItem(at: dir) }
                let clock = ManualClock()
                let transport = Self.transport(lostChunk1Once: s.lostChunk1Once)
                let ride = try UploadQueueTests.ride(chunks: 2)
                let id = ride.rideId
                let (first, _) = try Self.open(dir, Fuse(), transport, clock)
                try await first.enqueue(ride)
                let (q, store) = try Self.open(dir, Fuse(), transport, clock)
                store.diskFull(fromSave: n)
                var threw = false
                var shownAt: Int?
                var asked = false
                for step in s.steps {
                    switch step {
                    case .run: _ = await q.run()
                    case .delete:
                        asked = true
                        do { try await q.userDelete(rideId: id) } catch { threw = true }
                    case let .advance(t): clock.advance(t)
                    }
                    if asked, shownAt == nil, await Self.status(q, id)?.status == .deleted {
                        shownAt = transport.wire.count
                    }
                }
                // Restart with room on the disk. A rider who saw the ride still listed deletes again.
                let (again, _) = try Self.open(dir, Fuse(), transport, clock)
                if shownAt == nil { try await again.userDelete(rideId: id) }
                for _ in 0..<8 {
                    clock.advance(86_400)
                    _ = await again.run()
                }
                let end = await Self.status(again, id)
                var found: [String] = []
                if threw, shownAt != nil { found.append("userDelete threw but the ride showed as deleted") }
                if let shownAt {
                    let after = transport.wire[shownAt...].filter { $0.call != .delete }
                    if !after.isEmpty { found.append("sent after it showed as deleted: \(after)") }
                }
                if end?.status != .deleted { found.append("ends \(end?.status.rawValue ?? "missing") after the restart") }
                if end?.deletePending == true { found.append("delete still owed after 8 days") }
                if transport.held.contains(id) { found.append("the server still holds the ride") }
                if !found.isEmpty {
                    bad.append("\"\(s.name)\", disk full from save \(n) of \(saves): \(found.joined(separator: "; "))")
                }
            }
        }
        print("OBSERVED full disk sweep: \(points) points, \(bad.count) end badly")
        bad.forEach { print("OBSERVED full disk sweep: \($0)") }
        #expect(bad.isEmpty, "\(bad.count) of \(points) points end badly")
    }

    // MARK: bodies of final rides (should-fix 9)

    /// Once a ride is uploaded, refused or given up, its chunk and finish bodies (filtered
    /// positions) are no longer needed and go. The delete body may stay.
    @Test func finalRidesKeepNoChunkOrFinishBody() async throws {
        var left: [String] = []
        for (name, code) in [("uploaded", 200), ("rejected by 400", 400), ("expired", 503)] {
            let dir = TestSupport.tempDir("fi")
            defer { try? FileManager.default.removeItem(at: dir) }
            let clock = ManualClock()
            let transport = UploadQueueTests.ScriptedTransport { r in
                code == 200 || (code == 503 && r.call == .chunk && r.seq == 0) ? UploadQueueTests.healthy(r)
                    : UploadQueueTests.answer(code)
            }
            let queue = try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport, clock: clock)
            let ride = try UploadQueueTests.ride(chunks: 2)
            try await queue.enqueue(ride)
            _ = await queue.run()
            if code == 503 {
                clock.advance(31 * 86_400)
                _ = await queue.run()
            }
            let status = try #require(await queue.rides().first).status
            #expect(status.isFinal, "\(name): \(status.rawValue)")
            let folder = dir.appendingPathComponent(ride.rideId).path
            let files = ((try? FileManager.default.contentsOfDirectory(atPath: folder)) ?? []).sorted()
            let bodies = files.filter { $0 != "delete.json.gz" }
            if !bodies.isEmpty { left.append("\(name) (\(status.rawValue)): \(bodies)") }
        }
        print("OBSERVED bodies of final rides: \(left.isEmpty ? "none left" : left.joined(separator: "; "))")
        #expect(left.isEmpty)
    }

    // MARK: 429 and no network around a delete

    /// A delete call that meets 429, then no network, then 200: it waits the longer of the
    /// backoff step and Retry-After, sends nothing else for the ride, and ends confirmed.
    @Test func aDeleteThrough429AndNoNetworkWaitsAndEndsConfirmed() async throws {
        let dir = TestSupport.tempDir("fi")
        defer { try? FileManager.default.removeItem(at: dir) }
        let clock = ManualClock()
        let transport = WireTransport { r, attempt in
            guard r.call == .delete else { return nil }
            switch attempt {
            case 1: return UploadQueueTests.answer(429, #"{"status":"rate_limited","retry_after_s":7200}"#)
            case 2: return .noAnswer
            default: return nil
            }
        }
        let (queue, _) = try Self.open(dir, Fuse(), transport, clock)
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        _ = await queue.run()
        #expect(transport.held.contains(ride.rideId))
        try await queue.userDelete(rideId: ride.rideId)
        let before = transport.wire.count
        _ = await queue.run()  // 429, wait two hours
        clock.advance(7199)
        _ = await queue.run()
        #expect(transport.wire.count == before + 1, "nothing before Retry-After is over")
        clock.advance(1)
        _ = await queue.run()  // no network
        let steps = UploadParams().retryBackoffS
        clock.advance(steps[min(1, steps.count - 1)] - 1)
        _ = await queue.run()
        #expect(transport.wire.count == before + 2, "nothing before the second backoff step is over")
        let waiting = try #require(await queue.rides().first)
        #expect(waiting.status == .deleted && waiting.deletePending)
        clock.advance(1)
        _ = await queue.run()
        let end = try #require(await queue.rides().first)
        print("OBSERVED delete through 429 and no network: sent \(transport.wire[before...]), ends "
            + "\(end.status.rawValue), owed \(end.deletePending), server holds \(transport.held.contains(ride.rideId))")
        #expect(transport.wire[before...].allSatisfy { $0.call == .delete })
        #expect(transport.wire.count == before + 3)
        #expect(end.status == .deleted && !end.deletePending && end.rideSecret == nil)
        #expect(!transport.held.contains(ride.rideId))
    }

    // MARK: a delete between handing a request over and the transport starting it

    /// A transport that, like both real ones, knows a request only once its task exists.
    /// `cancel` reaches tasks that exist; a request still on its way in is stopped by the
    /// `UploadStopList` that both real transports use.
    final class LateStartTransport: UploadTransport, @unchecked Sendable {
        private let lock = NSLock()
        private var entered: CheckedContinuation<Void, Never>?
        private var isEntered = false
        private var gate: CheckedContinuation<Void, Never>?
        private var _wire: [WireTransport.Sent] = []
        private var _cancelCalls = 0
        private var slowFirst = true
        private let stops = UploadStopList()

        var wire: [WireTransport.Sent] { lock.withLock { _wire } }
        var cancelCalls: Int { lock.withLock { _cancelCalls } }

        /// Waits until the first request was handed over and has not started yet.
        func waitForHandover() async {
            await withCheckedContinuation { c in
                let now = lock.withLock { () -> Bool in
                    if isEntered { return true }
                    entered = c
                    return false
                }
                if now { c.resume() }
            }
        }

        func start() {
            lock.withLock { () -> CheckedContinuation<Void, Never>? in
                defer { gate = nil }
                return gate
            }?.resume()
        }

        func send(_ request: UploadRequest) async throws -> TransportOutcome {
            let ticket = request.ticket ?? stops.ticket()
            let slow = lock.withLock { () -> Bool in
                defer { slowFirst = false }
                return slowFirst
            }
            if slow {
                // The stretch before the task exists (BackgroundUploadTransport: `await session.allTasks`).
                await withCheckedContinuation { c in
                    let waiter = lock.withLock { () -> CheckedContinuation<Void, Never>? in
                        gate = c
                        isEntered = true
                        defer { entered = nil }
                        return entered
                    }
                    waiter?.resume()
                }
            }
            let started = stops.start(request, ticket: ticket) {
                lock.withLock {
                    _wire.append(WireTransport.Sent(call: request.call, rideId: request.rideId, seq: request.seq))
                }
            }
            return started ? UploadQueueTests.healthy(request) : .noAnswer
        }

        func cancel(rideId: String) async {
            stops.stop(rideId: rideId)
            lock.withLock { _cancelCalls += 1 }  // no task of the ride exists yet: nothing to cancel
        }

        func cancelUploads() async { stops.stopUploads() }
        func uploadTicket() -> Int { stops.ticket() }
    }

    /// The rider's Delete lands after the queue handed chunk 0 over and before the
    /// transport made its task. After `userDelete` returned, no chunk may leave the phone.
    @Test func noChunkLeavesAfterADeleteThatCameBeforeTheRequestStarted() async throws {
        let dir = TestSupport.tempDir("fi")
        defer { try? FileManager.default.removeItem(at: dir) }
        let transport = LateStartTransport()
        let queue = try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport,
                                    clock: ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        async let first = queue.run()
        await transport.waitForHandover()
        try await queue.userDelete(rideId: ride.rideId)
        let shown = try #require(await queue.rides().first)
        transport.start()
        _ = await first
        print("OBSERVED delete before the request started: My rides showed \(shown.status.rawValue), cancel calls "
            + "\(transport.cancelCalls), then left the phone: \(transport.wire)")
        #expect(shown.status == .deleted)
        #expect(transport.wire.filter { $0.call != .delete }.isEmpty, "left after the delete: \(transport.wire)")
    }

    /// The same order at the portable URLSession transport: the queue never sends a chunk
    /// or finish of a ride again once it called `cancel` for it, so the transport can
    /// refuse them. Today a chunk handed over after `cancel` goes out.
    @Test func theHTTPTransportSendsNoChunkOfARideAfterItsCancel() async throws {
        StubProtocol.reset()
        let config = URLSessionConfiguration.ephemeral
        config.protocolClasses = [StubProtocol.self]
        let endpoint = try #require(IngestEndpoint(baseURL: "https://ingest.invalid/functions/v1/ingest"))
        let transport = HTTPUploadTransport(endpoint: endpoint, session: URLSession(configuration: config))
        await transport.cancel(rideId: "ride-1")
        let chunk = try await transport.send(UploadRequest(call: .chunk, rideId: "ride-1", seq: 0,
                                                           body: Data("x".utf8), bodyFile: nil))
        let afterChunk = StubProtocol.paths
        let delete = try await transport.send(UploadRequest(call: .delete, rideId: "ride-1", seq: nil,
                                                            body: Data("x".utf8), bodyFile: nil))
        print("OBSERVED HTTP transport after cancel: the chunk gave \(chunk), requests made \(afterChunk); "
            + "the delete gave \(delete), requests made \(StubProtocol.paths)")
        #expect(afterChunk.isEmpty, "a chunk went out after cancel: \(afterChunk)")
        #expect(chunk == .noAnswer)
        #expect(StubProtocol.paths.last?.hasSuffix("/v1/delete") == true, "the delete call still goes out")
    }

    // MARK: a delete of another ride while a request is out

    /// Ride B is deleted while ride A's chunk is out: B is never sent and owes no delete
    /// call, A carries on.
    @Test func deletingAWaitingRideDuringARunSendsNothingOfIt() async throws {
        let dir = TestSupport.tempDir("fi")
        defer { try? FileManager.default.removeItem(at: dir) }
        let transport = UploadQueueTests.ScriptedTransport(UploadQueueTests.healthy)
        transport.holdWhen { $0.call == .chunk && $0.seq == 0 }
        let queue = try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport,
                                    clock: ManualClock())
        let a = try UploadQueueTests.ride(chunks: 2)
        let b = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(a)
        try await queue.enqueue(b)
        async let first = queue.run()
        await transport.waitForHeld()
        try await queue.userDelete(rideId: b.rideId)
        transport.release()
        #expect(await first == .done)
        _ = await queue.run()
        let rides = await queue.rides()
        print("OBSERVED delete of a waiting ride during a run: \(rides.map { $0.status.rawValue }), "
            + "requests of B: \(transport.sent.filter { $0.rideId == b.rideId }.count)")
        #expect(rides.map(\.status) == [.uploaded, .deleted])
        #expect(!rides[1].deletePending)
        #expect(transport.sent.allSatisfy { $0.rideId == a.rideId })
    }
}
