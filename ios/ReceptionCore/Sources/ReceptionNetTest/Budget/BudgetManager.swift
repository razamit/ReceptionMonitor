import Foundation

/// Counts the bytes the active tests move and enforces the profile's hard cap (plan
/// section 3). The cap is checked over a rolling window: the bytes of tests that started in
/// the last 3,600 s of monotonic time (a throughput test is dated by its grid slot). A throughput test starts only when the bytes in the
/// window plus the test's planned bytes stay within the cap. Probes are never stopped by
/// the cap, but their bytes count.
///
/// Pure value type. The `NetTestManager` keeps one for its whole life on absolute
/// monotonic time, so stopping and starting a recording does not reset the cap.
public struct BudgetManager: Sendable, Equatable {
    public static let windowS: Double = 3600
    /// Allowance per request for request and response heads in a throughput test's plan.
    public static let headAllowanceBytes = 1024

    /// The profile's cap; the manager sets it at each start, the entries stay.
    public var capBytesPerHour: Int
    private var entries: [Entry] = []
    public private(set) var totalBytes = 0

    private struct Entry: Sendable, Equatable {
        var atS: Double
        var bytes: Int
    }

    public init(capBytesPerHour: Int) {
        self.capBytesPerHour = capBytesPerHour
    }

    public init(_ budget: BudgetParams) {
        self.init(capBytesPerHour: budget.hardCapBytesPerHour)
    }

    /// The bytes a throughput test of this profile may move: download, upload and heads.
    public static func plannedThroughputBytes(_ budget: BudgetParams) -> Int {
        budget.downBytes + budget.upBytes + 2 * headAllowanceBytes
    }

    /// Records bytes moved by a test that ended at `atS` (monotonic seconds).
    public mutating func record(bytes: Int, atS: Double) {
        guard bytes > 0 else { return }
        entries.append(Entry(atS: atS, bytes: bytes))
        totalBytes += bytes
        entries.removeAll { $0.atS <= atS - Self.windowS }
    }

    /// Bytes of tests that ended in the window ending at `atS`.
    public func usedInWindow(atS: Double) -> Int {
        entries.reduce(0) { $1.atS > atS - Self.windowS && $1.atS <= atS ? $0 + $1.bytes : $0 }
    }

    /// True when a test of `plannedBytes` may start at `atS`.
    public func allows(plannedBytes: Int, atS: Double) -> Bool {
        usedInWindow(atS: atS) + plannedBytes <= capBytesPerHour
    }
}
