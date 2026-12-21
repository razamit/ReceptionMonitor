import Foundation
import ReceptionModel
@testable import ReceptionPrivacy

/// Builds stored ticks from a filter recording and the upload bytes of its rides, so the
/// tests can compare what would leave the phone.
enum UploadHarness {
    /// Stored ticks for a recording: the same times and fixes, plus radio, probe and
    /// device values that differ from tick to tick.
    static func rawTicks(_ rec: FilterRecording) -> [RawTick] {
        let wall = rec.wallMsAtT0 ?? 0
        return rec.ticks.enumerated().map { i, t in
            let tMs = t.tMs ?? 0
            let fix = t.fix.map { f in
                LocationFix(reading: LocationReading(lat: f.lat ?? .nan, lon: f.lon ?? .nan, accuracyM: f.accM ?? .nan,
                                                     speedMps: f.speedMps, timestamp: Date(timeIntervalSince1970: 0),
                                                     isSimulated: f.mock ?? false),
                            ageS: (tMs - (f.fixTMs ?? .nan)) / 1000)
            }
            return RawTick(index: i, monoS: tMs / 1000, wallTime: Date(timeIntervalSince1970: (wall + tMs) / 1000), fix: fix,
                           radio: RadioSnapshot(rat: i % 7 == 0 ? .nr : .lte, inService: true, dataState: .connected,
                                                transport: .cellular),
                           device: DeviceSnapshot(batteryPct: 90 - i / 100, charging: false, screenOn: i % 2 == 0),
                           probe: i % 3 == 0 ? ProbeRecord(outcome: .passed(latencyMs: Double(40 + i % 50), connReused: true),
                                                           colo: "TLV", asnGroup: "cellcom") : nil)
        }
    }

    static let template = RideHeader(
        geomVersion: "", platform: .ios, appVersion: "1.0.0", osVersion: "18", filterVersion: 1,
        budgetProfile: .light, consentVersion: 1, deviceMaker: "Apple", deviceModel: "iPhone16,1",
        operatorMccmnc: "42502", operatorSource: .user, startedHour: "", durationS: 0, sampleCount: 0,
        testBytesDown: 0, testBytesUp: 0)

    /// Chunk 0 of every ride with a fixed ride ID and secret: the upload, header included.
    static func uploadBytes(_ ticks: [RawTick], filter: PrivacyFilter) throws -> Data {
        let (_, rides) = RidePackager.filterAndPackage(ticks, filter: filter)
        var out = Data()
        for (k, ride) in rides.enumerated() {
            var header = ride.header(from: template)
            header.geomVersion = filter.geometry.geomVersion
            let chunk = ChunkRequest(rideId: "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f1\(k % 10)", rideSecret: "fixed-secret-\(k)",
                                     seq: 0, ride: header, samples: ride.samples)
            out.append(try ContractCoding.encode(chunk))
        }
        return out
    }
}
