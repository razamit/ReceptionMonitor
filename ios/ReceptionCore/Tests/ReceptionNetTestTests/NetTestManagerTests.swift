import Foundation
import Testing
import ReceptionFakes
import ReceptionModel
import ReceptionRecorder
@testable import ReceptionNetTest

/// A client with scripted results. Each call can take fake time (it advances the fake
/// clock) or hang until its task is cancelled.
final class FakeNetTestClient: NetTestClient, @unchecked Sendable {
    struct Script: Sendable {
        var probe = ProbeResult(record: ProbeRecord(outcome: .passed(latencyMs: 80, connReused: true), colo: "TLV",
                                                    asnGroup: "cellcom"), wireBytes: 400)
        var down = TransferResult(bytes: 1_048_576, ms: 900, error: nil, wireBytes: 1_049_000)
        var up = TransferResult(bytes: 262_144, ms: 700, error: nil, wireBytes: 262_600)
        var probeTakesS = 0.0
        var throughputTakesS = 0.0
        var probeHangs = false
    }

    let clock: FakeClock
    let script: LockedBox<Script>
    private let log = LockedBox<[String]>([])
    private let started = LockedBox<[CheckedContinuation<Void, Never>]>([])

    init(clock: FakeClock, script: Script = Script()) {
        self.clock = clock
        self.script = LockedBox(script)
    }

    var calls: [String] { log.get() }

    func probe(timeoutS: Double) async -> ProbeResult {
        let s = script.get()
        log.update { $0.append("probe@\(Int(clock.monotonicNow() - 10_000))") }
        if s.probeHangs {
            while !Task.isCancelled { try? await Task.sleep(nanoseconds: 5_000_000) }
            return ProbeResult(record: ProbeRecord(outcome: .failed(.other)), wireBytes: 0)
        }
        clock.advance(by: s.probeTakesS)
        return s.probe
    }

    func download(bytes: Int, cutS: Double) async -> TransferResult {
        let s = script.get()
        log.update { $0.append("down\(bytes)@\(Int(clock.monotonicNow() - 10_000))") }
        clock.advance(by: s.throughputTakesS / 2)
        return s.down
    }

    func upload(bytes: Int, cutS: Double) async -> TransferResult {
        let s = script.get()
        log.update { $0.append("up\(bytes)") }
        clock.advance(by: s.throughputTakesS / 2)
        return s.up
    }

    func close() async {
        log.update { $0.append("close") }
    }

    /// Waits until the log has at least `count` entries.
    func waitForCalls(_ count: Int) async {
        while log.get().count < count { try? await Task.sleep(nanoseconds: 2_000_000) }
    }
}

@Suite struct NetTestManagerTests {
    let clock = FakeClock()
    let device = FakeDeviceStateReader()

    func make(_ script: FakeNetTestClient.Script = .init(), roaming: Bool? = nil) -> (NetTestManager, FakeNetTestClient) {
        let client = FakeNetTestClient(clock: clock, script: script)
        let manager = NetTestManager(client: client, clock: clock, device: device,
                                     roaming: roaming.map(FixedRoaming.init))
        return (manager, client)
    }

    @Test func firstProbeAndThroughputRunAtStartThenProbesFollowTheGrid() async {
        let (manager, client) = make()
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(1)
        #expect(client.calls == ["probe@0", "down1048576@0", "up262144"])
        let first = manager.takeResults()
        #expect(first.probe?.colo == "TLV")
        #expect(first.throughput == ThroughputRecord(down: .init(bytes: 1_048_576, ms: 900, kbps: 9320.7),
                                                     up: .init(bytes: 262_144, ms: 700, kbps: 2995.9), error: nil))
        #expect(manager.takeResults() == .none)  // each result goes to one tick

        await clock.step(by: 15)
        #expect(client.calls.last == "probe@15")
        #expect(manager.takeResults().probe != nil)
        await manager.stop()
        #expect(client.calls.last == "close")
        #expect(manager.stats.probes == 2 && manager.stats.throughputTests == 1)
        #expect(manager.stats.bytesTotal == 400 * 2 + 1_049_000 + 262_600)
    }

    @Test func detailedProfileUsesItsSizes() async {
        let (manager, client) = make()
        await manager.start(startMono: clock.monotonicNow(), profile: .detailed)
        await clock.waitForSleepCalls(1)
        #expect(client.calls == ["probe@0", "down4194304@0", "up1048576"])
        await clock.step(by: 10)
        #expect(client.calls.last == "probe@10")
        await manager.stop()
    }

    @Test func throughputErrorIsTheFirstDirectionsError() async {
        var script = FakeNetTestClient.Script()
        script.down = TransferResult(bytes: 1000, ms: 5000, error: .cut, wireBytes: 1200)
        script.up = TransferResult(bytes: 0, ms: 0, error: .noNetwork, wireBytes: 0)
        let (manager, _) = make(script)
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(1)
        #expect(manager.takeResults().throughput?.error == .cut)
        await manager.stop()
    }

    @Test func lowBatterySkipsThroughputButProbesGoOn() async {
        device.set(DeviceSnapshot(batteryPct: 15, charging: false, screenOn: false))
        let (manager, client) = make()
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(1)
        #expect(client.calls == ["probe@0"])
        #expect(manager.stats.skipped[.lowBattery] == 1)
        await manager.stop()
    }

    @Test func roamingSkipsThroughputUnlessAllowed() async {
        let (manager, client) = make(roaming: true)
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(1)
        #expect(client.calls == ["probe@0"] && manager.stats.skipped[.roaming] == 1)
        await manager.stop()

        let allowedClient = FakeNetTestClient(clock: clock)
        let allowed = NetTestManager(client: allowedClient, clock: clock, device: device,
                                     roaming: FixedRoaming(true), roamingAllowed: true)
        let sleeps = clock.sleepCallCount
        await allowed.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(sleeps + 1)
        #expect(allowedClient.calls.count == 3)
        await allowed.stop()
    }

    @Test func capStopsThroughputAndProbesContinue() async {
        var script = FakeNetTestClient.Script()
        script.down = TransferResult(bytes: 1_048_576, ms: 900, error: nil, wireBytes: 17_000_000)
        let (manager, client) = make(script)
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(1)
        for _ in 0..<20 { await clock.step(by: 15) }  // to 300 s: the second slot
        #expect(manager.stats.skipped[.budgetCap] == 1)
        #expect(manager.stats.throughputTests == 1)
        #expect(client.calls.filter { $0.hasPrefix("probe") }.count == 21)
        // One hour after the first test, the window has room again.
        for _ in 0..<220 { await clock.step(by: 15) }  // to 3600 s
        #expect(manager.stats.throughputTests == 2)
        await manager.stop()
    }

    /// Bytes are dated by the test's slot, not its end: a 16 s test at slot 0 has left the
    /// rolling hour when the slot at 3,600 s is judged (W13 report, detailed profile case).
    @Test func theSlotAnHourLaterRunsWhateverTheTestLength() async {
        var script = FakeNetTestClient.Script()
        script.throughputTakesS = 16
        script.down = TransferResult(bytes: 1_048_576, ms: 900, error: nil, wireBytes: 17_000_000)
        let (manager, _) = make(script)
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(1)  // at 16 s, after the first test and the late probe
        await clock.step(by: 14)
        for _ in 0..<238 { await clock.step(by: 15) }  // to 3600 s
        #expect(manager.stats.skipped[.budgetCap] == 11)
        #expect(manager.stats.throughputTests == 2)
        await manager.stop()
    }

    @Test func aLongThroughputTestDelaysTheProbe() async {
        var script = FakeNetTestClient.Script()
        script.throughputTakesS = 16
        let (manager, client) = make(script)
        await manager.start(startMono: clock.monotonicNow(), profile: .detailed)
        await clock.waitForSleepCalls(1)
        // The 10 s probe was due during the test; it ran at once after it, at 16 s.
        #expect(client.calls == ["probe@0", "down4194304@0", "up1048576", "probe@16"])
        await clock.step(by: 4)
        #expect(client.calls.last == "probe@20")
        await manager.stop()
    }

    @Test func stopCancelsARunningTestAndDropsResults() async {
        var script = FakeNetTestClient.Script()
        script.probeHangs = true
        let (manager, client) = make(script)
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await client.waitForCalls(1)
        let watch = Stopwatch()
        await manager.stop()
        #expect(watch.elapsed < 2)
        #expect(!manager.isRunning)
        #expect(manager.takeResults() == .none)
        #expect(manager.stats.probes == 0)
        #expect(client.calls == ["probe@0", "close"])
    }

    @Test func restartBeginsAFreshSchedule() async {
        let (manager, client) = make()
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(1)
        await manager.stop()
        clock.advance(by: 7)
        let sleeps = clock.sleepCallCount
        await manager.start(startMono: clock.monotonicNow(), profile: .light)
        await clock.waitForSleepCalls(sleeps + 1)
        #expect(client.calls.suffix(3) == ["probe@7", "down1048576@7", "up262144"])
        #expect(manager.stats.probes == 1)
        await manager.stop()
    }

    @Test func restartsDoNotResetTheHourlyCap() async {
        // Review W20 finding 2: a rider who stops and starts 20 times in 20 minutes.
        let (manager, client) = make()
        func startAndStop() async {
            let sleeps = clock.sleepCallCount
            await manager.start(startMono: clock.monotonicNow(), profile: .light)
            await clock.waitForSleepCalls(sleeps + 1)
            await manager.stop()
        }
        for _ in 0..<20 {
            await startAndStop()
            clock.advance(by: 60)
        }
        // 18 MB cap, 1,312,768 planned and about 1,312,000 moved per test: 13 fit.
        #expect(client.calls.filter { $0.hasPrefix("down") }.count == 13)
        #expect(client.calls.filter { $0.hasPrefix("probe") }.count == 20)
        // An hour after the last test the window has room again.
        clock.advance(by: 3600)
        await startAndStop()
        #expect(client.calls.filter { $0.hasPrefix("down") }.count == 14)
    }
}

struct FixedRoaming: RoamingReader {
    let value: Bool
    init(_ value: Bool) { self.value = value }
    func isRoaming() async -> Bool? { value }
}

/// The recorder puts the manager's results on its ticks and stops it with the recording.
@Suite struct RecorderIntegrationTests {
    @Test func resultsLandOnTicksOnceAndStopEndsTheTests() async throws {
        let recorderClock = FakeClock()
        let testClock = FakeClock()  // same origin, driven separately
        let client = FakeNetTestClient(clock: testClock)
        let tests = NetTestManager(client: client, clock: testClock, device: FakeDeviceStateReader())
        let store = InMemoryRideStore()
        let recorder = RecordingManager(clock: recorderClock, location: FakeLocationSource(), radio: FakeRadioReader(),
                                        device: FakeDeviceStateReader(), store: store,
                                        deviceInfo: FakeDeviceInfoReader(), activeTests: tests)
        let id = try await recorder.start(RecordingStartInfo(appVersion: "1.0.0", budgetProfile: .light, consentVersion: 1))
        await recorderClock.waitForSleepCalls(2)  // tick 0 stored
        await testClock.waitForSleepCalls(1)      // probe and throughput done
        await recorderClock.step(by: 5)           // tick 1
        await recorderClock.step(by: 5)           // tick 2
        await recorder.stop()
        #expect(!tests.isRunning)
        #expect(client.calls.last == "close")
        let ticks = try await store.ticks(id)
        #expect(ticks.count == 3)
        #expect(ticks.compactMap(\.probe).count == 1)
        #expect(ticks.compactMap(\.throughput).count == 1)
        #expect(ticks[2].probe == nil && ticks[2].throughput == nil)
    }
}
