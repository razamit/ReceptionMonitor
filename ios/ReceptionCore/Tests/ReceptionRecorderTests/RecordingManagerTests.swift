import Foundation
import Testing
import ReceptionFakes
import ReceptionModel
@testable import ReceptionRecorder

@Suite struct RecordingManagerTests {
    @Test func ticksFollowTheFiveSecondGrid() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        await rig.clock.step(by: 5)
        await rig.clock.step(by: 5)
        let summary = try #require(await rig.manager.stop())
        #expect(summary.reason == .user && summary.tickCount == 3 && summary.missedTicks == 0 && summary.saved)
        let ticks = try await rig.store.ticks(id)
        #expect(ticks.map(\.index) == [0, 1, 2])
        #expect(ticks.map { $0.monoS - ticks[0].monoS } == [0, 5, 10])
        #expect(rig.location.startCount == 1 && rig.location.stopCount == 1 && !rig.location.isRunning)
        let meta = try #require(await rig.store.meta(id))
        #expect(meta.state == .recorded && meta.endReason == .user && meta.tickCount == 3)
        #expect(meta.device.model == "iPhone16,1" && meta.operatorMccmnc == "42502")
    }

    @Test func lateWakeTakesTheNewestDueTickAndCountsTheGap() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        await rig.clock.step(by: 17)  // ticks 1 and 2 were missed
        await rig.clock.step(by: 3)   // back on the grid: tick 4 at 20 s
        let summary = try #require(await rig.manager.stop())
        #expect(try await rig.store.ticks(id).map(\.index) == [0, 3, 4])
        #expect(summary.missedTicks == 2 && summary.tickCount == 3)
    }

    @Test func fixAgeCountsDeliveryDelayAndTimeSinceArrival() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        rig.clock.advance(by: 2)
        #expect(rig.location.push(rig.reading(ageS: 1)))
        await rig.clock.step(by: 3)
        await rig.manager.stop()
        let ticks = try await rig.store.ticks(id)
        #expect(ticks[0].fix == nil)
        let fix = try #require(ticks[1].fix)
        #expect(abs(fix.ageS - 4) < 1e-9)
    }

    @Test func aLateOlderReadingDoesNotReplaceANewerOne() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        rig.location.push(rig.reading(lat: 32.1, ageS: 0))
        rig.location.push(rig.reading(lat: 32.2, ageS: 10))
        await rig.clock.step(by: 5)
        await rig.manager.stop()
        #expect(try await rig.store.ticks(id)[1].fix?.reading.lat == 32.1)
    }

    @Test func noFixForThirtyMinutesFromStartEndsTheRecording() async throws {
        let rig = Rig()
        _ = try await rig.startAndTakeFirstTick()
        await rig.clock.step(by: 1795)
        #expect(await rig.manager.isRecording)
        rig.clock.advance(by: 5)
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.reason == .noFixFromStart)
    }

    @Test func fifteenMinutesWithoutAnOnTrackFixEndsTheRecording() async throws {
        let rig = Rig()
        _ = try await rig.startAndTakeFirstTick()
        rig.location.push(rig.reading())
        await rig.clock.step(by: 5)  // on-track fix at 5 s (age 5 s, the F1 limit)
        #expect(await rig.manager.currentStatus().lastOnTrackS == 5)
        rig.location.push(rig.reading(accuracyM: 80))  // too coarse: not on track
        await rig.clock.step(by: 895)
        #expect(await rig.manager.isRecording)
        rig.clock.advance(by: 5)
        #expect(try #require(await rig.manager.waitUntilFinished()).reason == .noTrackFix)
    }

    @Test func fiveHoursEndTheRecording() async throws {
        let rig = Rig()
        _ = try await rig.startAndTakeFirstTick()
        rig.clock.advance(by: 18000)
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.reason == .maxDuration)
        // The tick due at 18,000 s is not taken; slots 1 to 3,599 count as missed.
        #expect(summary.tickCount == 1 && summary.missedTicks == 3599)
    }

    @Test func aFullFiveHourRecordingStoresAtMost3600Ticks() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        // A fresh fix before every tick keeps the GPS rules quiet; ticks 1 to 3,599.
        for _ in 1..<3600 {
            rig.location.push(rig.reading())
            await rig.clock.step(by: 5)
        }
        #expect(await rig.manager.isRecording)
        rig.clock.advance(by: 5)  // the 18,000 s slot
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.reason == .maxDuration && summary.tickCount == 3600 && summary.missedTicks == 0)
        let ticks = try await rig.store.ticks(id)
        #expect(ticks.count == 3600 && ticks.last?.index == 3599)
    }

    @Test func theRunningRecordingCannotBeDiscardedFromOutside() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        await #expect(throws: RideStoreError.stillRecording(id)) { try await rig.store.discard(id) }
        await rig.clock.step(by: 5)
        let summary = try #require(await rig.manager.stop())
        #expect(summary.saved && summary.reason == .user && summary.tickCount == 2)
    }

    @Test func lowBatteryEndsUnlessCharging() async throws {
        let rig = Rig()
        rig.device.set(DeviceSnapshot(batteryPct: 9, charging: true, screenOn: false))
        _ = try await rig.startAndTakeFirstTick()
        #expect(await rig.manager.isRecording)
        rig.device.set(DeviceSnapshot(batteryPct: 9, charging: false, screenOn: false))
        rig.clock.advance(by: 5)
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.reason == .lowBattery && summary.tickCount == 2)
    }

    @Test func concurrentStopsShareOneFinishAndNoTickFollows() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        async let first = rig.manager.stop()
        async let second = rig.manager.stop()
        let (a, b) = await (first, second)
        #expect(a != nil && a == b)
        let appends = await rig.memoryStore.appendCalls
        rig.clock.advance(by: 60)
        await Task.yield()
        #expect(await rig.memoryStore.appendCalls == appends)
        #expect(await rig.memoryStore.finishCalls == 1)
        #expect(await rig.memoryStore.appendsAfterFinish == 0)
        #expect(try await rig.store.meta(id)?.state == .recorded)
        #expect(await rig.manager.stop() == a)  // later stop returns the same summary
    }

    @Test func stopWhileATickIsBeingTakenFinishesAfterThatTick() async throws {
        let gate = GatedRadioReader()
        let rig = Rig(radio: gate)
        let id = try await rig.manager.start(Rig.startInfo)
        await gate.waitUntilBlocked()        // tick 0 is inside the radio read
        let stopping = Task { await rig.manager.stop() }
        await Task.yield()
        gate.release()
        let summary = try #require(await stopping.value)
        #expect(summary.tickCount == 1 && summary.reason == .user)
        #expect(try await rig.store.ticks(id).count == 1)
        #expect(await rig.memoryStore.appendsAfterFinish == 0)
    }

    @Test func secondStartIsRefusedAndAStartAfterTheEndWorks() async throws {
        let rig = Rig()
        let first = try await rig.startAndTakeFirstTick()
        await #expect(throws: RecorderError.alreadyRecording) { try await rig.manager.start(Rig.startInfo) }
        await rig.manager.stop()
        let second = try await rig.startAndTakeFirstTick()
        #expect(second != first)
        await rig.manager.stop()
        #expect(try await rig.store.list().count == 2)
    }

    @Test func failedCreateEndsWithoutStartingLocation() async throws {
        let rig = Rig()
        await rig.memoryStore.setFailures(create: true)
        _ = try await rig.manager.start(Rig.startInfo)
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.reason == .storageError && !summary.saved && summary.tickCount == 0)
        #expect(rig.location.startCount == 0)
        #expect(await !rig.manager.isRecording)
    }

    @Test func failedAppendEndsAndSavesWhatWasWritten() async throws {
        let rig = Rig()
        await rig.memoryStore.setFailures(appendAfter: 2)
        let id = try await rig.startAndTakeFirstTick()
        await rig.clock.step(by: 5)
        rig.clock.advance(by: 5)
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.reason == .storageError && summary.tickCount == 2 && summary.saved)
        #expect(try await rig.store.meta(id)?.endReason == .storageError)
    }

    @Test func aRecordingWithNoStoredTickIsDiscarded() async throws {
        let rig = Rig()
        await rig.memoryStore.setFailures(appendAfter: 0)
        _ = try await rig.manager.start(Rig.startInfo)
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.tickCount == 0 && !summary.saved)
        #expect(try await rig.store.list().isEmpty)
    }

    @Test func statusStreamReportsTicksAndTheEnd() async throws {
        let rig = Rig()
        let stream = await rig.manager.statusUpdates()
        var iterator = stream.makeAsyncIterator()
        #expect(await iterator.next()?.phase == .idle)
        _ = try await rig.startAndTakeFirstTick()
        let afterTick = await iterator.next()  // newest buffered: tick 0 done
        #expect(afterTick?.tickCount == 1 && afterTick?.phase == .recording)
        await rig.manager.stop()
        #expect(await iterator.next()?.phase == .finished(.user))
    }
}

/// Ticket 0041: two ticks in one whole second get the same `t_offset_s`, and the server
/// then refuses the ride.
@Suite struct TickGapTests {
    /// The stored times from the start, in whole milliseconds as the filter reads them.
    private func times(_ rig: Rig, _ id: RecordingID) async throws -> [Int] {
        try await rig.store.ticks(id).map { Int(($0.monoS * 1000).rounded()) - 10_000_000 }
    }

    @Test func aWake200MsBeforeASlotSkipsThatSlotAndCountsItAsMissed() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        await rig.clock.step(by: 9.8)  // the tick of slot 1, 4.8 s late
        await rig.clock.step(by: 0.2)  // slot 2
        await rig.clock.step(by: 5)    // slot 3
        let summary = try #require(await rig.manager.stop())
        #expect(try await times(rig, id) == [0, 9_800, 15_000])
        #expect(try await rig.store.ticks(id).map(\.index) == [0, 1, 3])
        #expect(summary.tickCount == 3 && summary.missedTicks == 1)
    }

    @Test func aWakeExactlyOneSecondBeforeASlotKeepsThatSlot() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        await rig.clock.step(by: 9)
        await rig.clock.step(by: 1)
        let summary = try #require(await rig.manager.stop())
        #expect(try await times(rig, id) == [0, 9_000, 10_000])
        #expect(summary.tickCount == 3 && summary.missedTicks == 0)
    }

    /// The radio read of tick 0 ends at 9.8 s. Tick 0 keeps its time of 0 s, slot 1 is taken
    /// at once at 9.8 s, and slot 2 is too close to it.
    @Test func aLateRadioReadSkipsTheSlotTooCloseToTheTickAfterIt() async throws {
        let gate = GatedRadioReader()
        let rig = Rig(radio: gate)
        let calls = rig.clock.sleepCallCount
        let id = try await rig.manager.start(Rig.startInfo)
        await gate.waitUntilBlocked()
        rig.clock.advance(by: 9.8)
        gate.release()
        await rig.clock.waitForSleepCalls(calls + 3)  // slots 0 and 1 done, asleep for slot 2
        await rig.clock.step(by: 0.2)
        await rig.clock.step(by: 5)
        let summary = try #require(await rig.manager.stop())
        #expect(try await times(rig, id) == [0, 9_800, 15_000])
        #expect(summary.tickCount == 3 && summary.missedTicks == 1)
    }

    /// With a limit of 20 s (4 slots): slot 3 is skipped, and the slot at the limit ends the
    /// recording with every slot either stored or missed.
    @Test func aSkippedLastSlotKeepsTheCountAtTheLimit() async throws {
        var params = RecordingParams()
        params.maxRecordingS = 20
        let rig = Rig(params: params)
        let id = try await rig.startAndTakeFirstTick()
        await rig.clock.step(by: 14.8)  // slot 2; slot 1 is missed
        await rig.clock.step(by: 0.2)   // slot 3, skipped
        rig.clock.advance(by: 5)
        let summary = try #require(await rig.manager.waitUntilFinished())
        #expect(summary.reason == .maxDuration && summary.tickCount == 2 && summary.missedTicks == 2)
        #expect(try await times(rig, id) == [0, 14_800])
    }
}

/// Ticket 0027: the recorder stores a tick whose radio was not read as such.
@Suite struct UnreadRadioTests {
    @Test func aTickWithoutARadioReadingIsStoredAndShown() async throws {
        let unread = RadioSnapshot(reading: nil, rawTechnology: "CTRadioAccessTechnology6G")
        let rig = Rig(radio: FakeRadioReader(unread))
        let id = try await rig.startAndTakeFirstTick()
        #expect(await rig.manager.currentStatus().lastTick?.radio == unread)
        await rig.manager.stop()
        #expect(try await rig.store.ticks(id).map(\.radio) == [unread])
    }
}

/// A radio reader that blocks inside `snapshot()` until released.
final class GatedRadioReader: RadioReader, @unchecked Sendable {
    private let lock = NSLock()
    private var released = false
    private var blocked: CheckedContinuation<Void, Never>?
    private var blockedWaiters: [CheckedContinuation<Void, Never>] = []

    func snapshot() async -> RadioSnapshot {
        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            lock.lock()
            if released {
                lock.unlock()
                continuation.resume()
                return
            }
            blocked = continuation
            let waiters = blockedWaiters
            blockedWaiters = []
            lock.unlock()
            waiters.forEach { $0.resume() }
        }
        return RadioSnapshot(rat: .nr, dataState: .connected, transport: .cellular)
    }

    func waitUntilBlocked() async {
        await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
            lock.lock()
            if blocked != nil {
                lock.unlock()
                continuation.resume()
            } else {
                blockedWaiters.append(continuation)
                lock.unlock()
            }
        }
    }

    func release() {
        lock.lock()
        released = true
        let continuation = blocked
        blocked = nil
        lock.unlock()
        continuation?.resume()
    }
}
