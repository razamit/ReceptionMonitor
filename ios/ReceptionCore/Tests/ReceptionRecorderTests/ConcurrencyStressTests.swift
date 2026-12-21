import Foundation
import Testing
import ReceptionFakes
import ReceptionModel
@testable import ReceptionRecorder

/// Location callbacks, status readers and the tick loop at once. Run also with
/// `swift test --sanitize=thread`.
@Suite struct ConcurrencyStressTests {
    @Test func concurrentFixesTicksAndStop() async throws {
        let rig = Rig()
        let id = try await rig.startAndTakeFirstTick()
        let base = rig.clock.wallNow()
        let feeders = (0..<8).map { feeder in
            Task.detached {
                for i in 0..<300 {
                    // Timestamps rise overall but arrive out of order across feeders.
                    let t = base.addingTimeInterval(Double(i) * 0.5 + Double(feeder) * 0.01)
                    rig.location.push(LocationReading(lat: 32 + Double(i) / 10_000, lon: 35, accuracyM: 10,
                                                      speedMps: 20, timestamp: t))
                    if i % 50 == 0 { await Task.yield() }
                }
            }
        }
        let watcher = Task.detached {
            var seen = 0
            for _ in 0..<200 {
                seen = max(seen, await rig.manager.currentStatus().tickCount)
                await Task.yield()
            }
            return seen
        }
        for _ in 0..<40 { await rig.clock.step(by: 5) }
        for feeder in feeders { await feeder.value }
        _ = await watcher.value
        let summary = try #require(await rig.manager.stop())
        #expect(summary.tickCount == 41 && summary.missedTicks == 0)

        let ticks = try await rig.store.ticks(id)
        #expect(ticks.map(\.index) == Array(0...40))
        let stamps = ticks.compactMap { $0.fix?.reading.timestamp }
        #expect(stamps == stamps.sorted(), "a tick saw an older fix than the tick before it")
        #expect(await rig.memoryStore.appendsAfterFinish == 0)
    }

    @Test func manyRecordingsBackToBack() async throws {
        let rig = Rig()
        for _ in 0..<25 {
            _ = try await rig.startAndTakeFirstTick()
            await rig.clock.step(by: 5)
            async let a = rig.manager.stop()
            async let b = rig.manager.stop()
            let (x, y) = await (a, b)
            #expect(x == y && x?.tickCount == 2)
        }
        #expect(try await rig.store.list().count == 25)
        #expect(await rig.memoryStore.finishCalls == 25)
    }
}
