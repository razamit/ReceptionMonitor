import Foundation
import ReceptionRecorder
import Testing
@testable import ReceptionModel
@testable import ReceptionUpload

// Re-check of the W21 iOS fix round, question 3: a delete that could not be saved should
// still hold after a restart. These tests FAIL on 4277a7f and pass with
// `keep-the-wish-experiment.diff` (the bodies of the ride are removed when the save
// fails, which needs no free space, and the next start reads that as the delete).

@Suite(.serialized) struct RecheckKeepTheWishTests {
    /// A ride that was partly sent (`sentFirst`) or never sent; the disk is full when the
    /// rider presses Delete; the app is started again later with room.
    @Test(arguments: [true, false]) func aDeleteThatCouldNotBeSavedHoldsAfterARestart(sentFirst: Bool) async throws {
        let dir = TestSupport.tempDir("recheck")
        defer { try? FileManager.default.removeItem(at: dir) }
        let clock = ManualClock()
        let wire = WireTransport { r, _ in r.call == .chunk && r.seq == 1 ? .noAnswer : nil }
        let (queue, store) = try ReviewFaultInjectionTests.open(dir, Fuse(), wire, clock)
        let ride = try UploadQueueTests.ride(chunks: 2)
        try await queue.enqueue(ride)
        if sentFirst { _ = await queue.run() }
        store.diskFull(fromSave: store.saves + 1)
        var threw = false
        do { try await queue.userDelete(rideId: ride.rideId) } catch { threw = true }
        let shown = try #require(await queue.rides().first)
        #expect(threw)
        #expect(shown.status != .deleted, "not shown as deleted while it is not saved")

        let later = WireTransport()
        let (again, _) = try ReviewFaultInjectionTests.open(dir, Fuse(), later, clock)
        let atStart = try #require(await again.rides().first)
        for _ in 0..<3 {
            clock.advance(86_400)
            _ = await again.run()
        }
        let end = try #require(await again.rides().first)
        print("RECHECK failed delete (sent first: \(sentFirst)), then a restart: shown at the start "
            + "\(atStart.status.rawValue) (delete owed \(atStart.deletePending)), sent \(later.wire), ends "
            + "\(end.status.rawValue) (delete owed \(end.deletePending))")
        #expect(atStart.status == .deleted)
        #expect(later.wire.map(\.call) == (sentFirst ? [.delete] : []))
        #expect(end.status == .deleted && !end.deletePending)
        // And once more: the finished delete is in the file now.
        let (third, _) = try ReviewFaultInjectionTests.open(dir, Fuse(), later, clock)
        #expect(await third.rides().first?.status == .deleted)
    }
}
