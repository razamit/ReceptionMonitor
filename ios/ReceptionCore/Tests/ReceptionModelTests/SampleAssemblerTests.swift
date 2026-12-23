import Foundation
import Testing
@testable import ReceptionModel

/// Samples and chunks built in Swift validate against the contract. With RC_EXPORT_DIR
/// set, they are also written there so the Node validator (Ajv) can check them:
/// `node schema/scripts/validate.mjs chunk <file>`.
@Suite struct SampleAssemblerTests {
    static let wall = Date(timeIntervalSince1970: 1_815_577_800)

    static func tick(fix: LocationFix?, probe: ProbeRecord? = nil, throughput: ThroughputRecord? = nil) -> RawTick {
        RawTick(index: 3, monoS: 1000, wallTime: wall, fix: fix,
                radio: RadioSnapshot(rat: .lte, dataState: .connected, transport: .wifi),
                device: DeviceSnapshot(batteryPct: 54, charging: true, screenOn: nil),
                probe: probe, throughput: throughput)
    }

    static let fix = LocationFix(
        reading: LocationReading(lat: 32.79412, lon: 35.00231, accuracyM: 12, speedMps: 21.4, timestamp: wall),
        ageS: 1.2)

    @Test func gpsSampleWithPassedProbe() {
        let tick = Self.tick(fix: Self.fix, probe: ProbeRecord(outcome: .passed(latencyMs: 84, connReused: true), colo: "TLV", asnGroup: "cellcom"))
        let s = SampleAssembler.sample(from: tick, placement: Placement(lat: 32.79410, lon: 35.00230, source: .gps), offsetS: 15)
        #expect(ContractValidator.validate(s).isEmpty)
        #expect(s.accuracyM == 12 && s.speedMps == 21.4 && s.probeOk == true && s.latencyMs == 84 && s.asnGroup == "cellcom")
        #expect(s.androidOnlyFieldsPresent.isEmpty && s.screenOn == nil)
    }

    @Test func interpolatedSampleCarriesNoAccuracyOrSpeed() {
        let tick = Self.tick(fix: Self.fix, probe: ProbeRecord(outcome: .failed(.timeout)))
        let s = SampleAssembler.sample(from: tick, placement: Placement(lat: 31.9, lon: 34.9, source: .interpolated), offsetS: 20)
        #expect(ContractValidator.validate(s).isEmpty)
        #expect(s.accuracyM == nil && s.speedMps == nil && s.probeOk == false && s.probeErr == .timeout && s.latencyMs == nil)
    }

    @Test func aTickWithoutARadioReadingKeepsItsOtherValuesAndNoRadioKey() throws {
        var tick = Self.tick(fix: Self.fix, probe: ProbeRecord(outcome: .passed(latencyMs: 84, connReused: true)))
        tick.radio = RadioSnapshot(reading: nil, rawTechnology: "CTRadioAccessTechnology6G")
        let s = SampleAssembler.sample(from: tick, placement: Placement(lat: 32.79410, lon: 35.00230, source: .gps), offsetS: 15)
        #expect(ContractValidator.validate(s).isEmpty)
        let text = String(decoding: try ContractCoding.encode(s), as: UTF8.self)
        #expect(text == #"{"accuracy_m":12,"battery_pct":54,"charging":true,"conn_reused":true,"lat":32.7941,"latency_ms":84,"loc_source":"gps","lon":35.0023,"probe_ok":true,"speed_mps":21.4,"t_offset_s":15}"#)
    }

    @Test func aTickWithoutServiceIsARealReading() {
        var tick = Self.tick(fix: nil)
        tick.radio = RadioSnapshot(rat: .none, dataState: .disconnected, transport: .wifi)
        let s = SampleAssembler.sample(from: tick, placement: Placement(lat: 32, lon: 35, source: .interpolated), offsetS: 0)
        #expect(ContractValidator.validate(s).isEmpty)
        #expect(s.rat == RadioAccess.none && s.inService == false && s.dataState == .disconnected && s.transport == .wifi)
    }

    @Test func outOfRangeValuesAreLeftOut() {
        var reading = Self.fix.reading
        reading.speedMps = 140
        let tick = Self.tick(
            fix: LocationFix(reading: reading, ageS: 0),
            probe: ProbeRecord(outcome: .passed(latencyMs: 90_000, connReused: false), connectMs: -3, colo: "tlv", asnGroup: "hot_mobile"),
            throughput: ThroughputRecord(down: .init(bytes: 20_000_000, ms: 100, kbps: 5), up: .init(bytes: 262_144, ms: 498, kbps: .infinity), error: .cut))
        let s = SampleAssembler.sample(from: tick, placement: Placement(lat: 32, lon: 35, source: .gps), offsetS: 0)
        #expect(ContractValidator.validate(s).isEmpty, "\(ContractValidator.validate(s))")
        #expect(s.speedMps == nil && s.latencyMs == 60000 && s.connectMs == nil && s.colo == nil && s.asnGroup == nil)
        #expect(s.downBytes == nil && s.downKbps == nil && s.upBytes == 262_144 && s.upKbps == nil && s.testErr == .cut)
    }

    @Test func iosChunkWithAndroidFieldIsRefusedAndStrippingFixesIt() throws {
        var s = SampleAssembler.sample(from: Self.tick(fix: Self.fix), placement: Placement(lat: 32, lon: 35, source: .gps), offsetS: 0)
        s.rsrp = -100
        s.cellId = 12345
        var chunk = ChunkRequest(rideId: "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10",
                                 rideSecret: "AQIDBAUGBwgJCgsMDQ4PEBESExQVFhcYGRobHB0eHyA",
                                 seq: 0, ride: try Self.header(sampleCount: 1), samples: [s])
        #expect(ContractValidator.validate(chunk).map(\.instancePath) == ["/samples/0"])
        chunk.samples = chunk.samples.map { $0.withoutAndroidOnlyFields() }
        #expect(ContractValidator.validate(chunk).isEmpty)
    }

    static func header(sampleCount: Int) throws -> RideHeader {
        RideHeader(
            geomVersion: "2026-12-28.1", platform: .ios, appVersion: "1.0.0", osVersion: "18",
            filterVersion: 1, budgetProfile: .light, consentVersion: 1, deviceMaker: "Apple",
            deviceModel: "iPhone16,1", operatorMccmnc: "42502", operatorSource: .user,
            startedHour: try IsraelHour.string(containing: wall), durationS: 595,
            sampleCount: sampleCount, testBytesDown: 1_048_576, testBytesUp: 262_144)
    }

    @Test func builtChunkValidatesAndExports() throws {
        var rng = SeededGenerator(seed: 7)
        let identity = RideIdentity.make(using: &rng)
        var samples: [Sample] = []
        for i in 0..<120 {
            let probe: ProbeRecord? = i % 3 == 0
                ? ProbeRecord(outcome: i % 9 == 0 ? .failed(.noNetwork) : .passed(latencyMs: 60 + Double(i), connReused: i > 0),
                              colo: "TLV", asnGroup: "cellcom")
                : nil
            let throughput: ThroughputRecord? = i == 60
                ? ThroughputRecord(down: .init(bytes: 1_048_576, ms: 455, kbps: 18432.5), up: .init(bytes: 262_144, ms: 498, kbps: 4210))
                : nil
            let source: LocSource = i % 10 == 0 ? .interpolated : .gps
            let tick = Self.tick(fix: Self.fix, probe: probe, throughput: throughput)
            samples.append(SampleAssembler.sample(
                from: tick, placement: Placement(lat: 32.0 + Double(i) / 1000, lon: 34.9, source: source), offsetS: i * 5))
        }
        let chunk = ChunkRequest(rideId: identity.rideId, rideSecret: identity.rideSecret, seq: 0,
                                 ride: try Self.header(sampleCount: samples.count), samples: samples)
        #expect(ContractValidator.validate(chunk).isEmpty)
        let finish = FinishRequest(rideId: identity.rideId, rideSecret: identity.rideSecret, chunkCount: 1, sampleCount: samples.count)
        #expect(ContractValidator.validate(finish).isEmpty)
        let delete = DeleteRequest(rideId: identity.rideId, rideSecret: identity.rideSecret)
        #expect(ContractValidator.validate(delete).isEmpty)

        // The encoded chunk decodes strictly back to the same value.
        let data = try ContractCoding.encode(chunk)
        #expect(try ContractCoding.decodeChunk(data) == chunk)

        if let dir = ProcessInfo.processInfo.environment["RC_EXPORT_DIR"] {
            let url = URL(fileURLWithPath: dir)
            try FileManager.default.createDirectory(at: url, withIntermediateDirectories: true)
            try data.write(to: url.appendingPathComponent("chunk-ios.json"))
            try ContractCoding.encode(finish).write(to: url.appendingPathComponent("finish-ios.json"))
            try ContractCoding.encode(delete).write(to: url.appendingPathComponent("delete-ios.json"))
        }
    }
}
