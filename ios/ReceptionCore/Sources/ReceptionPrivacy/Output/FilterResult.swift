import Foundation
import ReceptionModel

/// F11 error codes (SPEC.md section 3, F11).
public enum FilterError: String, Error, Sendable, Equatable, Codable {
    case bundle
    case geomVersion = "geom_version"
    case filterVersion = "filter_version"
    case badRecording = "bad_recording"
    case badTick = "bad_tick"
    case tickOrder = "tick_order"
    case badFix = "bad_fix"
    case tooLongRecording = "too_long_recording"
    case startedHour = "started_hour"
    case computation
}

/// F7 at one end of a leg, as reported.
public struct ExtensionReport: Sendable, Equatable, Codable {
    public let station: String
    public let mode: ExtensionMode
}

/// One leg of the result's `legs` list.
public struct LegReport: Sendable, Equatable, Codable {
    public let firstTick: Int
    public let lastTick: Int
    public let outcome: LegOutcome
    public let f7End: ExtensionReport?
    public let f7Start: ExtensionReport?

    enum CodingKeys: String, CodingKey {
        case firstTick = "first_tick", lastTick = "last_tick", outcome
        case f7End = "f7_end", f7Start = "f7_start"
    }
}

/// One kept sample (F9). `line` and `m` are local, for debugging; never uploaded.
public struct FilteredSample: Sendable, Equatable, Codable {
    public let tick: Int
    public let tOffsetS: Int
    public let lat: Double
    public let lon: Double
    public let locSource: LocSource
    public let line: String
    public let m: Double
    public let accuracyM: Double?
    public let speedMps: Double?

    enum CodingKeys: String, CodingKey {
        case tick, tOffsetS = "t_offset_s", lat, lon, locSource = "loc_source", line, m
        case accuracyM = "accuracy_m", speedMps = "speed_mps"
    }
}

/// One ride (a kept leg). The caller gives it a new `ride_id` and `ride_secret`.
public struct FilteredRide: Sendable, Equatable, Codable {
    public let fromStation: String
    public let toStation: String
    public let startedHour: String
    public let durationS: Int
    public let sampleCount: Int
    public let lateralP50M: Double?
    public let lateralP90M: Double?
    public let samples: [FilteredSample]

    enum CodingKeys: String, CodingKey {
        case fromStation = "from_station", toStation = "to_station", startedHour = "started_hour"
        case durationS = "duration_s", sampleCount = "sample_count"
        case lateralP50M = "lateral_p50_m", lateralP90M = "lateral_p90_m", samples
    }
}

/// The filter's result (SPEC.md section 4). An `error` result has no legs and no rides.
public struct FilterResult: Sendable, Equatable, Codable {
    public enum Status: String, Sendable, Equatable, Codable {
        case ok
        case error
    }

    public let status: Status
    public let error: FilterError?
    public let legs: [LegReport]
    public let rides: [FilteredRide]

    static func failed(_ error: FilterError) -> FilterResult {
        FilterResult(status: .error, error: error, legs: [], rides: [])
    }

    /// Canonical bytes (sorted keys), for the determinism and non-interference tests.
    public func canonicalJSON() throws -> Data {
        let encoder = JSONEncoder()
        encoder.outputFormatting = [.sortedKeys]
        return try encoder.encode(self)
    }
}
