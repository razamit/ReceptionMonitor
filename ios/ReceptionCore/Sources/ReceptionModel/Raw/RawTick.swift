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

/// The radio state the phone read at a tick. These values reach a sample together or not
/// at all (ticket 0027), so they exist only as one value.
public struct RadioReading: Codable, Sendable, Equatable {
    /// `.none` means that iOS reported no service. A technology that is not known is no
    /// reading at all.
    public var rat: RadioAccess
    public var dataState: DataState
    public var transport: Transport

    public init(rat: RadioAccess, dataState: DataState, transport: Transport) {
        self.rat = rat
        self.dataState = dataState
        self.transport = transport
    }

    /// Follows from `rat`, so `NONE` with service cannot be built.
    public var inService: Bool { rat != .none }
}

/// What the phone said about the data connection at a tick.
public struct RadioSnapshot: Sendable, Equatable {
    /// Nil when the radio was not read. That is unknown, never "no service".
    public var reading: RadioReading?
    /// The platform's own technology string (on iOS a CTRadioAccessTechnology value).
    /// Local only, kept for debugging the mapping, also when there is no reading because
    /// the technology is not known.
    public var rawTechnology: String?

    public init(reading: RadioReading?, rawTechnology: String? = nil) {
        self.reading = reading
        self.rawTechnology = rawTechnology
    }

    public init(rat: RadioAccess, dataState: DataState, transport: Transport, rawTechnology: String? = nil) {
        self.init(reading: RadioReading(rat: rat, dataState: dataState, transport: transport), rawTechnology: rawTechnology)
    }
}

extension RadioSnapshot: Codable {
    private enum CodingKeys: String, CodingKey {
        case reading, rawTechnology
        /// Only in ticks of builds from before ticket 0027.
        case rat, dataState, transport
    }

    /// Builds from before ticket 0027 stored the values directly in this object. They wrote
    /// `NONE` for no service, for no data service identifier and for an unknown technology
    /// alike, so an old `NONE` counts as not read. Any other old value is a reading.
    public init(from decoder: Decoder) throws {
        let c = try decoder.container(keyedBy: CodingKeys.self)
        rawTechnology = try c.decodeIfPresent(String.self, forKey: .rawTechnology)
        if let rat = try c.decodeIfPresent(RadioAccess.self, forKey: .rat) {
            reading = rat == .none ? nil : RadioReading(
                rat: rat,
                dataState: try c.decode(DataState.self, forKey: .dataState),
                transport: try c.decode(Transport.self, forKey: .transport))
        } else {
            reading = try c.decodeIfPresent(RadioReading.self, forKey: .reading)
        }
    }

    public func encode(to encoder: Encoder) throws {
        var c = encoder.container(keyedBy: CodingKeys.self)
        try c.encodeIfPresent(reading, forKey: .reading)
        try c.encodeIfPresent(rawTechnology, forKey: .rawTechnology)
    }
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
