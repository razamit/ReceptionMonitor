import Foundation
import ReceptionFakes
import ReceptionRecorder
import Testing
@testable import ReceptionUpload

/// Rules that no test held in the mutation run of the second fix round
/// (docs/reports/W21.md). The number is the mutant each test kills.
@Suite(.serialized) struct SecondMutationKillTests {
    typealias Review = ReviewFaultInjectionTests
    typealias Scripted = UploadQueueTests.ScriptedTransport

    static func queue(_ transport: UploadTransport, _ clock: ManualClock, dir: URL = TestSupport.tempDir("mut"))
        throws -> UploadQueue {
        try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport, clock: clock)
    }

    /// 7: Delete on a ride whose delete the server confirmed owes nothing again.
    /// 6: Delete on a ride the server refused to delete keeps the "use the form" state.
    @Test(arguments: [200, 400]) func aDeleteOfAFinishedDeleteChangesNothing(code: Int) async throws {
        let transport = Scripted { $0.call == .delete ? UploadQueueTests.answer(code) : UploadQueueTests.healthy($0) }
        let queue = try Self.queue(transport, ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        try await queue.userDelete(rideId: ride.rideId)
        _ = await queue.run()
        let before = await queue.rides()
        #expect(before.map(\.status) == [code == 200 ? .deleted : .deleteFailed])
        try await queue.userDelete(rideId: ride.rideId)
        #expect(await queue.rides() == before)
        #expect(await queue.nextDueAt() == nil)
    }

    /// The rider deletes the ride while the gate is being asked for its chunk.
    @Test func aDeleteDuringTheGateQuestionStopsTheChunk() async throws {
        let transport = Scripted(UploadQueueTests.healthy)
        let queue = try Self.queue(transport, ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        let asked = LockedBox(0)
        _ = await queue.run(mayUpload: {
            asked.update { $0 += 1 }
            if asked.get() == 2 { try? await queue.userDelete(rideId: ride.rideId) }
            return true
        })
        #expect(asked.get() >= 2)
        #expect(transport.sent.isEmpty)
        #expect(await queue.rides().map(\.deletePending) == [false], "never handed over, no call owed")
    }

    /// 23: an accepted chunk ends the row of failures; the next failure waits the first step.
    @Test func anAcceptedChunkResetsTheBackoff() async throws {
        let attempts = LockedBox(0)
        let transport = Scripted { r in
            if r.seq == 1 { return .noAnswer }
            attempts.update { $0 += 1 }
            return attempts.get() <= 2 ? .noAnswer : UploadQueueTests.healthy(r)
        }
        let clock = ManualClock()
        let queue = try Self.queue(transport, clock)
        try await queue.enqueue(try UploadQueueTests.ride(chunks: 2))
        var waits: [Double] = []
        for _ in 0..<3 {
            _ = await queue.run()
            waits.append(try #require(await queue.nextDueAt()) - (await queue.now()))
            clock.advance(waits.last!)
        }
        #expect(transport.sent.map(\.seq) == [0, 0, 0, 1])
        let steps = UploadParams().retryBackoffS
        #expect(waits == [steps[0], steps[1], steps[0]])
    }

    /// 51: a ride held by 426 that the rider deletes: the delete does not wait for an update.
    @Test func aDeleteOfARideHeldBy426GoesOutAtOnce() async throws {
        let transport = Scripted { r in r.seq == 1 ? UploadQueueTests.answer(426) : UploadQueueTests.healthy(r) }
        let queue = try Self.queue(transport, ManualClock())
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        _ = await queue.run()
        #expect(await queue.rides().map(\.waitingUpdate) == [true])
        try await queue.userDelete(rideId: ride.rideId)
        _ = await queue.run()
        #expect(transport.sent.last?.call == .delete)
        #expect(await queue.rides().map(\.deletePending) == [false])
    }

    /// 115: a run asked for during a run hands its answer over: uploads stop for the rest.
    @Test func aRunDuringARunHandsOverItsGate() async throws {
        let transport = Scripted(UploadQueueTests.healthy)
        transport.holdWhen { $0.call == .finish }
        let queue = try Self.queue(transport, ManualClock())
        for _ in 0..<2 { try await queue.enqueue(try UploadQueueTests.ride(chunks: 1)) }
        async let first = queue.run()
        await transport.waitForHeld()
        #expect(await queue.run(mayUpload: { false }) == .coalesced)
        transport.release()
        #expect(await first == .done)
        #expect(await queue.rides().map(\.status) == [.uploaded, .queued])
    }

    /// 124: a confirmed delete leaves the order, so a later delete of the same ride takes
    /// its place behind the ones owed before it.
    @Test func aSecondDeleteOfARideGoesBehindTheOnesOwedBefore() async throws {
        let old = try UploadQueueTests.ride(chunks: 2)
        let transport = Scripted { r in r.rideId == old.rideId && r.seq == 1 ? .noAnswer : UploadQueueTests.healthy(r) }
        let clock = ManualClock()
        let queue = try Self.queue(transport, clock)
        let other = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(old)
        _ = await queue.run()
        clock.advance(31 * 86_400)
        try await queue.enqueue(other)
        for _ in 0..<2 { _ = await queue.run() }  // given up, then its delete is confirmed
        #expect(await queue.rides().map(\.status) == [.rejected, .uploaded])
        #expect(await queue.rides().map(\.deletePending) == [false, false])
        let before = transport.sent.count
        try await queue.userDelete(rideId: other.rideId)
        try await queue.userDelete(rideId: old.rideId)
        _ = await queue.run()
        #expect(transport.sent[before...].map(\.rideId) == [other.rideId, old.rideId])
    }

    /// 130: the app dies between saving "uploaded" and removing the bodies: the next start
    /// removes them, and keeps the delete body.
    @Test func bodiesLeftByAKillGoAtTheNextStart() async throws {
        let dir = TestSupport.tempDir("mut")
        let clock = ManualClock()
        let ride = try UploadQueueTests.ride(chunks: 1)
        let (first, _) = try Review.open(dir, Fuse(), WireTransport(), clock)
        try await first.enqueue(ride)
        let probe = Fuse()
        let copy = TestSupport.tempDir("mut")
        let (whole, _) = try Review.open(copy, probe, WireTransport(), clock)
        try await whole.enqueue(ride)
        let queued = probe.count
        _ = await whole.run()
        let n = try #require(probe.log.lastIndex(of: "removeBodies")) + 1 - queued
        let (dying, _) = try Review.open(dir, Fuse(.before(n)), WireTransport(), clock)
        _ = await dying.run()
        #expect(NotedDeleteTests.folder(dir, ride).count == 3)
        let (again, _) = try Review.open(dir, Fuse(), WireTransport(), clock)
        #expect(await again.rides().map(\.status) == [.uploaded])
        #expect(NotedDeleteTests.folder(dir, ride) == ["delete.json.gz"])
    }

    /// 200: a delete that was finished from its note is held by 426 like any other.
    @Test func aNotedDeleteHeldBy426WaitsForTheUpdate() async throws {
        let dir = TestSupport.tempDir("mut")
        let clock = ManualClock()
        let wire = WireTransport { r, _ in r.call == .delete ? UploadQueueTests.answer(426) : nil }
        let (queue, store) = try Review.open(dir, Fuse(), wire, clock)
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        await NotedDeleteTests.failToDelete(queue, store, ride)
        store.diskFull(fromSave: nil)
        for _ in 0..<3 {
            _ = await queue.run()
            clock.advance(86_400)
        }
        #expect(wire.wire.filter { $0.call == .delete }.count == 1)
        #expect(await queue.rides().map(\.waitingUpdate) == [true])
    }

    /// 201: the server refused the noted delete and the app died before the body went: the
    /// next start does not take the note for a new delete.
    @Test func aNoteLeftByAKillAfterARefusedDeleteIsNotTakenAgain() async throws {
        let dir = TestSupport.tempDir("mut")
        let clock = ManualClock()
        let ride = try UploadQueueTests.ride(chunks: 1)
        let (first, store) = try Review.open(dir, Fuse(), WireTransport(), clock)
        try await first.enqueue(ride)
        _ = await first.run()
        await NotedDeleteTests.failToDelete(first, store, ride)
        // Start: save, removeBodies. Run: the delete call, save, and then the kill.
        let fuse = Fuse(.after(4))
        let refusing = WireTransport { _, _ in UploadQueueTests.answer(400) }
        let (dying, _) = try Review.open(dir, fuse, refusing, clock)
        _ = await dying.run()
        #expect(fuse.log == ["save", "removeBodies", "send delete", "save"])
        #expect(NotedDeleteTests.folder(dir, ride) == ["delete-user.json.gz"])
        let (again, _) = try Review.open(dir, Fuse(), WireTransport(), clock)
        #expect(await again.rides().map(\.status) == [.deleteFailed])
        #expect(await again.nextDueAt() == nil)
    }

    /// 145: the app died between switching off for a withdrawal and dropping the rides. The
    /// next run finishes it by itself, before the rider agrees to anything again.
    @Test func anUnfinishedWithdrawalNeedsNoNewConsent() async throws {
        let rig = try UploadCycleTests.Rig()
        try await rig.cycle.setEnabled(true)
        try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        try UploadSettings(store: rig.settings).switchOff(withdrawing: true)
        let next = try UploadCycleTests.Rig(from: rig)
        next.consent.update { $0 = false }
        await next.cycle.runOnce()
        #expect(await next.cycle.rides().map(\.status) == [.deleted])
        #expect(!rig.settings.load().withdrawalPending)
    }

    /// 150: uploads do not go on again while the drop of the withdrawn rides cannot be saved.
    @Test func theSwitchStaysOffWhileAWithdrawalCannotBeFinished() async throws {
        let dir = TestSupport.tempDir("mut")
        let settings = UploadCycleTests.MemorySettings()
        let store = try FaultyStore(root: dir)
        let queue = try UploadQueue(store: store, transport: WireTransport(), clock: ManualClock())
        let cycle = UploadCycle(queue: queue, manager: RideUploadManager(queue: queue, filter: nil),
                                recordings: InMemoryRideStore(), settings: UploadSettings(store: settings),
                                appVersion: "1", consent: { true }, recording: { false })
        try await queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        store.diskFull(fromSave: store.saves + 1)
        await #expect(throws: FaultyStore.DiskFull.self) { try await cycle.withdrawConsent() }
        await #expect(throws: FaultyStore.DiskFull.self) { try await cycle.setEnabled(true) }
        #expect(await cycle.isOn == false)
        store.diskFull(fromSave: nil)
        try await cycle.setEnabled(true)
        #expect(await cycle.rides().map(\.status) == [.deleted])
    }

    /// 147: a recording that was being filtered when the rider withdrew is refused on the
    /// real way in, through the manager.
    @Test func theManagerHandsTheOldNumberOnAfterAWithdrawal() async throws {
        let rig = try UploadCycleTests.Rig()
        try await rig.addRecording(startedIn: 10)
        let manager = RideUploadManager(queue: rig.queue,
                                        filter: try TestSupport.filter(geometry: UploadCycleTests.Rig.anyCase.geometry))
        let before = await rig.queue.generation
        try await rig.queue.withdrawConsent()
        await manager.submitPending(store: rig.store, startedSince: rig.wall.get(), generation: before)
        #expect(await rig.queue.rides().isEmpty)
        await manager.submitPending(store: rig.store, startedSince: rig.wall.get(), generation: rig.queue.generation)
        #expect(await !rig.queue.rides().isEmpty)
    }
}
