// Pure mappings from iOS platform values to contract values, kept here so they are
// tested on Linux. The Apple readers only pass strings and plain enums in.

public enum RadioMapping {
    /// Maps a `CTRadioAccessTechnology` value (its string form) to `rat`.
    /// Nil for a value this build does not know.
    public static func rat(fromCoreTelephony value: String) -> RadioAccess? {
        switch value {
        case "CTRadioAccessTechnologyGPRS", "CTRadioAccessTechnologyEdge", "CTRadioAccessTechnologyCDMA1x":
            return .g2
        case "CTRadioAccessTechnologyWCDMA", "CTRadioAccessTechnologyHSDPA", "CTRadioAccessTechnologyHSUPA",
             "CTRadioAccessTechnologyCDMAEVDORev0", "CTRadioAccessTechnologyCDMAEVDORevA",
             "CTRadioAccessTechnologyCDMAEVDORevB", "CTRadioAccessTechnologyeHRPD":
            return .g3
        case "CTRadioAccessTechnologyLTE":
            return .lte
        case "CTRadioAccessTechnologyNRNSA", "CTRadioAccessTechnologyNR":
            return .nr
        default:
            return nil
        }
    }

    /// Status of an `NWPath`, reduced to what the mapping needs.
    public enum PathStatus: Sendable, Equatable {
        case satisfied
        case unsatisfied
        case requiresConnection
        /// No update from the monitor yet.
        case unknown
    }

    /// `data_state` from the status of a path monitor restricted to cellular.
    public static func dataState(cellularPath: PathStatus) -> DataState {
        switch cellularPath {
        case .satisfied: return .connected
        case .requiresConnection: return .connecting
        case .unsatisfied: return .disconnected
        case .unknown: return .unknown
        }
    }

    /// Interface types of the default path, reduced to what `transport` needs.
    public struct DefaultPath: Sendable, Equatable {
        public var status: PathStatus
        public var usesWifi: Bool
        public var usesCellular: Bool

        public init(status: PathStatus, usesWifi: Bool, usesCellular: Bool) {
            self.status = status
            self.usesWifi = usesWifi
            self.usesCellular = usesCellular
        }

        public static let unknown = DefaultPath(status: .unknown, usesWifi: false, usesCellular: false)
    }

    /// `transport`: the default network. Wi-Fi wins when a path uses both.
    public static func transport(defaultPath: DefaultPath) -> Transport {
        guard defaultPath.status == .satisfied else { return .none }
        if defaultPath.usesWifi { return .wifi }
        if defaultPath.usesCellular { return .cellular }
        return .other
    }

    /// What CoreTelephony says about the SIM that carries data.
    public enum DataService: Sendable, Equatable {
        /// iOS names no data service, so there is nothing to read.
        case noIdentifier
        /// iOS names the data service and gives no radio technology for it.
        case noTechnology
        /// A `CTRadioAccessTechnology` value, known to this build or not.
        case technology(String)
    }

    /// iOS has no service state API. A known technology on the data SIM is taken as "in
    /// service", and a data service without a technology as "no service", unless the
    /// cellular path is satisfied: those two contradict each other, so the radio counts as
    /// not read (ticket 0027). So does a path that has not been reported yet. Not verified on
    /// a device (airplane mode, emergency only).
    public static func snapshot(dataService: DataService, cellularPath: PathStatus, defaultPath: DefaultPath) -> RadioSnapshot {
        func reading(_ rat: RadioAccess) -> RadioReading {
            RadioReading(rat: rat, dataState: dataState(cellularPath: cellularPath),
                         transport: transport(defaultPath: defaultPath))
        }
        switch dataService {
        case .noIdentifier:
            return RadioSnapshot(reading: nil)
        case .noTechnology:
            switch cellularPath {
            case .unsatisfied, .requiresConnection: return RadioSnapshot(reading: reading(.none))
            case .satisfied, .unknown: return RadioSnapshot(reading: nil)
            }
        case .technology(let value):
            return RadioSnapshot(reading: rat(fromCoreTelephony: value).map(reading), rawTechnology: value)
        }
    }
}
