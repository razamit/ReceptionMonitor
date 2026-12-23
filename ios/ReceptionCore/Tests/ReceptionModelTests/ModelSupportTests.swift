import Foundation
import Testing
@testable import ReceptionModel

/// A small deterministic generator for reproducible random tests (SplitMix64).
struct SeededGenerator: RandomNumberGenerator {
    var state: UInt64
    init(seed: UInt64) { state = seed }
    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}

@Suite struct RideIdentityTests {
    @Test func thousandIdentitiesMatchTheSchemaPatterns() {
        var rng = SeededGenerator(seed: 42)
        var ids = Set<String>()
        for _ in 0..<1000 {
            let identity = RideIdentity.make(using: &rng)
            #expect(TextPatterns.rideId(identity.rideId), "\(identity.rideId)")
            #expect(TextPatterns.rideSecret(identity.rideSecret), "\(identity.rideSecret)")
            ids.insert(identity.rideId)
        }
        #expect(ids.count == 1000)
    }

    @Test func systemRandomIdentityIsValidAndFresh() {
        let a = RideIdentity.make()
        let b = RideIdentity.make()
        #expect(TextPatterns.rideId(a.rideId) && TextPatterns.rideSecret(a.rideSecret))
        #expect(a != b)
    }

    @Test func base64URLMatchesKnownVector() {
        // Bytes 1...32: the secret used by the shared fixtures.
        let bytes = (1...32).map { UInt8($0) }
        #expect(RideIdentity.base64URL(bytes) == "AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA")
        #expect(RideIdentity.base64URL([0xFB, 0xFF]) == "-_8")
    }

    @Test func uuidLayout() {
        let bytes: [UInt8] = [0x6f, 0x1c, 0x0c, 0x1e, 0x8f, 0x0a, 0x4b, 0x7e, 0x9d, 0x53, 0x2a, 0x4c, 0x1e, 0x7b, 0x9f, 0x10]
        #expect(RideIdentity.uuidString(bytes) == "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10")
    }
}

@Suite struct IsraelHourTests {
    // Expected values computed with Python zoneinfo (Asia/Jerusalem).
    @Test(arguments: [
        (1_799_127_000.0, "2027-01-05T07:00:00+02:00"),
        (1_815_577_800.0, "2027-07-14T18:00:00+03:00"),
        (1_824_935_400.0, "2027-10-31T01:00:00+03:00"),  // 01:30 summer time, before the clocks go back
        (1_824_939_000.0, "2027-10-31T01:00:00+02:00"),  // 01:30 again, winter time
        (1_806_019_140.0, "2027-03-26T01:00:00+02:00"),  // last minute of winter time
        (1_806_019_200.0, "2027-03-26T03:00:00+03:00"),  // first minute of summer time
        (1_798_754_400.0, "2027-01-01T00:00:00+02:00"),
    ])
    func formatsInIsraelTime(epoch: Double, expected: String) throws {
        let value = try IsraelHour.string(containing: Date(timeIntervalSince1970: epoch))
        #expect(value == expected)
        #expect(TextPatterns.startedHour(value))
    }

    @Test func outsideTheSchemaYearsFailsClosed() {
        #expect(throws: IsraelHour.Failure.outOfRange) {
            try IsraelHour.string(containing: Date(timeIntervalSince1970: 0))
        }
    }
}

@Suite struct RecordingParamsTests {
    @Test func defaultsEqualParamsJSON() throws {
        let fromFile = try RecordingParams(paramsJSON: Fixtures.params())
        #expect(fromFile == RecordingParams())
    }
}

@Suite struct RadioMappingTests {
    @Test(arguments: [
        ("CTRadioAccessTechnologyGPRS", RadioAccess.g2), ("CTRadioAccessTechnologyEdge", .g2),
        ("CTRadioAccessTechnologyCDMA1x", .g2), ("CTRadioAccessTechnologyWCDMA", .g3),
        ("CTRadioAccessTechnologyHSDPA", .g3), ("CTRadioAccessTechnologyHSUPA", .g3),
        ("CTRadioAccessTechnologyCDMAEVDORev0", .g3), ("CTRadioAccessTechnologyCDMAEVDORevA", .g3),
        ("CTRadioAccessTechnologyCDMAEVDORevB", .g3), ("CTRadioAccessTechnologyeHRPD", .g3),
        ("CTRadioAccessTechnologyLTE", .lte), ("CTRadioAccessTechnologyNRNSA", .nr),
        ("CTRadioAccessTechnologyNR", .nr),
    ])
    func mapsEveryCoreTelephonyValue(value: String, rat: RadioAccess) {
        #expect(RadioMapping.rat(fromCoreTelephony: value) == rat)
        for path in Self.paths {
            let s = RadioMapping.snapshot(dataService: .technology(value), cellularPath: path, defaultPath: .unknown)
            #expect(s.reading == RadioReading(rat: rat, dataState: RadioMapping.dataState(cellularPath: path), transport: .none))
            #expect(s.reading?.inService == true && s.rawTechnology == value)
        }
    }

    static let paths: [RadioMapping.PathStatus] = [.satisfied, .unsatisfied, .requiresConnection, .unknown]

    @Test(arguments: paths)
    func noDataServiceIdentifierIsNotRead(path: RadioMapping.PathStatus) {
        let s = RadioMapping.snapshot(dataService: .noIdentifier, cellularPath: path,
                                      defaultPath: .init(status: .satisfied, usesWifi: true, usesCellular: false))
        #expect(s == RadioSnapshot(reading: nil))
    }

    /// The only way to `in_service: false`: an identifier, no technology for it, and a
    /// cellular path that is not satisfied.
    @Test(arguments: [
        (RadioMapping.PathStatus.unsatisfied, DataState.disconnected),
        (.requiresConnection, .connecting),
    ])
    func noTechnologyMeansNoService(path: RadioMapping.PathStatus, dataState: DataState) {
        let s = RadioMapping.snapshot(dataService: .noTechnology, cellularPath: path,
                                      defaultPath: .init(status: .satisfied, usesWifi: true, usesCellular: false))
        #expect(s == RadioSnapshot(rat: .none, dataState: dataState, transport: .wifi))
        #expect(s.reading?.inService == false)
    }

    /// Satisfied contradicts "no service". Before the first report of the monitor nobody knows.
    @Test(arguments: [RadioMapping.PathStatus.satisfied, .unknown])
    func noTechnologyNeedsAPathThatIsDownToMeanNoService(path: RadioMapping.PathStatus) {
        let s = RadioMapping.snapshot(dataService: .noTechnology, cellularPath: path, defaultPath: .unknown)
        #expect(s == RadioSnapshot(reading: nil))
    }

    @Test(arguments: paths)
    func unknownTechnologyIsNotReadAndKeepsTheRawValue(path: RadioMapping.PathStatus) {
        for value in ["CTRadioAccessTechnology6G", ""] {
            let s = RadioMapping.snapshot(dataService: .technology(value), cellularPath: path,
                                          defaultPath: .init(status: .satisfied, usesWifi: false, usesCellular: true))
            #expect(s == RadioSnapshot(reading: nil, rawTechnology: value))
        }
    }

    @Test func transportPrefersWifiAndNeedsASatisfiedPath() {
        #expect(RadioMapping.transport(defaultPath: .init(status: .satisfied, usesWifi: true, usesCellular: true)) == .wifi)
        #expect(RadioMapping.transport(defaultPath: .init(status: .satisfied, usesWifi: false, usesCellular: false)) == .other)
        #expect(RadioMapping.transport(defaultPath: .init(status: .unsatisfied, usesWifi: true, usesCellular: false)) == .none)
        #expect(RadioMapping.dataState(cellularPath: .requiresConnection) == .connecting)
        #expect(RadioMapping.dataState(cellularPath: .unknown) == .unknown)
    }
}
