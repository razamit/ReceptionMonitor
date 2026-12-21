// Pure mappings from iOS platform values to contract values, kept here so they are
// tested on Linux. The Apple readers only pass strings and plain enums in.

public enum RadioMapping {
    /// Maps a `CTRadioAccessTechnology` value (its string form) to `rat`.
    /// Nil means no service on the data SIM. An unknown future value maps to `.none`
    /// with `isKnown` false so the caller can keep the raw string.
    public static func rat(fromCoreTelephony value: String?) -> (rat: RadioAccess, isKnown: Bool) {
        guard let value else { return (.none, true) }
        switch value {
        case "CTRadioAccessTechnologyGPRS", "CTRadioAccessTechnologyEdge", "CTRadioAccessTechnologyCDMA1x":
            return (.g2, true)
        case "CTRadioAccessTechnologyWCDMA", "CTRadioAccessTechnologyHSDPA", "CTRadioAccessTechnologyHSUPA",
             "CTRadioAccessTechnologyCDMAEVDORev0", "CTRadioAccessTechnologyCDMAEVDORevA",
             "CTRadioAccessTechnologyCDMAEVDORevB", "CTRadioAccessTechnologyeHRPD":
            return (.g3, true)
        case "CTRadioAccessTechnologyLTE":
            return (.lte, true)
        case "CTRadioAccessTechnologyNRNSA", "CTRadioAccessTechnologyNR":
            return (.nr, true)
        default:
            return (.none, false)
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

    /// iOS has no service state API: any radio technology on the data SIM, known or not,
    /// is taken as "in service". Not verified on a device (airplane mode, emergency only).
    public static func snapshot(coreTelephony value: String?, cellularPath: PathStatus, defaultPath: DefaultPath) -> RadioSnapshot {
        let mapped = rat(fromCoreTelephony: value)
        return RadioSnapshot(
            rat: mapped.rat,
            inService: value != nil,
            dataState: dataState(cellularPath: cellularPath),
            transport: transport(defaultPath: defaultPath),
            rawTechnology: value
        )
    }
}
