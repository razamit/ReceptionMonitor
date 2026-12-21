import Foundation
import ReceptionModel

/// One budget profile of `schema/params.json` (`budgets.light` or `budgets.detailed`,
/// plan section 3).
public struct BudgetParams: Sendable, Equatable {
    public var probeEveryS: Double
    public var probeTimeoutS: Double
    public var downBytes: Int
    public var downCutS: Double
    public var upBytes: Int
    public var upCutS: Double
    public var throughputEveryS: Double
    public var hardCapBytesPerHour: Int

    public init(probeEveryS: Double, probeTimeoutS: Double, downBytes: Int, downCutS: Double, upBytes: Int,
                upCutS: Double, throughputEveryS: Double, hardCapBytesPerHour: Int) {
        self.probeEveryS = probeEveryS
        self.probeTimeoutS = probeTimeoutS
        self.downBytes = downBytes
        self.downCutS = downCutS
        self.upBytes = upBytes
        self.upCutS = upCutS
        self.throughputEveryS = throughputEveryS
        self.hardCapBytesPerHour = hardCapBytesPerHour
    }

    public static let light = BudgetParams(probeEveryS: 15, probeTimeoutS: 3, downBytes: 1_048_576, downCutS: 5,
                                           upBytes: 262_144, upCutS: 5, throughputEveryS: 300,
                                           hardCapBytesPerHour: 18_000_000)
    public static let detailed = BudgetParams(probeEveryS: 10, probeTimeoutS: 3, downBytes: 4_194_304, downCutS: 8,
                                              upBytes: 1_048_576, upCutS: 8, throughputEveryS: 240,
                                              hardCapBytesPerHour: 80_000_000)
}

/// The values of `schema/params.json` the active tests need. The defaults equal that file
/// (a test checks it); the app can load its bundled copy.
public struct NetTestParams: Sendable, Equatable {
    public var light: BudgetParams = .light
    public var detailed: BudgetParams = .detailed
    /// `budgets.throughput_when_roaming`: throughput tests run while roaming only when the
    /// rider turned them on.
    public var throughputWhenRoaming = false
    /// `recording.battery_stop_tests_pct`: below this, and not charging, no throughput tests.
    public var batteryStopTestsPct = 20

    public init() {}

    public func budget(_ profile: BudgetProfile) -> BudgetParams {
        switch profile {
        case .light: light
        case .detailed: detailed
        }
    }

    public init(paramsJSON data: Data) throws {
        let file = try JSONDecoder().decode(File.self, from: data)
        light = file.budgets.light.params
        detailed = file.budgets.detailed.params
        throughputWhenRoaming = file.budgets.throughput_when_roaming
        batteryStopTestsPct = file.recording.battery_stop_tests_pct
    }

    private struct File: Decodable {
        struct Profile: Decodable {
            let probe_every_s: Double
            let probe_timeout_s: Double
            let down_bytes: Int
            let down_cut_s: Double
            let up_bytes: Int
            let up_cut_s: Double
            let throughput_every_s: Double
            let hard_cap_bytes_per_hour: Int

            var params: BudgetParams {
                BudgetParams(probeEveryS: probe_every_s, probeTimeoutS: probe_timeout_s, downBytes: down_bytes,
                             downCutS: down_cut_s, upBytes: up_bytes, upCutS: up_cut_s,
                             throughputEveryS: throughput_every_s, hardCapBytesPerHour: hard_cap_bytes_per_hour)
            }
        }

        struct Budgets: Decodable {
            let light: Profile
            let detailed: Profile
            let throughput_when_roaming: Bool
        }

        struct Recording: Decodable {
            let battery_stop_tests_pct: Int
        }

        let budgets: Budgets
        let recording: Recording
    }
}
