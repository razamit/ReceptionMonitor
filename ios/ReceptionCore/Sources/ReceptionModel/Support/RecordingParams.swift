import Foundation

/// The values of `schema/params.json` that the recorder needs. The defaults equal that
/// file (a test checks it); the app can also load the bundled copy.
public struct RecordingParams: Sendable, Equatable {
    public var tickS: Double = 5
    /// F1: a usable fix has accuracy at most this many metres.
    public var maxAccuracyM: Double = 50
    /// F1: a usable fix is at most this many seconds old.
    public var maxFixAgeS: Double = 5
    /// F1: simulated (mock) fixes are not usable.
    public var rejectMock = true
    public var endAfterNoFixOnceFixedS: Double = 900
    public var endAfterNoFixFromStartS: Double = 1800
    public var maxRecordingS: Double = 18000
    public var rawTickRetentionDays = 7
    public var batteryStopTestsPct = 20
    public var batteryStopRidePct = 10

    public init() {}

    /// Reads the `filter` and `recording` sections of a params.json document.
    public init(paramsJSON data: Data) throws {
        let file = try JSONDecoder().decode(File.self, from: data)
        tickS = file.filter.tick_s
        maxAccuracyM = file.filter.f1_max_accuracy_m
        maxFixAgeS = file.filter.f1_max_fix_age_s
        rejectMock = file.filter.f1_reject_mock
        endAfterNoFixOnceFixedS = file.recording.end_after_no_fix_once_fixed_s
        endAfterNoFixFromStartS = file.recording.end_after_no_fix_from_start_s
        maxRecordingS = file.recording.max_recording_s
        rawTickRetentionDays = file.recording.raw_tick_retention_days
        batteryStopTestsPct = file.recording.battery_stop_tests_pct
        batteryStopRidePct = file.recording.battery_stop_ride_pct
    }

    private struct File: Decodable {
        struct Filter: Decodable {
            let tick_s: Double
            let f1_max_accuracy_m: Double
            let f1_max_fix_age_s: Double
            let f1_reject_mock: Bool
        }

        struct Recording: Decodable {
            let end_after_no_fix_once_fixed_s: Double
            let end_after_no_fix_from_start_s: Double
            let max_recording_s: Double
            let raw_tick_retention_days: Int
            let battery_stop_tests_pct: Int
            let battery_stop_ride_pct: Int
        }

        let filter: Filter
        let recording: Recording
    }
}
