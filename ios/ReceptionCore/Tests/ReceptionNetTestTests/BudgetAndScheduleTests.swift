import Foundation
import Testing
import ReceptionModel
@testable import ReceptionNetTest

@Suite struct BudgetManagerTests {
    /// Probe wire bytes as measured against wrangler dev are about 400; 1,000 is generous.
    static let probeBytes = 1000

    @Test(arguments: BudgetProfile.allCases)
    func fullScheduleFitsUnderTheCap(profile: BudgetProfile) {
        let budget = NetTestParams().budget(profile)
        var manager = BudgetManager(budget)
        let planned = BudgetManager.plannedThroughputBytes(budget)
        var t = 0.0
        var tests = 0
        // Three hours of the schedule with instant tests: every slot must be allowed.
        while t < 3 * 3600 {
            if t.truncatingRemainder(dividingBy: budget.probeEveryS) == 0 { manager.record(bytes: Self.probeBytes, atS: t) }
            if t.truncatingRemainder(dividingBy: budget.throughputEveryS) == 0 {
                #expect(manager.allows(plannedBytes: planned, atS: t), "slot at \(t) s refused")
                manager.record(bytes: planned, atS: t)
                tests += 1
            }
            t += 5
        }
        #expect(tests == Int(3 * 3600 / budget.throughputEveryS))
    }

    @Test func plannedBytesOfAProfile() {
        #expect(BudgetManager.plannedThroughputBytes(.light) == 1_048_576 + 262_144 + 2048)
        #expect(BudgetManager.plannedThroughputBytes(.detailed) == 4_194_304 + 1_048_576 + 2048)
    }

    @Test func capStopsThroughputUntilTheWindowMovesOn() {
        var manager = BudgetManager(capBytesPerHour: 10_000)
        manager.record(bytes: 6_000, atS: 100)
        #expect(manager.allows(plannedBytes: 4_000, atS: 100))
        #expect(!manager.allows(plannedBytes: 4_001, atS: 100))
        #expect(!manager.allows(plannedBytes: 4_001, atS: 3699.9))
        #expect(manager.allows(plannedBytes: 4_001, atS: 3700))  // the 100 s entry left the window
        #expect(manager.usedInWindow(atS: 3700) == 0)
        #expect(manager.totalBytes == 6_000)
    }

    /// The manager against a plain list model on random sequences.
    @Test(arguments: [UInt64(11), 12, 13, 14, 15])
    func matchesAListModel(seed: UInt64) {
        var rng = SeededGenerator(seed: seed)
        let cap = Int.random(in: 1_000...50_000, using: &rng)
        var manager = BudgetManager(capBytesPerHour: cap)
        var model: [(Double, Int)] = []
        var t = 0.0
        for _ in 0..<2_000 {
            t += Double(Int.random(in: 0...400, using: &rng))
            let bytes = Int.random(in: 0...5_000, using: &rng)
            manager.record(bytes: bytes, atS: t)
            if bytes > 0 { model.append((t, bytes)) }
            let used = model.filter { $0.0 > t - 3600 }.reduce(0) { $0 + $1.1 }
            #expect(manager.usedInWindow(atS: t) == used)
            let planned = Int.random(in: 0...20_000, using: &rng)
            #expect(manager.allows(plannedBytes: planned, atS: t) == (used + planned <= cap))
        }
        #expect(manager.totalBytes == model.reduce(0) { $0 + $1.1 })
    }
}

@Suite struct ActiveTestScheduleTests {
    /// Runs the schedule with given test durations and returns the start times.
    static func simulate(_ schedule: inout ActiveTestSchedule, untilS: Double, probeS: Double, throughputS: Double,
                         wakeJitter: (Double) -> Double = { $0 }) -> (probes: [Double], throughput: [Double]) {
        var now = 0.0
        var probes: [Double] = []
        var throughput: [Double] = []
        while now < untilS {
            switch schedule.next(atS: now) {
            case .probe:
                probes.append(now)
                schedule.didStartProbe(atS: now)
                now += probeS
            case .throughputSlot:
                throughput.append(now)
                schedule.didUseThroughputSlot(atS: now)
                now += throughputS
            case .wait(let until):
                #expect(until > now)
                now = wakeJitter(until)
            }
        }
        return (probes, throughput)
    }

    @Test(arguments: BudgetProfile.allCases)
    func instantTestsFollowTheGrid(profile: BudgetProfile) {
        let budget = NetTestParams().budget(profile)
        var schedule = ActiveTestSchedule(budget)
        let run = Self.simulate(&schedule, untilS: 3600, probeS: 0, throughputS: 0)
        #expect(run.probes == stride(from: 0, to: 3600, by: budget.probeEveryS).map { $0 })
        #expect(run.throughput == stride(from: 0, to: 3600, by: budget.throughputEveryS).map { $0 })
    }

    @Test func probeGoesFirstAndWaitsForAThroughputTest() {
        var schedule = ActiveTestSchedule(.detailed)  // probe every 10 s
        let run = Self.simulate(&schedule, untilS: 60, probeS: 0.2, throughputS: 16)
        // 0 probe, 0.2 throughput until 16.2, the 10 s probe runs late at 16.2, then 20, 30...
        #expect(run.throughput == [0.2])
        #expect(run.probes == [0, 16.2, 20, 30, 40, 50])
    }

    @Test func lateWakeRunsOneProbeWithoutCatchingUp() {
        var schedule = ActiveTestSchedule(.light)
        schedule.didStartProbe(atS: 0)
        schedule.didUseThroughputSlot(atS: 0)
        #expect(schedule.next(atS: 5) == .wait(untilS: 15))
        // Suspended until 100 s: one probe now, next one on the grid at 105.
        #expect(schedule.next(atS: 100) == .probe)
        schedule.didStartProbe(atS: 100)
        #expect(schedule.next(atS: 100) == .wait(untilS: 105))
        // Suspended past a throughput slot: one test at 700, next slot at 900.
        #expect(schedule.next(atS: 700) == .probe)
        schedule.didStartProbe(atS: 700)
        #expect(schedule.next(atS: 700) == .throughputSlot)
        schedule.didUseThroughputSlot(atS: 700)
        #expect(schedule.nextThroughputS == 900)
    }

    /// The schedule against a plain model: a test is due when a grid point lies after the
    /// last start of that test and at or before now.
    @Test(arguments: [UInt64(21), 22, 23, 24])
    func matchesAGridModel(seed: UInt64) {
        var rng = SeededGenerator(seed: seed)
        let every = (probe: Double(Int.random(in: 5...20, using: &rng)), tp: Double(Int.random(in: 60...300, using: &rng)))
        var schedule = ActiveTestSchedule(probeEveryS: every.probe, throughputEveryS: every.tp)
        var lastProbe: Double?
        var lastSlot: Double?
        func due(_ last: Double?, _ every: Double, _ now: Double) -> Bool {
            guard let last else { return true }
            let firstAfter = ((last / every).rounded(.down) + 1) * every
            return firstAfter <= now
        }
        var now = 0.0
        for _ in 0..<3_000 {
            let probeDue = due(lastProbe, every.probe, now)
            let slotDue = due(lastSlot, every.tp, now)
            let action = schedule.next(atS: now)
            if probeDue {
                #expect(action == .probe)
                schedule.didStartProbe(atS: now)
                lastProbe = now
            } else if slotDue {
                #expect(action == .throughputSlot)
                schedule.didUseThroughputSlot(atS: now)
                lastSlot = now
            } else {
                #expect(action != .probe && action != .throughputSlot)
            }
            now += Double(Int.random(in: 0...400, using: &rng)) / 10
        }
    }
}

@Suite struct ThroughputGateTests {
    let budget = BudgetManager(capBytesPerHour: 18_000_000)

    func decide(battery: Int?, charging: Bool? = false, roaming: Bool? = nil, allowed: Bool = false,
                manager: BudgetManager? = nil) -> ThroughputDecision {
        ThroughputGate.decide(device: DeviceSnapshot(batteryPct: battery, charging: charging), roaming: roaming,
                              roamingAllowed: allowed, budget: manager ?? budget,
                              plannedBytes: BudgetManager.plannedThroughputBytes(.light), atS: 0, batteryStopPct: 20)
    }

    @Test func battery() {
        #expect(decide(battery: 20) == .run)
        #expect(decide(battery: 19) == .skip(.lowBattery))
        #expect(decide(battery: 19, charging: true) == .run)
        #expect(decide(battery: 5, charging: nil) == .skip(.lowBattery))
        #expect(decide(battery: nil) == .run)
    }

    @Test func roaming() {
        #expect(decide(battery: 80, roaming: true) == .skip(.roaming))
        #expect(decide(battery: 80, roaming: true, allowed: true) == .run)
        #expect(decide(battery: 80, roaming: nil) == .run)
        #expect(decide(battery: 80, roaming: false) == .run)
    }

    @Test func budgetCap() {
        var full = budget
        full.record(bytes: 17_000_000, atS: 0)
        #expect(decide(battery: 80, manager: full) == .skip(.budgetCap))
    }
}
