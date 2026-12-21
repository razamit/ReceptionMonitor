import Foundation

// Raw, unfiltered recording data. It stays on the phone: the privacy filter (W19) turns
// it into `Sample`s, and only filter output is ever uploaded (plan section 4). Raw ticks
// are purged after 7 days. This format is local and may change without a schema bump.

/// One location reading as the platform delivered it.
public struct LocationReading: Codable, Sendable, Equatable {
    public var lat: Double
    public var lon: Double
    /// Horizontal accuracy in metres.
    public var accuracyM: Double
    /// Nil when the platform has no speed (iOS reports -1).
    public var speedMps: Double?
    /// When the platform took the fix (wall clock).
    public var timestamp: Date
    /// True for a simulated or mock fix (F1 drops those).
    public var isSimulated: Bool

    public init(lat: Double, lon: Double, accuracyM: Double, speedMps: Double?, timestamp: Date, isSimulated: Bool = false) {
        self.lat = lat
        self.lon = lon
        self.accuracyM = accuracyM
        self.speedMps = speedMps
        self.timestamp = timestamp
        self.isSimulated = isSimulated
    }
}

/// The latest reading as seen from one tick.
public struct LocationFix: Codable, Sendable, Equatable {
    public var reading: LocationReading
    /// Seconds between the fix being taken and the tick (F1 uses at most 5 s).
    public var ageS: Double

    public init(reading: LocationReading, ageS: Double) {
        self.reading = reading
        self.ageS = ageS
    }
}

/// Radio state of the data connection at a tick.
public struct RadioSnapshot: Codable, Sendable, Equatable {
    public var rat: RadioAccess
    public var inService: Bool
    public var dataState: DataState
    public var transport: Transport
    /// The platform's own technology string (on iOS a CTRadioAccessTechnology value).
    /// Local only, kept for debugging the mapping.
    public var rawTechnology: String?

    public init(rat: RadioAccess, inService: Bool, dataState: DataState, transport: Transport, rawTechnology: String? = nil) {
        self.rat = rat
        self.inService = inService
        self.dataState = dataState
        self.transport = transport
        self.rawTechnology = rawTechnology
    }

    public static let unknown = RadioSnapshot(rat: .none, inService: false, dataState: .unknown, transport: .none)
}

/// Battery and screen at a tick. Nil means the platform did not say.
public struct DeviceSnapshot: Codable, Sendable, Equatable {
    public var batteryPct: Int?
    public var charging: Bool?
    public var screenOn: Bool?

    public init(batteryPct: Int? = nil, charging: Bool? = nil, screenOn: Bool? = nil) {
        self.batteryPct = batteryPct
        self.charging = charging
        self.screenOn = screenOn
    }
}

/// Result of a latency probe attached to a tick. Filled by the NetTest target (W20).
public struct ProbeRecord: Codable, Sendable, Equatable {
    public enum Outcome: Codable, Sendable, Equatable {
        case passed(latencyMs: Double, connReused: Bool)
        case failed(ProbeError)
    }

    public var outcome: Outcome
    public var connectMs: Double?
    public var colo: String?
    public var asnGroup: String?

    public init(outcome: Outcome, connectMs: Double? = nil, colo: String? = nil, asnGroup: String? = nil) {
        self.outcome = outcome
        self.connectMs = connectMs
        self.colo = colo
        self.asnGroup = asnGroup
    }
}

/// Result of a throughput test attached to a tick. Filled by the NetTest target (W20).
public struct ThroughputRecord: Codable, Sendable, Equatable {
    public struct Direction: Codable, Sendable, Equatable {
        public var bytes: Int
        public var ms: Int
        public var kbps: Double?

        public init(bytes: Int, ms: Int, kbps: Double?) {
            self.bytes = bytes
            self.ms = ms
            self.kbps = kbps
        }
    }

    public var down: Direction?
    public var up: Direction?
    public var error: TestError?

    public init(down: Direction? = nil, up: Direction? = nil, error: TestError? = nil) {
        self.down = down
        self.up = up
        self.error = error
    }
}

/// One 5 s tick of a recording.
public struct RawTick: Codable, Sendable, Equatable {
    /// Position on the recording's tick grid: tick n is due at start + n x tick_s.
    /// A jump of more than 1 between stored ticks is a gap (the app was not running).
    public var index: Int
    /// Monotonic seconds that keep counting while the phone sleeps (plan section 4).
    public var monoS: Double
    /// Wall clock at the tick. Used only for `started_hour` and the 7 day purge.
    public var wallTime: Date
    public var fix: LocationFix?
    public var radio: RadioSnapshot
    public var device: DeviceSnapshot
    public var probe: ProbeRecord?
    public var throughput: ThroughputRecord?

    public init(
        index: Int,
        monoS: Double,
        wallTime: Date,
        fix: LocationFix?,
        radio: RadioSnapshot,
        device: DeviceSnapshot,
        probe: ProbeRecord? = nil,
        throughput: ThroughputRecord? = nil
    ) {
        self.index = index
        self.monoS = monoS
        self.wallTime = wallTime
        self.fix = fix
        self.radio = radio
        self.device = device
        self.probe = probe
        self.throughput = throughput
    }
}
