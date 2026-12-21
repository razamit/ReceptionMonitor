import Foundation
import ReceptionModel
import ReceptionRecorder

/// Tells whether the phone is roaming. Nil when the platform cannot say (iOS).
public protocol RoamingReader: Sendable {
    func isRoaming() async -> Bool?
}

/// Counts for the recording screen and for tests.
public struct NetTestStats: Sendable, Equatable {
    public var probes = 0
    public var probesPassed = 0
    public var throughputTests = 0
    public var skipped: [ThroughputDecision.SkipReason: Int] = [:]
    /// Results replaced before a tick took them (should stay 0 with 5 s ticks).
    public var resultsDropped = 0
    public var bytesTotal = 0

    public init() {}
}

/// Runs the latency probes and throughput tests of one recording beside the recorder
/// (plan section 3). One task runs the tests one after another on the schedule of
/// `ActiveTestSchedule`; the Budget Manager and `ThroughputGate` decide whether a
/// throughput slot runs. Finished results wait in a box until the next tick takes them.
///
/// The byte ledger (`BudgetManager`) lives as long as the manager and counts on absolute
/// monotonic time, so the hourly cap holds across stops and starts. The schedule lives in
/// the loop task and starts fresh with each recording.
///
/// Concurrency: the loop task is the only writer of the schedule and the only writer of
/// the ledger while it runs (one loop at a time). `start`, `stop` and `takeResults` may come from any task; the box and the
/// task handle are behind locks. `stop` cancels the loop, which cancels the running test's
/// connections, and waits for it, so no result arrives after `stop` returns.
public final class NetTestManager: ActiveTestRunner, @unchecked Sendable {
    private let client: NetTestClient
    private let clock: RecorderClock
    private let device: DeviceStateReader
    private let roaming: RoamingReader?
    private let params: NetTestParams
    private let roamingAllowed: Bool

    private let results = LockedBox(ActiveTestResults.none)
    private let loop = LockedBox<Task<Void, Never>?>(nil)
    private let counters = LockedBox(NetTestStats())
    private let ledger = LockedBox(BudgetManager(capBytesPerHour: 0))

    /// - Parameter roamingAllowed: the rider's choice to test while roaming; defaults to
    ///   `throughput_when_roaming` from params.json.
    public init(client: NetTestClient, clock: RecorderClock, device: DeviceStateReader,
                roaming: RoamingReader? = nil, params: NetTestParams = NetTestParams(),
                roamingAllowed: Bool? = nil) {
        self.client = client
        self.clock = clock
        self.device = device
        self.roaming = roaming
        self.params = params
        self.roamingAllowed = roamingAllowed ?? params.throughputWhenRoaming
    }

    public var stats: NetTestStats { counters.get() }

    public var isRunning: Bool { loop.get() != nil }

    // MARK: ActiveTestRunner

    public func start(startMono: Double, profile: BudgetProfile) async {
        await stop()
        results.update { $0 = .none }
        counters.update { $0 = NetTestStats() }
        let budget = params.budget(profile)
        ledger.update { $0.capBytesPerHour = budget.hardCapBytesPerHour }
        let task = Task { [self] in await runLoop(startMono: startMono, budget: budget) }
        loop.update { $0 = task }
    }

    public func stop() async {
        let task = loop.update { current -> Task<Void, Never>? in
            let running = current
            current = nil
            return running
        }
        guard let task else { return }
        task.cancel()
        await task.value
        await client.close()
        results.update { $0 = .none }
    }

    public func takeResults() -> ActiveTestResults {
        results.update { current in
            let taken = current
            current = .none
            return taken
        }
    }

    // MARK: Loop

    private func runLoop(startMono: Double, budget: BudgetParams) async {
        var schedule = ActiveTestSchedule(budget)
        let planned = BudgetManager.plannedThroughputBytes(budget)
        while !Task.isCancelled {
            let now = clock.monotonicNow() - startMono
            switch schedule.next(atS: now) {
            case .wait(let untilS):
                do {
                    try await clock.sleep(untilMonotonic: startMono + untilS)
                } catch {
                    return
                }
            case .probe:
                let startedAt = startMono + now
                schedule.didStartProbe(atS: now)
                let result = await client.probe(timeoutS: budget.probeTimeoutS)
                if Task.isCancelled { return }
                record(bytes: result.wireBytes, atS: startedAt)
                deliver(probe: result.record, wireBytes: result.wireBytes)
            case .throughputSlot:
                // Dated by its grid slot, so the slot-0 test has left the rolling hour
                // when the slot at 3,600 s is judged, whatever the test lengths.
                let slotAt = startMono + ActiveTestSchedule.gridPoint(atOrBefore: now, every: schedule.throughputEveryS)
                schedule.didUseThroughputSlot(atS: now)
                let decision = ThroughputGate.decide(
                    device: await device.snapshot(), roaming: await roaming?.isRoaming(),
                    roamingAllowed: roamingAllowed, budget: ledger.get(), plannedBytes: planned,
                    atS: clock.monotonicNow(),
                    batteryStopPct: params.batteryStopTestsPct)
                guard decision == .run else {
                    if case .skip(let reason) = decision { counters.update { $0.skipped[reason, default: 0] += 1 } }
                    continue
                }
                let down = await client.download(bytes: budget.downBytes, cutS: budget.downCutS)
                if Task.isCancelled { return }
                let up = await client.upload(bytes: budget.upBytes, cutS: budget.upCutS)
                if Task.isCancelled { return }
                let moved = down.wireBytes + up.wireBytes
                record(bytes: moved, atS: slotAt)
                deliver(throughput: ThroughputRecord(down: down.direction, up: up.direction,
                                                     error: down.error ?? up.error), wireBytes: moved)
            }
        }
    }

    /// Bytes of a test that just ended, dated by its start on absolute monotonic time.
    private func record(bytes: Int, atS: Double) {
        ledger.update { $0.record(bytes: bytes, atS: atS) }
    }

    private func deliver(probe: ProbeRecord, wireBytes: Int) {
        let replaced = results.update { box -> Bool in
            let had = box.probe != nil
            box.probe = probe
            return had
        }
        counters.update {
            $0.probes += 1
            if case .passed = probe.outcome { $0.probesPassed += 1 }
            if replaced { $0.resultsDropped += 1 }
            $0.bytesTotal += wireBytes
        }
    }

    private func deliver(throughput: ThroughputRecord, wireBytes: Int) {
        let replaced = results.update { box -> Bool in
            let had = box.throughput != nil
            box.throughput = throughput
            return had
        }
        counters.update {
            $0.throughputTests += 1
            if replaced { $0.resultsDropped += 1 }
            $0.bytesTotal += wireBytes
        }
    }
}
