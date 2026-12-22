import Foundation
import ReceptionRecorder
import Testing
@testable import ReceptionModel
@testable import ReceptionUpload

// Written by the W12 and W21 review, S3 (docs/reviews/W12-W21-review.md, "Mutation run").
// Each test pins one queue rule that the existing tests and the model cases let change
// unnoticed. All of them pass on main at fac8c5b; each fails when its rule is broken.

/// Holds its first request until `cancel` is called, then answers it 200 all the same:
/// the answer was already on its way when the rider pressed Delete.
final class AnswerAfterCancelTransport: UploadTransport, @unchecked Sendable {
    private let lock = NSLock()
    private var waiting: CheckedContinuation<Void, Never>?
    private var started: CheckedContinuation<Void, Never>?
    private var isOut = false
    private(set) var sent: [UploadRequest] = []

    func send(_ request: UploadRequest) async throws -> TransportOutcome {
        let first = lock.withLock { () -> Bool in
            sent.append(request)
            return sent.count == 1
        }
        if first {
            await withCheckedContinuation { c in
                let s = lock.withLock { () -> CheckedContinuation<Void, Never>? in
                    waiting = c
                    isOut = true
                    defer { started = nil }
                    return started
                }
                s?.resume()
            }
        }
        return UploadQueueTests.healthy(request)
    }

    func waitUntilOut() async {
        await withCheckedContinuation { c in
            let ready = lock.withLock { () -> Bool in
                if isOut { return true }
                started = c
                return false
            }
            if ready { c.resume() }
        }
    }

    func cancel(rideId: String) async {
        lock.withLock { () -> CheckedContinuation<Void, Never>? in
            defer { waiting = nil }
            return waiting
        }?.resume()
    }
}

@Suite struct ReviewMutationKillTests {
    typealias Scripted = UploadQueueTests.ScriptedTransport
    static let day: Double = 86_400

    static func open(_ transport: any UploadTransport, _ clock: ManualClock) throws -> UploadQueue {
        try UploadQueue(directory: TestSupport.tempDir(), protection: NoStorageProtection(), transport: transport,
                        clock: clock)
    }

    static func deletes(_ t: Scripted) -> [String] { t.sent.filter { $0.call == .delete }.map(\.rideId) }

    // MARK: owing a delete

    /// Mutant 3: a rider delete of a ride whose delete is already owed must not start the wait again.
    @Test func aRiderDeleteOfARideThatAlreadyOwesItsDeleteKeepsTheRetryTime() async throws {
        var mode = 0
        let transport = Scripted { r in
            switch mode {
            case 0: return .noAnswer
            case 1: return UploadQueueTests.answer(503, #"{"status":"unavailable","retry_after_s":7200}"#)
            default: return UploadQueueTests.healthy(r)
            }
        }
        let clock = ManualClock()
        let queue = try Self.open(transport, clock)
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        clock.advance(31 * Self.day)
        _ = await queue.run()  // given up, the delete is owed
        mode = 1
        _ = await queue.run()
        #expect(Self.deletes(transport).count == 1)
        try await queue.userDelete(rideId: ride.rideId)
        clock.advance(60)
        _ = await queue.run()
        #expect(Self.deletes(transport).count == 1, "the server asked for two hours")
        clock.advance(7200)
        mode = 2
        _ = await queue.run()
        #expect(Self.deletes(transport).count == 2)
        #expect(await queue.rides().first?.deletePending == false)
    }

    /// Mutant 5: nothing of the ride ever left the phone, so no delete call (it would name the ride to the server).
    @Test func aRideGivenUpBeforeAnyChunkWasHandedOverOwesNoDelete() async throws {
        let transport = Scripted(UploadQueueTests.healthy)
        let clock = ManualClock()
        let queue = try Self.open(transport, clock)
        try await queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        clock.advance(31 * Self.day)
        _ = await queue.run()
        _ = await queue.run()
        let r = try #require(await queue.rides().first)
        #expect(r.status == .rejected && r.reason == "expired" && !r.deletePending)
        #expect(transport.sent.isEmpty)
    }

    /// Mutant 76: a later delete call of the same ride starts from the first retry step.
    @Test func aSecondDeleteCallStartsItsBackoffFromTheFirstStep() async throws {
        var answers = false
        let transport = Scripted { r in answers ? UploadQueueTests.healthy(r) : .noAnswer }
        let clock = ManualClock()
        let queue = try Self.open(transport, clock)
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        clock.advance(31 * Self.day)
        _ = await queue.run()  // given up, owes a delete
        _ = await queue.run()  // delete: no answer, first step
        clock.advance(60)
        answers = true
        _ = await queue.run()  // delete confirmed
        #expect(await queue.rides().first?.deletePending == false)
        try await queue.userDelete(rideId: ride.rideId)  // one more call (client.py)
        answers = false
        _ = await queue.run()
        #expect(Self.deletes(transport).count == 3)
        let now = await queue.now()
        let due = await queue.nextDueAt()
        #expect(due == now + 60)
    }

    // MARK: a delete while a request is out

    /// Mutant 10: the request was answered 200 although the rider's delete cancelled it.
    @Test func anAnswerThatComesAfterTheCancelChangesNothing() async throws {
        let transport = AnswerAfterCancelTransport()
        let queue = try Self.open(transport, ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        async let first = queue.run()
        await transport.waitUntilOut()
        try await queue.userDelete(rideId: ride.rideId)
        #expect(await first == .done)
        #expect(transport.sent.map(\.call) == [.chunk])
        let state = try #require(await queue.rides().first)
        #expect(state.status == .deleted && state.deletePending)
        #expect(await queue.run() == .done)
        #expect(transport.sent.map(\.call) == [.chunk, .delete])
        let after = try #require(await queue.rides().first)
        #expect(after.status == .deleted && !after.deletePending)
    }

    // MARK: delete answers

    /// Mutants 24 and 25: 404 and 410 mean the server holds no such ride. The model cases never answer a delete so.
    @Test(arguments: [404, 410]) func aDeleteAnswered404Or410IsDone(code: Int) async throws {
        let transport = Scripted { r in r.call == .delete ? UploadQueueTests.answer(code) : UploadQueueTests.healthy(r) }
        let queue = try Self.open(transport, ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        try await queue.userDelete(rideId: ride.rideId)
        _ = await queue.run()
        let r = try #require(await queue.rides().first)
        #expect(r.status == .deleted && r.reason == "user" && !r.deletePending && r.rideSecret == nil)
    }

    /// Mutant 48: owed deletes go out in the order they became owed, not in queue order.
    @Test func owedDeletesGoOutInTheOrderTheyBecameOwed() async throws {
        let transport = Scripted(UploadQueueTests.healthy)
        let queue = try Self.open(transport, ManualClock())
        let a = try UploadQueueTests.ride(chunks: 1)
        let b = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(a)
        try await queue.enqueue(b)
        _ = await queue.run()
        try await queue.userDelete(rideId: b.rideId)
        try await queue.userDelete(rideId: a.rideId)
        _ = await queue.run()
        #expect(Self.deletes(transport) == [b.rideId, a.rideId])
    }

    /// Mutant 71: the wake time must include the retry of an owed delete, or it waits for the rider to open the app.
    @Test func theNextDueTimeIncludesTheRetryOfAnOwedDelete() async throws {
        let transport = Scripted { r in r.call == .delete ? .noAnswer : UploadQueueTests.healthy(r) }
        let queue = try Self.open(transport, ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        try await queue.userDelete(rideId: ride.rideId)
        _ = await queue.run()
        let now = await queue.now()
        let due = await queue.nextDueAt()
        #expect(due == now + 60)
    }

    // MARK: giving up

    /// Mutant 41: a ride is given up when it is older than the limit, not at the limit.
    @Test func aRideExactlyAtTheAgeLimitIsStillTried() async throws {
        var code: Int? = nil
        let transport = Scripted { _ in code.map { UploadQueueTests.answer($0) } ?? .noAnswer }
        let clock = ManualClock()
        let queue = try Self.open(transport, clock)
        try await queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        clock.advance(30 * Self.day)
        _ = await queue.run()
        #expect(transport.sent.count == 1)
        #expect(await queue.rides()[0].status == .queued)
        clock.advance(1)
        _ = await queue.run()
        #expect(await queue.rides()[0].status == .rejected)

        try await queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        code = 500
        _ = await queue.run()
        clock.advance(14 * Self.day)
        _ = await queue.run()
        #expect(await queue.rides()[1].status == .queued, "at 14 days exactly")
        clock.advance(1)
        _ = await queue.run()
        #expect(await queue.rides()[1].status == .rejected)
    }

    /// Mutant 43: a ride given up while it waited for an app update sends its delete without an update.
    @Test func aRideGivenUpWhileWaitingForAnUpdateSendsItsDelete() async throws {
        var code = 426
        let transport = Scripted { r in code == 200 ? UploadQueueTests.healthy(r) : UploadQueueTests.answer(code) }
        let clock = ManualClock()
        let queue = try Self.open(transport, clock)
        try await queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        _ = await queue.run()
        #expect(await queue.rides()[0].waitingUpdate)
        clock.advance(31 * Self.day)
        _ = await queue.run()
        let r = await queue.rides()[0]
        #expect(r.status == .rejected && !r.waitingUpdate && r.deletePending)
        code = 200
        _ = await queue.run()
        #expect(Self.deletes(transport).count == 1)
        #expect(await queue.rides()[0].deletePending == false)
    }

    // MARK: the wake time

    /// Mutant 73: a ride that waits for an app update asks for no wake.
    @Test func aRideWaitingForAnUpdateAsksForNoWake() async throws {
        let transport = Scripted { _ in UploadQueueTests.answer(426) }
        let queue = try Self.open(transport, ManualClock())
        try await queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        _ = await queue.run()
        #expect(await queue.nextDueAt() == nil)
    }
}

/// Should-fix 13 of the review: a Retry-After of more than a day is read as a day, as on
/// Android. Failed on main at fac8c5b, which took any value as it came.
@Suite struct ReviewRetryAfterTests {
    @Test(arguments: ["999999999", "inf"])
    func aRetryAfterFromTheNetworkNeverHoldsADeleteLongerThanADay(header: String) async throws {
        let transport = UploadQueueTests.ScriptedTransport { r in
            r.call == .delete ? UploadQueueTests.answer(503, "{}", header: header) : UploadQueueTests.healthy(r)
        }
        let queue = try ReviewMutationKillTests.open(transport, ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        try await queue.userDelete(rideId: ride.rideId)
        _ = await queue.run()
        let now = await queue.now()
        let due = try #require(await queue.nextDueAt())
        print("OBSERVED Retry-After \(header) on a delete call: the next try is in \(due - now) s")
        #expect(due - now <= 86_400)
    }

    @Test func retryAfterIsCappedAndNonsenseCountsAsMissing() {
        func wait(_ header: String?, _ body: String = "{}") -> Double {
            ParsedAnswer(status: 503, body: Data(body.utf8), retryAfterHeader: header).retryAfterS
        }
        #expect(wait("120") == 120)
        #expect(wait("86401") == 86_400)
        for bad in ["inf", "-inf", "nan", "-5", "soon", ""] { #expect(wait(bad) == 0, "\(bad)") }
        #expect(wait("inf", #"{"retry_after_s":60}"#) == 60, "the other value still counts")
        #expect(wait(nil, #"{"retry_after_s":999999999}"#) == 86_400)
        #expect(wait(nil, #"{"retry_after_s":-60}"#) == 0)
    }
}
