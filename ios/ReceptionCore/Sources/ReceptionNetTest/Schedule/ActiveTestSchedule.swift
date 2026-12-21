import Foundation
import ReceptionModel

/// When the next probe and throughput test are due (plan section 3). Pure; times are
/// seconds since the recording started on the monotonic clock.
///
/// Rules (the Android scheduler follows the same ones):
/// - Probes are due at 0, every, 2 x every, ... (15 s light, 10 s detailed). Throughput
///   slots at 0, every, ... (300 s light, 240 s detailed).
/// - One test runs at a time, so a throughput test never loads the line under a probe.
///   When both are due, the probe goes first.
/// - A test that could not start on time (another one was running, or the app was
///   suspended) runs once as soon as it can; the missed slots are not caught up. The next
///   one is due at the first grid point after the moment it started.
/// - A throughput slot whose test is not allowed (battery, roaming, budget) is skipped,
///   not retried; the next chance is the next slot.
public struct ActiveTestSchedule: Sendable, Equatable {
    public enum Action: Sendable, Equatable {
        case probe
        case throughputSlot
        case wait(untilS: Double)
    }

    public let probeEveryS: Double
    public let throughputEveryS: Double
    public private(set) var nextProbeS: Double = 0
    public private(set) var nextThroughputS: Double = 0

    public init(probeEveryS: Double, throughputEveryS: Double) {
        precondition(probeEveryS > 0 && throughputEveryS > 0)
        self.probeEveryS = probeEveryS
        self.throughputEveryS = throughputEveryS
    }

    public init(_ budget: BudgetParams) {
        self.init(probeEveryS: budget.probeEveryS, throughputEveryS: budget.throughputEveryS)
    }

    public func next(atS now: Double) -> Action {
        if now >= nextProbeS { return .probe }
        if now >= nextThroughputS { return .throughputSlot }
        return .wait(untilS: min(nextProbeS, nextThroughputS))
    }

    /// Call when a probe starts at `now`.
    public mutating func didStartProbe(atS now: Double) {
        nextProbeS = Self.gridPoint(after: now, every: probeEveryS)
    }

    /// Call when a throughput slot is used at `now`, whether the test ran or was skipped.
    public mutating func didUseThroughputSlot(atS now: Double) {
        nextThroughputS = Self.gridPoint(after: now, every: throughputEveryS)
    }

    static func gridPoint(after now: Double, every: Double) -> Double {
        ((now / every).rounded(.down) + 1) * every
    }

    /// The grid point at or before `now`: the slot a test starting at `now` belongs to.
    static func gridPoint(atOrBefore now: Double, every: Double) -> Double {
        max(0, (now / every).rounded(.down) * every)
    }
}

/// Whether a throughput test may run in its slot.
public enum ThroughputDecision: Sendable, Equatable {
    case run
    case skip(SkipReason)

    public enum SkipReason: String, Sendable, CaseIterable {
        /// Battery under `battery_stop_tests_pct` and not charging.
        case lowBattery
        /// Roaming, and the rider did not turn tests on while roaming.
        case roaming
        /// The hour's hard cap would be passed.
        case budgetCap
    }
}

public enum ThroughputGate {
    /// Unknown battery or roaming does not block a test. iOS cannot tell roaming (the
    /// carrier APIs return static values since iOS 16.4), so there it is always unknown.
    public static func decide(device: DeviceSnapshot, roaming: Bool?, roamingAllowed: Bool,
                              budget: BudgetManager, plannedBytes: Int, atS: Double,
                              batteryStopPct: Int) -> ThroughputDecision {
        if let pct = device.batteryPct, pct < batteryStopPct, device.charging != true { return .skip(.lowBattery) }
        if roaming == true, !roamingAllowed { return .skip(.roaming) }
        if !budget.allows(plannedBytes: plannedBytes, atS: atS) { return .skip(.budgetCap) }
        return .run
    }
}
