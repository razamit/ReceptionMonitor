import Foundation

/// The filter's input (SPEC.md section 1). Every field is optional so that a corrupt
/// recording reaches the filter and fails closed (F11) instead of failing to decode.
public struct FilterRecording: Sendable, Equatable {
    public var filterVersion: Int?
    public var geomVersion: String?
    /// Unix epoch milliseconds (UTC) of monotonic time 0.
    public var wallMsAtT0: Double?
    public var ticks: [FilterTick]

    public init(filterVersion: Int?, geomVersion: String?, wallMsAtT0: Double?, ticks: [FilterTick]) {
        self.filterVersion = filterVersion
        self.geomVersion = geomVersion
        self.wallMsAtT0 = wallMsAtT0
        self.ticks = ticks
    }
}

/// One 5 s tick: a monotonic time in whole milliseconds and the latest fix, if any.
public struct FilterTick: Sendable, Equatable {
    public var tMs: Double?
    public var fix: FilterFix?

    public init(tMs: Double?, fix: FilterFix? = nil) {
        self.tMs = tMs
        self.fix = fix
    }
}

/// A location fix as the platform gave it. `speedMps` nil means absent; below 0 means
/// unknown (iOS gives -1). The other fields must be present and finite (F11).
public struct FilterFix: Sendable, Equatable {
    public var lat: Double?
    public var lon: Double?
    public var accM: Double?
    /// Fix time on the same monotonic clock as `FilterTick.tMs`, milliseconds.
    public var fixTMs: Double?
    public var speedMps: Double?
    public var mock: Bool?

    public init(lat: Double?, lon: Double?, accM: Double?, fixTMs: Double?, speedMps: Double?, mock: Bool?) {
        self.lat = lat
        self.lon = lon
        self.accM = accM
        self.fixTMs = fixTMs
        self.speedMps = speedMps
        self.mock = mock
    }
}

/// A checked fix: all fields present and finite.
struct Fix: Sendable, Equatable {
    let lat: Double
    let lon: Double
    let accM: Double
    let fixTMs: Double
    /// Nil when absent or below 0: not sent, and 0 for F4, F5 and F7.
    let speed: Double?
    let mock: Bool

    var speedOrZero: Double { speed ?? 0 }
}

/// A checked tick.
struct Tick: Sendable, Equatable {
    let tMs: Int64
    let fix: Fix?
}

/// A recording that passed the F11 input checks.
struct CheckedRecording: Sendable {
    let wallMsAtT0: Double
    let ticks: [Tick]
}
