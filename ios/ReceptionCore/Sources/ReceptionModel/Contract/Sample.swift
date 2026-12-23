// One sample per 5 s tick of a kept leg (schema/v1/sample.schema.json, plan section 2).
// Absent values are omitted from JSON, never written as null. The Android-only fields
// are part of the shared contract; an iPhone never fills them.

public struct Sample: Codable, Sendable, Equatable {
    public var tOffsetS: Int
    public var lat: Double
    public var lon: Double
    public var locSource: LocSource
    public var accuracyM: Double?
    public var speedMps: Double?
    /// `rat`, `in_service`, `data_state` and `transport` are one group: all present, or all
    /// absent because the radio was not read at this tick. Set only through `init`.
    public private(set) var rat: RadioAccess?
    public private(set) var inService: Bool?
    public private(set) var dataState: DataState?
    public private(set) var transport: Transport?
    public var displayOverride: DisplayOverride?
    public var rsrp: Int?
    public var rsrq: Int?
    public var rssi: Int?
    public var sinr: Int?
    public var cqi: Int?
    public var timingAdvance: Int?
    public var nrSsRsrp: Int?
    public var nrSsRsrq: Int?
    public var nrSsSinr: Int?
    public var pci: Int?
    public var tac: Int?
    public var arfcn: Int?
    public var band: Int?
    public var bandwidthKhz: Int?
    public var neighbourCount: Int?
    public var cellInfoAgeMs: Int?
    public var cellId: Int64?
    public var latencyMs: Double?
    public var probeOk: Bool?
    public var probeErr: ProbeError?
    public var connReused: Bool?
    public var connectMs: Double?
    public var colo: String?
    public var asnGroup: String?
    public var downKbps: Double?
    public var downBytes: Int?
    public var downMs: Int?
    public var upKbps: Double?
    public var upBytes: Int?
    public var upMs: Int?
    public var testErr: TestError?
    public var batteryPct: Int?
    public var charging: Bool?
    public var screenOn: Bool?

    /// The required fields and the radio group (nil when the radio was not read); set the
    /// other optional fields as properties.
    public init(
        tOffsetS: Int,
        lat: Double,
        lon: Double,
        locSource: LocSource,
        radio: RadioReading?
    ) {
        self.tOffsetS = tOffsetS
        self.lat = lat
        self.lon = lon
        self.locSource = locSource
        rat = radio?.rat
        inService = radio?.inService
        dataState = radio?.dataState
        transport = radio?.transport
    }

    enum CodingKeys: String, CodingKey, CaseIterable {
        case tOffsetS = "t_offset_s"
        case lat, lon
        case locSource = "loc_source"
        case accuracyM = "accuracy_m"
        case speedMps = "speed_mps"
        case rat
        case inService = "in_service"
        case dataState = "data_state"
        case transport
        case displayOverride = "display_override"
        case rsrp, rsrq, rssi, sinr, cqi
        case timingAdvance = "timing_advance"
        case nrSsRsrp = "nr_ss_rsrp"
        case nrSsRsrq = "nr_ss_rsrq"
        case nrSsSinr = "nr_ss_sinr"
        case pci, tac, arfcn, band
        case bandwidthKhz = "bandwidth_khz"
        case neighbourCount = "neighbour_count"
        case cellInfoAgeMs = "cell_info_age_ms"
        case cellId = "cell_id"
        case latencyMs = "latency_ms"
        case probeOk = "probe_ok"
        case probeErr = "probe_err"
        case connReused = "conn_reused"
        case connectMs = "connect_ms"
        case colo
        case asnGroup = "asn_group"
        case downKbps = "down_kbps"
        case downBytes = "down_bytes"
        case downMs = "down_ms"
        case upKbps = "up_kbps"
        case upBytes = "up_bytes"
        case upMs = "up_ms"
        case testErr = "test_err"
        case batteryPct = "battery_pct"
        case charging
        case screenOn = "screen_on"
    }

    static let keyShape = KeyShape.object(
        CodingKeys.allCases.map(\.rawValue),
        integers: [
            "t_offset_s", "rsrp", "rsrq", "rssi", "sinr", "cqi", "timing_advance", "nr_ss_rsrp",
            "nr_ss_rsrq", "nr_ss_sinr", "pci", "tac", "arfcn", "band", "bandwidth_khz",
            "neighbour_count", "cell_info_age_ms", "cell_id", "down_bytes", "down_ms", "up_bytes",
            "up_ms", "battery_pct",
        ]
    )

    /// Sample fields only Android can measure. An iOS ride with any of them is refused
    /// (chunk.schema.json). Equals the sample fields that disclosure.json marks
    /// platforms [android]; a test checks it.
    public static let androidOnlyKeys: [String] = [
        "display_override", "rsrp", "rsrq", "rssi", "sinr", "cqi", "timing_advance",
        "nr_ss_rsrp", "nr_ss_rsrq", "nr_ss_sinr", "pci", "arfcn", "band", "bandwidth_khz",
        "neighbour_count", "cell_info_age_ms", "tac", "cell_id",
    ]

    /// The Android-only fields this sample carries, by JSON key.
    public var androidOnlyFieldsPresent: [String] {
        let present: [(String, Bool)] = [
            ("display_override", displayOverride != nil), ("rsrp", rsrp != nil), ("rsrq", rsrq != nil),
            ("rssi", rssi != nil), ("sinr", sinr != nil), ("cqi", cqi != nil),
            ("timing_advance", timingAdvance != nil), ("nr_ss_rsrp", nrSsRsrp != nil),
            ("nr_ss_rsrq", nrSsRsrq != nil), ("nr_ss_sinr", nrSsSinr != nil), ("pci", pci != nil),
            ("arfcn", arfcn != nil), ("band", band != nil), ("bandwidth_khz", bandwidthKhz != nil),
            ("neighbour_count", neighbourCount != nil), ("cell_info_age_ms", cellInfoAgeMs != nil),
            ("tac", tac != nil), ("cell_id", cellId != nil),
        ]
        return present.filter(\.1).map(\.0)
    }

    /// The same sample with every Android-only field removed.
    public func withoutAndroidOnlyFields() -> Sample {
        var s = self
        s.displayOverride = nil
        s.rsrp = nil; s.rsrq = nil; s.rssi = nil; s.sinr = nil; s.cqi = nil; s.timingAdvance = nil
        s.nrSsRsrp = nil; s.nrSsRsrq = nil; s.nrSsSinr = nil
        s.pci = nil; s.arfcn = nil; s.band = nil; s.bandwidthKhz = nil
        s.neighbourCount = nil; s.cellInfoAgeMs = nil; s.tac = nil; s.cellId = nil
        return s
    }
}
