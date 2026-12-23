import Foundation
import ReceptionRecorder
import Testing
@testable import ReceptionUpload

/// Rider actions through the cycle: deleting a recording (should-fix 6), withdrawing
/// consent (decision 28, should-fix 5) and the release of 426 holds (should-fix 1).
@Suite struct UploadCycleDeleteTests {
    typealias Rig = UploadCycleTests.Rig

    @Test func deletingARecordingDeletesItsRidesOnTheServerToo() async throws {
        let rig = try Rig()
        try await rig.cycle.setEnabled(true)
        let id = try await rig.addRecording(startedIn: 10)
        await rig.cycle.runOnce()
        let other = try UploadQueueTests.ride(chunks: 1)
        try await rig.queue.enqueue(other)
        try await rig.cycle.deleteRecording(id)
        #expect(await rig.store.metas[id] == nil)
        await rig.cycle.runOnce()
        let rides = await rig.cycle.rides()
        #expect(rides.filter { $0.rideId != other.rideId }.allSatisfy { $0.status == .deleted && !$0.deletePending })
        #expect(rides.first { $0.rideId == other.rideId }?.status == .uploaded)
        #expect(rig.transport.sent.filter { $0.call == .delete }.count == rides.count - 1)
    }

    /// The rider deletes a recording while it is being filtered: it is not queued after.
    @Test func aRecordingDeletedBeforeItsEnqueueIsNotQueued() async throws {
        let rig = try Rig()
        try await rig.queue.deleteRecording("r")
        #expect(try await rig.queue.enqueue([try UploadQueueTests.ride(chunks: 1)], recording: "r") == false)
        #expect(await rig.cycle.rides().isEmpty)
    }

    @Test func theRecordingInProgressCannotBeDeleted() async throws {
        let rig = try Rig()
        var meta = OnlyFilterOutputTests.meta()
        meta.state = .recording
        try await rig.store.create(meta)
        await #expect(throws: RideStoreError.stillRecording(meta.id)) { try await rig.cycle.deleteRecording(meta.id) }
        #expect(await !rig.queue.isSubmitted(recording: meta.id.description))
    }

    /// Decision 28: uploads off, unsent rides dropped, a partly sent ride gets a delete
    /// call, an uploaded ride stays, and agreeing again sends none of them.
    @Test func withdrawingConsentDropsWhatWasNotUploaded() async throws {
        let partly = try UploadQueueTests.ride(chunks: 2)
        let refused = try UploadQueueTests.ride(chunks: 2)
        let rig = try Rig { r in
            if r.rideId == partly.rideId, r.seq == 1 { return .noAnswer }
            if r.rideId == refused.rideId, r.seq == 1 { return UploadQueueTests.answer(400) }
            return UploadQueueTests.healthy(r)
        }
        try await rig.cycle.setEnabled(true)
        let done = try UploadQueueTests.ride(chunks: 1)
        for ride in [done, partly, refused] { try await rig.queue.enqueue(ride) }
        await rig.cycle.runOnce()
        try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        #expect(await rig.cycle.rides().map(\.status) == [.uploaded, .uploading, .rejected, .queued])

        rig.consent.update { $0 = false }
        try await rig.cycle.withdrawConsent()
        #expect(await rig.cycle.isOn == false)
        let rides = await rig.cycle.rides()
        #expect(rides.map(\.status) == [.uploaded, .deleted, .deleted, .deleted])
        #expect(rides.map(\.deletePending) == [false, true, true, false])
        #expect(rides[3].reason == "withdrawn")
        let before = rig.transport.sent.count
        await rig.cycle.runOnce()
        #expect(rig.transport.sent[before...].map(\.rideId) == [partly.rideId, refused.rideId])
        #expect(rig.transport.sent[before...].allSatisfy { $0.call == .delete })

        // Agreeing again: neither the dropped rides nor an older recording are sent.
        try await rig.addRecording(startedIn: 5)
        rig.wall.update { $0 += 60 }
        rig.consent.update { $0 = true }
        try await rig.cycle.setEnabled(true)
        rig.clock.advance(40 * 86_400)
        await rig.cycle.runOnce()
        #expect(rig.transport.sent.count == before + 2)
    }

    /// A recording that was being filtered when the rider withdrew does not get in.
    @Test func aRideFilteredBeforeTheWithdrawalIsRefusedAfterIt() async throws {
        let rig = try Rig()
        let generation = await rig.queue.generation
        try await rig.cycle.withdrawConsent()
        #expect(try await !rig.queue.enqueue([try UploadQueueTests.ride(chunks: 1)], recording: "r", generation: generation))
        #expect(await rig.cycle.rides().isEmpty)
    }

    /// The app dies, or the disk is full, between switching off and dropping the rides:
    /// the next start finishes the withdrawal before anything else.
    @Test func anUnfinishedWithdrawalIsFinishedAtTheNextRun() async throws {
        let rig = try Rig()
        try await rig.cycle.setEnabled(true)
        try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        try UploadSettings(store: rig.settings).switchOff(withdrawing: true)
        let next = try Rig(from: rig)
        try await next.cycle.setEnabled(true)
        await next.cycle.runOnce()
        #expect(await next.cycle.rides().map(\.status) == [.deleted])
        #expect(next.transport.sent.isEmpty)
        #expect(!rig.settings.load().withdrawalPending)
    }

    /// A ride and a delete held by 426 go again after an app update, not before.
    @Test func anAppUpdateReleasesRidesAndDeletesHeldBy426() async throws {
        let rig = try Rig { r in r.seq == 0 ? UploadQueueTests.healthy(r) : UploadQueueTests.answer(426) }
        try await rig.cycle.setEnabled(true)
        let a = try UploadQueueTests.ride(chunks: 1)
        try await rig.queue.enqueue(a)
        try await rig.queue.enqueue(try UploadQueueTests.ride(chunks: 1))
        await rig.cycle.runOnce()
        try await rig.cycle.delete(rideId: a.rideId)
        await rig.cycle.runOnce()
        #expect(await rig.cycle.rides().allSatisfy(\.waitingUpdate))
        let same = try Rig(version: "1", from: rig)
        await same.cycle.runOnce()
        #expect(same.transport.sent.isEmpty, "the same version changes nothing")
        let newer = try Rig(version: "2", from: rig)
        await newer.cycle.runOnce()
        #expect(newer.transport.sent.map(\.call) == [.delete, .finish])
        #expect(await newer.cycle.rides().map(\.status) == [.deleted, .uploaded])
        #expect(rig.settings.load().lastAppVersion == "2")
    }
}
