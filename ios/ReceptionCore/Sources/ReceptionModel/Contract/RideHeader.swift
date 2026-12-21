// Ride header, sent once in chunk 0 (schema/v1/ride.schema.json, plan section 2).
// Optional fields are omitted from JSON when nil, never written as null.

public struct Attestation: Codable, Sendable, Equatable {
    public var kind: AttestationKind
    public var token: String

    public init(kind: AttestationKind, token: String) {
        self.kind = kind
        self.token = token
    }

    enum CodingKeys: String, CodingKey, CaseIterable {
        case kind, token
    }

    static let keyShape = KeyShape.object(CodingKeys.allCases.map(\.rawValue))
}

public struct RideHeader: Codable, Sendable, Equatable {
    public var schemaVersion: Int
    public var geomVersion: String
    public var platform: Platform
    public var appVersion: String
    public var osVersion: String
    public var filterVersion: Int
    public var budgetProfile: BudgetProfile
    public var consentVersion: Int
    public var deviceMaker: String
    public var deviceModel: String
    public var operatorMccmnc: String
    public var operatorName: String?
    public var operatorSource: OperatorSource
    public var simMccmnc: String?
    public var roaming: Bool?
    public var multiSim: Bool?
    public var startedHour: String
    public var durationS: Int
    public var sampleCount: Int
    public var testBytesDown: Int
    public var testBytesUp: Int
    public var lateralP50M: Double?
    public var lateralP90M: Double?
    public var attestation: Attestation?

    public init(
        schemaVersion: Int = 1,
        geomVersion: String,
        platform: Platform,
        appVersion: String,
        osVersion: String,
        filterVersion: Int,
        budgetProfile: BudgetProfile,
        consentVersion: Int,
        deviceMaker: String,
        deviceModel: String,
        operatorMccmnc: String,
        operatorName: String? = nil,
        operatorSource: OperatorSource,
        simMccmnc: String? = nil,
        roaming: Bool? = nil,
        multiSim: Bool? = nil,
        startedHour: String,
        durationS: Int,
        sampleCount: Int,
        testBytesDown: Int,
        testBytesUp: Int,
        lateralP50M: Double? = nil,
        lateralP90M: Double? = nil,
        attestation: Attestation? = nil
    ) {
        self.schemaVersion = schemaVersion
        self.geomVersion = geomVersion
        self.platform = platform
        self.appVersion = appVersion
        self.osVersion = osVersion
        self.filterVersion = filterVersion
        self.budgetProfile = budgetProfile
        self.consentVersion = consentVersion
        self.deviceMaker = deviceMaker
        self.deviceModel = deviceModel
        self.operatorMccmnc = operatorMccmnc
        self.operatorName = operatorName
        self.operatorSource = operatorSource
        self.simMccmnc = simMccmnc
        self.roaming = roaming
        self.multiSim = multiSim
        self.startedHour = startedHour
        self.durationS = durationS
        self.sampleCount = sampleCount
        self.testBytesDown = testBytesDown
        self.testBytesUp = testBytesUp
        self.lateralP50M = lateralP50M
        self.lateralP90M = lateralP90M
        self.attestation = attestation
    }

    enum CodingKeys: String, CodingKey, CaseIterable {
        case schemaVersion = "schema_version"
        case geomVersion = "geom_version"
        case platform
        case appVersion = "app_version"
        case osVersion = "os_version"
        case filterVersion = "filter_version"
        case budgetProfile = "budget_profile"
        case consentVersion = "consent_version"
        case deviceMaker = "device_maker"
        case deviceModel = "device_model"
        case operatorMccmnc = "operator_mccmnc"
        case operatorName = "operator_name"
        case operatorSource = "operator_source"
        case simMccmnc = "sim_mccmnc"
        case roaming
        case multiSim = "multi_sim"
        case startedHour = "started_hour"
        case durationS = "duration_s"
        case sampleCount = "sample_count"
        case testBytesDown = "test_bytes_down"
        case testBytesUp = "test_bytes_up"
        case lateralP50M = "lateral_p50_m"
        case lateralP90M = "lateral_p90_m"
        case attestation
    }

    static let keyShape = KeyShape.object(
        CodingKeys.allCases.map(\.rawValue),
        nested: [CodingKeys.attestation.rawValue: Attestation.keyShape],
        integers: [
            "schema_version", "filter_version", "consent_version", "duration_s", "sample_count",
            "test_bytes_down", "test_bytes_up",
        ]
    )
}
