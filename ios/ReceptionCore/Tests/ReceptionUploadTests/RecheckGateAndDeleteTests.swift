import Foundation
import ReceptionFakes
import ReceptionPrivacy
import ReceptionRecorder
import Testing
@testable import ReceptionModel
@testable import ReceptionUpload

// Re-check of the W21 iOS fix round (docs/reviews/W12-W21-review.md, "Re-check of the iOS
// fix round"). Written against 4277a7f and taken over by the second fix round. Every test
// prints a line that starts with "RECHECK". Two tests failed on 4277a7f and pass since:
// `aWithdrawalOnAFullDiskSurvivesARestart` (R1) and
// `noRequestStartsAfterStopUploadsReturned` (R3).

@Suite(.serialized) struct RecheckGateAndDeleteTests {
    typealias Rig = UploadCycleTests.Rig
    typealias Scripted = UploadQueueTests.ScriptedTransport

    // MARK: the gate before every request

    /// Two rides (3 chunks and 1 chunk, so 6 upload requests) and one owed delete. The gate
    /// closes when upload request number n was handed over, for every n: exactly n upload
    /// requests leave, the delete always leaves, no ride backs off, and a later open run
    /// sends the rest once.
    @Test func aGateThatClosesAfterAnyRequestLetsNoFurtherOneOut() async throws {
        var lines: [String] = []
        for n in 0...6 {
            let open = LockedBox(true)
            let armed = LockedBox(false)
            let count = LockedBox(0)
            let transport = Scripted { r in
                if armed.get(), r.call != .delete {
                    count.update { $0 += 1 }
                    if count.get() >= n { open.update { $0 = false } }
                }
                return UploadQueueTests.healthy(r)
            }
            let queue = try UploadQueue(directory: TestSupport.tempDir("recheck"), protection: NoStorageProtection(),
                                        transport: transport, clock: ManualClock())
            let gone = try UploadQueueTests.ride(chunks: 1)
            try await queue.enqueue(gone)
            #expect(await queue.run() == .done)
            try await queue.userDelete(rideId: gone.rideId)
            try await queue.enqueue(try UploadQueueTests.ride(chunks: 3))
            try await queue.enqueue(try UploadQueueTests.ride(chunks: 1))
            let before = transport.sent.count
            armed.update { $0 = true }
            open.update { $0 = n > 0 }
            #expect(await queue.run(mayUpload: { open.get() }) == .done)
            let now = transport.sent[before...]
            let uploads = now.filter { $0.call != .delete }.count
            lines.append("\(n): \(uploads) uploads, \(now.filter { $0.call == .delete }.count) delete")
            #expect(uploads == n, "gate closed after request \(n), \(uploads) left")
            #expect(now.filter { $0.call == .delete }.count == 1)
            if n < 6 { #expect(await queue.nextDueAt() == queue.now(), "no backoff (\(n))") }
            armed.update { $0 = false }
            #expect(await queue.run(mayUpload: { true }) == .done)
            #expect(transport.sent[before...].filter { $0.call != .delete }.count == 6, "each request once (\(n))")
            #expect(await queue.rides().map(\.status) == [.deleted, .uploaded, .uploaded])
        }
        print("RECHECK gate closing after request n: \(lines.joined(separator: "; "))")
    }

    /// Through the cycle: consent ends, or a recording starts, right when chunk 0 of a
    /// two chunk ride is answered. Chunk 1 and finish stay on the phone.
    @Test func consentOrARecordingBetweenTwoChunksStopsTheRide() async throws {
        for close in ["consent", "recording"] {
            let me = LockedBox<Rig?>(nil)
            let rig = try Rig { r in
                if r.call == .chunk, r.seq == 0 {
                    if close == "consent" { me.get()?.consent.update { $0 = false } } else {
                        me.get()?.recording.update { $0 = true }
                    }
                }
                return UploadQueueTests.healthy(r)
            }
            me.update { $0 = rig }
            try await rig.cycle.setEnabled(true)
            try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 2))
            await rig.cycle.runOnce()
            print("RECHECK \(close) closes after chunk 0: sent \(rig.transport.sent.map(\.key.count).count) request(s), "
                + "ride \(await rig.cycle.rides().map(\.status.rawValue))")
            #expect(rig.transport.sent.map(\.call) == [.chunk], "\(close)")
            #expect(await rig.cycle.rides().map(\.status) == [.uploading], "\(close)")
            me.update { $0 = nil }
        }
    }

    /// The rider switches off while chunk 0 is out: it is cancelled, nothing follows, no
    /// backoff. Switching on again sends the ride (it was recorded while the switch was on).
    @Test func switchingOffWhileAChunkIsOutCancelsIt() async throws {
        let rig = try Rig()
        try await rig.cycle.setEnabled(true)
        try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 2))
        rig.transport.holdWhen { $0.call == .chunk }
        async let first = rig.cycle.runOnce()
        await rig.transport.waitForHeld()
        try await rig.cycle.setEnabled(false)
        _ = await first
        #expect(rig.transport.sent.map(\.call) == [.chunk])
        #expect(await rig.cycle.rides().map(\.status) == [.queued])
        #expect(await rig.queue.nextDueAt() == rig.queue.now())
        await rig.cycle.runOnce()
        #expect(rig.transport.sent.map(\.call) == [.chunk])
        try await rig.cycle.setEnabled(true)
        await rig.cycle.runOnce()
        print("RECHECK switch off during chunk 0, then on: \(rig.transport.sent.map(\.call.rawValue))")
        #expect(await rig.cycle.rides().map(\.status) == [.uploaded])
    }

    // MARK: withdrawal while a run is in progress

    /// Chunk 0 of ride A is out and ride B waits when the rider withdraws. A's request is
    /// cancelled, both are dropped, only A owes a delete call, the run that was going on
    /// sends nothing more, and agreeing again sends neither.
    @Test func aWithdrawalDuringARunDropsBothRidesAndSendsOnlyTheDelete() async throws {
        let rig = try Rig()
        try await rig.cycle.setEnabled(true)
        let a = try UploadQueueTests.ride(chunks: 2)
        let b = try UploadQueueTests.ride(chunks: 1)
        try await rig.queue.enqueue(a)
        try await rig.queue.enqueue(b)
        rig.transport.holdWhen { $0.call == .chunk }
        async let first = rig.cycle.runOnce()
        await rig.transport.waitForHeld()
        let generation = await rig.queue.generation
        rig.consent.update { $0 = false }
        try await rig.cycle.withdrawConsent()
        _ = await first
        let rides = await rig.cycle.rides()
        print("RECHECK withdrawal during a run: sent \(rig.transport.sent.map { "\($0.call.rawValue)" }), cancelled "
            + "\(rig.transport.cancelled.count), rides \(rides.map { "\($0.status.rawValue)/\($0.deletePending)" })")
        #expect(Set(rig.transport.cancelled) == [a.rideId, b.rideId])
        #expect(rides.map(\.status) == [.deleted, .deleted])
        #expect(rides.map(\.reason) == ["withdrawn", "withdrawn"])
        #expect(try await !rig.queue.enqueue([try UploadQueueTests.ride(chunks: 1)], recording: "r", generation: generation))
        await rig.cycle.runOnce()
        #expect(rig.transport.sent.map(\.call) == [.chunk, .delete])
        #expect(rig.transport.sent.last?.rideId == a.rideId)
        rig.consent.update { $0 = true }
        try await rig.cycle.setEnabled(true)
        rig.clock.advance(40 * 86_400)
        await rig.cycle.runOnce()
        #expect(rig.transport.sent.map(\.call) == [.chunk, .delete])
    }

    /// One queue folder and one settings store, opened as often as the app starts.
    final class Phone: @unchecked Sendable {
        let dir = TestSupport.tempDir("recheck")
        let clock = ManualClock()
        let settings = UploadCycleTests.MemorySettings()
        let consent = LockedBox(true)
        var store: FaultyStore!
        var queue: UploadQueue!
        var cycle: UploadCycle!

        func start(_ transport: UploadTransport) throws {
            store = try FaultyStore(root: dir)
            queue = try UploadQueue(store: store, transport: transport, clock: clock)
            cycle = UploadCycle(queue: queue, manager: RideUploadManager(queue: queue, filter: nil),
                                recordings: InMemoryRideStore(), settings: UploadSettings(store: settings),
                                appVersion: "1", consent: { [consent] in consent.get() }, recording: { false })
        }

        func full(_ on: Bool) {
            store.diskFull(fromSave: on ? store.saves + 1 : nil)
            settings.failSave = on
        }
    }

    /// One partly sent ride and one waiting ride; chunk 1 of the first never gets an answer.
    static func twoRides(_ phone: Phone) async throws -> WireTransport {
        let wire = WireTransport { r, _ in r.call == .chunk && r.seq == 1 ? .noAnswer : nil }
        try phone.start(wire)
        try await phone.cycle.setEnabled(true)
        try await phone.queue.enqueue(try UploadQueueTests.ride(chunks: 2))
        await phone.cycle.runOnce()
        try await phone.queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        #expect(await phone.cycle.rides().map(\.status) == [.uploading, .queued])
        return wire
    }

    /// The disk is full when the rider withdraws: the call throws, uploads are off, and
    /// the same process finishes the withdrawal once there is room.
    @Test func aWithdrawalOnAFullDiskIsFinishedByTheNextRunOfTheSameProcess() async throws {
        let phone = Phone()
        let wire = try await Self.twoRides(phone)
        let before = wire.wire.count
        phone.full(true)
        phone.consent.update { $0 = false }
        var threw = false
        do { try await phone.cycle.withdrawConsent() } catch { threw = true }
        #expect(threw)
        #expect(await phone.cycle.isOn == false)
        #expect(await phone.cycle.rides().map(\.status) == [.uploading, .queued], "nothing shown that is not saved")
        await phone.cycle.runOnce()
        #expect(wire.wire.count == before, "nothing leaves while the disk is full")
        phone.full(false)
        phone.clock.advance(3600)
        await phone.cycle.runOnce()
        print("RECHECK withdrawal on a full disk, same process: \(await phone.cycle.rides().map(\.status.rawValue)), "
            + "then sent \(wire.wire[before...])")
        #expect(await phone.cycle.rides().map(\.status) == [.deleted, .deleted])
        #expect(wire.wire[before...].map(\.call) == [.delete])
    }

    /// The same, but the app is ended before there is room. Decision 28: agreeing again
    /// later must not send rides from before the withdrawal. The stored settings were
    /// cleared (so the switch is off), which also forgets that a withdrawal is unfinished;
    /// the notes beside the rides' bodies keep it.
    @Test func aWithdrawalOnAFullDiskSurvivesARestart() async throws {
        let phone = Phone()
        _ = try await Self.twoRides(phone)
        phone.full(true)
        phone.consent.update { $0 = false }
        var threw = false
        do { try await phone.cycle.withdrawConsent() } catch { threw = true }
        #expect(threw)
        let stored = phone.settings.load()

        // The app starts again later, with room on the disk; consent is still withdrawn.
        phone.settings.failSave = false
        let wire = WireTransport()
        try phone.start(wire)
        await phone.cycle.runOnce()
        let afterRestart = await phone.cycle.rides().map(\.status.rawValue)
        #expect(await phone.cycle.rides().map(\.reason) == ["withdrawn", "withdrawn"])
        #expect(wire.wire.allSatisfy { $0.call == .delete })
        // The rider agrees again and switches uploads on.
        phone.consent.update { $0 = true }
        try await phone.cycle.setEnabled(true)
        phone.clock.advance(3600)
        await phone.cycle.runOnce()
        print("RECHECK withdrawal on a full disk, then a restart: stored withdrawalPending \(stored.withdrawalPending), "
            + "rides after the restart \(afterRestart); after agreeing again the phone sent \(wire.wire) and shows "
            + "\(await phone.cycle.rides().map(\.status.rawValue))")
        #expect(wire.wire.allSatisfy { $0.call == .delete }, "rides from before the withdrawal were sent: \(wire.wire)")
    }

    // MARK: a delete that cannot be saved, with a request about to start

    /// Chunk 0 was handed over and has not started when the rider presses Delete and the
    /// save fails. The delete throws, the ride is shown as it was, and the chunk does not
    /// start in this process. With room on the disk the next run finishes the delete by
    /// itself (on 4277a7f the ride waited for a second Delete).
    @Test func aDeleteThatCannotBeSavedStillStopsARequestAboutToStart() async throws {
        let dir = TestSupport.tempDir("recheck")
        let transport = ReviewFaultInjectionTests.LateStartTransport()
        let store = try FaultyStore(root: dir)
        let clock = ManualClock()
        let queue = try UploadQueue(store: store, transport: transport, clock: clock)
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        async let first = queue.run()
        await transport.waitForHandover()
        store.diskFull(fromSave: store.saves + 1)
        var threw = false
        do { try await queue.userDelete(rideId: ride.rideId) } catch { threw = true }
        let shown = try #require(await queue.rides().first)
        transport.start()
        let result = await first
        store.diskFull(fromSave: nil)
        for _ in 0..<3 {
            clock.advance(86_400)
            _ = await queue.run()
        }
        print("RECHECK failed delete with a request about to start: threw \(threw), shown \(shown.status.rawValue), "
            + "run \(result), left the phone in this process over 3 more days: \(transport.wire)")
        #expect(threw)
        #expect(shown.status == .queued && !shown.deletePending)
        #expect(transport.wire.map(\.call) == [.delete])
        #expect(await queue.rides().map(\.status) == [.deleted])
        // A second Delete changes nothing.
        try await queue.userDelete(rideId: ride.rideId)
        _ = await queue.run()
        #expect(transport.wire.map(\.call) == [.delete])
        #expect(await queue.rides().map(\.status) == [.deleted])
    }

    // MARK: the gate answer and the stop are two steps

    /// A transport that sends at once and asks the stop list with the ticket the queue took
    /// before it asked the gate, like the real ones.
    final class TicketTransport: UploadTransport, @unchecked Sendable {
        let stops = UploadStopList()
        private let lock = NSLock()
        private var _wire: [UploadCall] = []
        var wire: [UploadCall] { lock.withLock { _wire } }

        func send(_ request: UploadRequest) async throws -> TransportOutcome {
            let ticket = request.ticket ?? stops.ticket()
            let started = stops.start(request, ticket: ticket) { lock.withLock { _wire.append(request.call) } }
            return started ? UploadQueueTests.healthy(request) : .noAnswer
        }

        func cancel(rideId: String) async { stops.stop(rideId: rideId) }
        func cancelUploads() async { stops.stopUploads() }
        func uploadTicket() -> Int { stops.ticket() }
    }

    /// The gate said yes; before the queue hands the chunk over, the switch goes off and
    /// `stopUploads` returns. Nothing starts after that: the ticket is older than the stop.
    @Test func noRequestStartsAfterStopUploadsReturned() async throws {
        let transport = TicketTransport()
        let queue = try UploadQueue(directory: TestSupport.tempDir("recheck"), protection: NoStorageProtection(),
                                    transport: transport, clock: ManualClock())
        try await queue.enqueue(try UploadQueueTests.ride(chunks: 2))
        let on = LockedBox(true)
        let asked = LockedBox(0)
        let result = await queue.run(mayUpload: {
            asked.update { $0 += 1 }
            guard on.get() else { return false }
            if asked.get() == 2 {  // the question right before chunk 0
                on.update { $0 = false }
                await queue.stopUploads()
            }
            return true
        })
        print("RECHECK stop between the gate answer and the handover: run \(result), left the phone \(transport.wire), "
            + "gate asked \(asked.get()) times")
        #expect(transport.wire.isEmpty)
    }
}
