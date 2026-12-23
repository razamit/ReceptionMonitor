import Foundation
import ReceptionRecorder
import Testing
@testable import ReceptionUpload

/// A delete that could not be saved (R1 and R2 of the re-check): the note beside the
/// bodies, what finishes it, and that a body missing for another reason is not one.
@Suite(.serialized) struct NotedDeleteTests {
    typealias Review = ReviewFaultInjectionTests

    static func folder(_ dir: URL, _ ride: PreparedRide) -> [String] {
        ((try? FileManager.default.contentsOfDirectory(atPath: dir.appendingPathComponent(ride.rideId).path)) ?? []).sorted()
    }

    /// Presses Delete with a full disk; the call must throw.
    static func failToDelete(_ queue: UploadQueue, _ store: FaultyStore, _ ride: PreparedRide) async {
        store.diskFull(fromSave: store.saves + 1)
        await #expect(throws: FaultyStore.DiskFull.self) { try await queue.userDelete(rideId: ride.rideId) }
    }

    @Test func theNoteKeepsTheDeleteBodyAndTheFirstReason() throws {
        let store = try FileUploadStore(root: TestSupport.tempDir("noted"), protection: NoStorageProtection())
        let ride = try UploadQueueTests.ride(chunks: 1)
        try store.writeBodies(of: ride)
        let body = try store.body(rideId: ride.rideId, call: .delete, seq: nil)
        #expect(store.notedDelete(rideId: ride.rideId) == nil)
        try store.noteDelete(rideId: ride.rideId, reason: "user")
        try store.noteDelete(rideId: ride.rideId, reason: "withdrawn")
        try store.removeBodies(rideId: ride.rideId, keepDelete: true)
        #expect(store.notedDelete(rideId: ride.rideId) == "user")
        #expect(Self.folder(store.root, ride) == ["delete-user.json.gz"])
        #expect(try store.body(rideId: ride.rideId, call: .delete, seq: nil) == body)
        let file = try #require(store.bodyFile(rideId: ride.rideId, call: .delete, seq: nil))
        #expect(try Data(contentsOf: file) == body)
        try store.removeBodies(rideId: ride.rideId, keepDelete: false)
        #expect(store.notedDelete(rideId: ride.rideId) == nil)
    }

    /// An uploaded ride has only its delete body left. The delete of it is kept too.
    @Test(arguments: [false, true]) func aFailedDeleteOfAnUploadedRideIsFinished(restart: Bool) async throws {
        let dir = TestSupport.tempDir("noted")
        let clock = ManualClock()
        let wire = WireTransport()
        var (queue, store) = try Review.open(dir, Fuse(), wire, clock)
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        _ = await queue.run()
        await Self.failToDelete(queue, store, ride)
        #expect(await queue.rides().map(\.status) == [.uploaded])
        let before = wire.wire.count
        _ = await queue.run()
        #expect(wire.wire.count == before, "nothing is sent while the disk is full")
        store.diskFull(fromSave: nil)
        if restart { (queue, store) = try Review.open(dir, Fuse(), wire, clock) }
        // Uploads may be off by then: a delete does not ask.
        _ = await queue.run(mayUpload: { false })
        #expect(wire.wire[before...].map(\.call) == [.delete])
        let end = try #require(await queue.rides().first)
        #expect(end.status == .deleted && end.reason == "user" && !end.deletePending && end.rideSecret == nil)
        #expect(!wire.held.contains(ride.rideId))
        #expect(Self.folder(dir, ride).isEmpty)
    }

    /// The disk is still full at the next start: the ride shows as it was, nothing of it is
    /// sent, a delete owed by another ride still goes out, and the first run with room
    /// finishes it.
    @Test func aStartWithTheDiskStillFullChangesNothingYet() async throws {
        let dir = TestSupport.tempDir("noted")
        let clock = ManualClock()
        let (queue, store) = try Review.open(dir, Fuse(), WireTransport(), clock)
        let other = try UploadQueueTests.ride(chunks: 1)
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(other)
        _ = await queue.run()
        try await queue.userDelete(rideId: other.rideId)
        try await queue.enqueue(ride)
        await Self.failToDelete(queue, store, ride)
        #expect(Self.folder(dir, ride) == ["delete-user.json.gz"])

        let full = try FaultyStore(root: dir)
        full.diskFull(fromSave: 1)
        let wire = WireTransport()
        let again = try UploadQueue(store: full, transport: wire, clock: clock)
        #expect(await again.rides().map(\.status) == [.deleted, .queued])
        #expect(await again.run() == .aborted)
        #expect(wire.wire.allSatisfy { $0.call == .delete && $0.rideId == other.rideId } && !wire.wire.isEmpty)
        full.diskFull(fromSave: nil)
        clock.advance(86_400)
        #expect(await again.run() == .done)
        #expect(await again.rides().map(\.status) == [.deleted, .deleted])
        #expect(wire.wire.allSatisfy { $0.call == .delete && $0.rideId == other.rideId }, "never handed over, no call owed")
        #expect(Self.folder(dir, ride).isEmpty)
    }

    /// The app dies at any effect of a delete on a full disk. Once the note is there the
    /// ride ends deleted without another Delete; the bodies are never sent after it.
    @Test func aKillDuringAFailedDeleteKeepsTheWishFromTheNoteOn() async throws {
        for n in 1...2 {
            for mode in [Fuse.Mode.before(n), .after(n)] {
                let dir = TestSupport.tempDir("noted")
                let clock = ManualClock()
                let wire = WireTransport { r, _ in r.call == .chunk && r.seq == 1 ? .noAnswer : nil }
                let (first, _) = try Review.open(dir, Fuse(), wire, clock)
                let ride = try UploadQueueTests.ride(chunks: 2)
                try await first.enqueue(ride)
                _ = await first.run()
                let fuse = Fuse(mode)
                let (queue, store) = try Review.open(dir, fuse, wire, clock)
                store.diskFull(fromSave: 1)
                await #expect(throws: (any Error).self) { try await queue.userDelete(rideId: ride.rideId) }
                #expect(fuse.dead)
                #expect(fuse.log == Array(["noteDelete", "removeBodies"].prefix(n)))
                let later = WireTransport()
                let (again, _) = try Review.open(dir, Fuse(), later, clock)
                clock.advance(86_400)
                _ = await again.run()
                let noted = !(n == 1 && mode.description.contains("before"))
                #expect(await again.rides().map(\.status) == [noted ? .deleted : .uploaded], "\(mode)")
                #expect(later.wire.map(\.call) == (noted ? [.delete] : [.chunk, .finish]), "\(mode)")
            }
        }
    }

    /// The note cannot be written because the delete body itself is damaged away. The other
    /// bodies go all the same, so the ride is never sent; it stays in the list, and a
    /// second Delete ends it.
    @Test func aRideThatCannotBeNotedIsNeverSentAndStaysInTheList() async throws {
        let dir = TestSupport.tempDir("noted")
        let clock = ManualClock()
        let wire = WireTransport()
        let (queue, store) = try Review.open(dir, Fuse(), wire, clock)
        let ride = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(ride)
        try FileManager.default.removeItem(at: dir.appendingPathComponent("\(ride.rideId)/delete.json.gz"))
        await Self.failToDelete(queue, store, ride)
        let (again, _) = try Review.open(dir, Fuse(), wire, clock)
        _ = await again.run()
        #expect(wire.wire.isEmpty)
        #expect(await again.rides().map(\.status) == [.queued])
        try await again.userDelete(rideId: ride.rideId)
        #expect(await again.rides().map(\.status) == [.deleted])
    }

    // MARK: a missing or damaged body is not a delete

    /// A finish body that is gone or damaged without a note: the ride stays in the list and
    /// is given up at its age limit, or refused by the server. It never turns into a delete
    /// the rider did not ask for.
    @Test(arguments: [true, false]) func aLostFinishBodyIsNotTakenForADelete(gone: Bool) async throws {
        let dir = TestSupport.tempDir("noted")
        let clock = ManualClock()
        let ride = try UploadQueueTests.ride(chunks: 2)
        let transport = UploadQueueTests.ScriptedTransport { r in
            r.call == .finish ? UploadQueueTests.answer(400) : UploadQueueTests.healthy(r)
        }
        try await UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport, clock: clock)
            .enqueue(ride)
        let file = dir.appendingPathComponent("\(ride.rideId)/finish.json.gz")
        if gone { try FileManager.default.removeItem(at: file) } else { try Data("x".utf8).write(to: file) }
        let queue = try UploadQueue(directory: dir, protection: NoStorageProtection(), transport: transport, clock: clock)
        #expect(await queue.rides().map(\.status) == [.queued])
        _ = await queue.run()
        #expect(await queue.rides().map(\.status) == [gone ? .uploading : .rejected])
        clock.advance(31 * 86_400)
        _ = await queue.run()
        let end = try #require(await queue.rides().first)
        #expect(end.status == .rejected && end.reason == (gone ? "expired" : "400"))
    }

    /// The app dies while the bodies of a new ride are written, or right after: nothing is
    /// listed, the half written folder goes, and the recording is still free to be queued.
    @Test func aKillWhileTheBodiesAreWrittenLosesNoRide() async throws {
        for keep in [["chunk-0.json.gz"], ["chunk-0.json.gz", "finish.json.gz", "delete.json.gz"]] {
            let dir = TestSupport.tempDir("noted")
            let clock = ManualClock()
            let (queue, _) = try Review.open(dir, Fuse(.after(1)), WireTransport(), clock)
            let ride = try UploadQueueTests.ride(chunks: 1)
            await #expect(throws: Fuse.Dead.self) { try await queue.enqueue([ride], recording: "r") }
            for file in Self.folder(dir, ride) where !keep.contains(file) {
                try FileManager.default.removeItem(at: dir.appendingPathComponent("\(ride.rideId)/\(file)"))
            }
            let (again, _) = try Review.open(dir, Fuse(), WireTransport(), clock)
            #expect(await again.rides().isEmpty)
            #expect(Self.folder(dir, ride).isEmpty)
            #expect(try await again.enqueue([ride], recording: "r"))
            _ = await again.run()
            #expect(await again.rides().map(\.status) == [.uploaded])
        }
    }

    // MARK: giving up while uploads are off (R5)

    /// Consent ended, the switch is off or a recording runs: a ride past its age limit is
    /// given up all the same, its bodies go, and the delete call it owes goes out.
    @Test func aRidePastItsLimitIsGivenUpWhileTheGateIsClosed() async throws {
        let dir = TestSupport.tempDir("noted")
        let clock = ManualClock()
        let wire = WireTransport { r, _ in r.call == .chunk && r.seq == 1 ? .noAnswer : nil }
        let (queue, _) = try Review.open(dir, Fuse(), wire, clock)
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        _ = await queue.run()
        let before = wire.wire.count
        clock.advance(31 * 86_400)
        let young = try UploadQueueTests.ride(chunks: 1)
        try await queue.enqueue(young)
        for _ in 0..<2 { _ = await queue.run(mayUpload: { false }) }
        #expect(await queue.rides().map(\.status) == [.rejected, .queued])
        #expect(wire.wire[before...].map(\.call) == [.delete])
        #expect(Self.folder(dir, ride) == ["delete.json.gz"], "a later rider delete still needs it")
    }
}
