// Enumerations of the v1 data contract (schema/v1/*.schema.json).
// Raw values are the exact strings of the schema enums.

public enum Platform: String, Codable, Sendable, CaseIterable {
    case android
    case ios
}

public enum BudgetProfile: String, Codable, Sendable, CaseIterable {
    case light
    case detailed
}

public enum OperatorSource: String, Codable, Sendable, CaseIterable {
    case api
    case user
}

public enum AttestationKind: String, Codable, Sendable, CaseIterable {
    case playIntegrity = "play_integrity"
    case appAttest = "app_attest"
}

public enum LocSource: String, Codable, Sendable, CaseIterable {
    case gps
    case interpolated
    case extrapolated
}

/// Radio access technology of the data connection (`rat`).
public enum RadioAccess: String, Codable, Sendable, CaseIterable {
    case none = "NONE"
    case g2 = "2G"
    case g3 = "3G"
    case lte = "LTE"
    case nr = "NR"
}

public enum DataState: String, Codable, Sendable, CaseIterable {
    case connected
    case connecting
    case disconnected
    case suspended
    case unknown
}

/// The phone's default network at the tick (`transport`).
public enum Transport: String, Codable, Sendable, CaseIterable {
    case cellular
    case wifi
    case none
    case other
}

/// Android only (`display_override`).
public enum DisplayOverride: String, Codable, Sendable, CaseIterable {
    case none = "NONE"
    case lteCA = "LTE_CA"
    case lteAdvancedPro = "LTE_ADVANCED_PRO"
    case nrNSA = "NR_NSA"
    case nrAdvanced = "NR_ADVANCED"
}

public enum ProbeError: String, Codable, Sendable, CaseIterable {
    case timeout
    case noNetwork = "no_network"
    case dns
    case connect
    case tls
    case http
    case endpoint
    case other
}

public enum TestError: String, Codable, Sendable, CaseIterable {
    case timeout
    case cut
    case noNetwork = "no_network"
    case dns
    case connect
    case tls
    case http
    case endpoint
    case other
}
