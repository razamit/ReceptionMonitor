import ReceptionModel

/// Latency and throughput tests that run beside a recording (plan section 3). The
/// implementation lives in ReceptionNetTest (`NetTestManager`); the recorder only starts
/// and stops it and puts its finished results on the next tick.
public protocol ActiveTestRunner: Sendable {
    /// Starts the tests for one recording. `startMono` is the recording's start on the
    /// monotonic clock, so the test schedule shares the tick grid's origin.
    func start(startMono: Double, profile: BudgetProfile) async
    /// Stops the tests and waits until none is running. Results not yet taken are dropped.
    func stop() async
    /// Hands over the results finished since the last call. Each result goes to one tick.
    func takeResults() -> ActiveTestResults
}

/// Results waiting for the next tick.
public struct ActiveTestResults: Sendable, Equatable {
    public var probe: ProbeRecord?
    public var throughput: ThroughputRecord?

    public init(probe: ProbeRecord? = nil, throughput: ThroughputRecord? = nil) {
        self.probe = probe
        self.throughput = throughput
    }

    public static let none = ActiveTestResults()
}
