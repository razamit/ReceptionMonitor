import Foundation
import ReceptionModel
import ReceptionPrivacy
import ReceptionRecorder
@testable import ReceptionUpload

/// Shared helpers: repo paths, privacy fixture recordings as stored ticks, a manual
/// monotonic clock and temporary folders.
enum TestSupport {
    static let repoRoot: URL = {
        if let env = ProcessInfo.processInfo.environment["RC_REPO_ROOT"] { return URL(fileURLWithPath: env) }
        var dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        while dir.path != "/" {
            if FileManager.default.fileExists(atPath: dir.appendingPathComponent("schema/fixtures/ingest").path) {
                return dir
            }
            dir = dir.deletingLastPathComponent()
        }
        fatalError("schema/fixtures/ingest not found above \(#filePath)")
    }()

    static func url(_ path: String) -> URL { repoRoot.appendingPathComponent(path) }

    static func json(_ path: String) throws -> Any {
        try JSONSerialization.jsonObject(with: Data(contentsOf: url(path)))
    }

    static func tempDir(_ name: String = "upload") -> URL {
        let dir = FileManager.default.temporaryDirectory
            .appendingPathComponent("rc-\(name)-\(UUID().uuidString)", isDirectory: true)
        try? FileManager.default.createDirectory(at: dir, withIntermediateDirectories: true)
        return dir
    }

    static func uploadParams() throws -> UploadParams {
        try UploadParams(paramsJSON: Data(contentsOf: url("schema/params.json")))
    }

    // MARK: privacy fixtures

    static func filter(geometry name: String) throws -> PrivacyFilter {
        let params = try FilterParams(paramsJSON: Data(contentsOf: url("schema/params.json")))
        let bundle = try PhoneBundle.decode(Data(contentsOf: url("schema/geometry/\(name)/phone_bundle.json")))
        return PrivacyFilter(geometry: try TrackGeometry(bundle: bundle), params: params)
    }

    struct PrivacyCase {
        let id: String
        let geometry: String
        let recording: FilterRecording
        let expectedRides: Int
    }

    static func privacyCase(_ id: String) throws -> PrivacyCase {
        let raw = try json("schema/fixtures/privacy/cases/\(id).json") as! [String: Any]
        let head = raw["case"] as! [String: Any]
        let rec = raw["recording"] as! [String: Any]
        let ticks = (rec["ticks"] as! [[Any]]).map { a -> FilterTick in
            guard a.count > 1 else { return FilterTick(tMs: num(a[0])) }
            return FilterTick(tMs: num(a[0]), fix: FilterFix(lat: num(a[1]), lon: num(a[2]), accM: num(a[3]),
                                                             fixTMs: num(a[4]), speedMps: num(a[5]),
                                                             mock: a[6] as? Bool))
        }
        let expected = raw["expected"] as! [String: Any]
        return PrivacyCase(id: id, geometry: head["geometry"] as! String,
                           recording: FilterRecording(filterVersion: rec["filter_version"] as? Int,
                                                      geomVersion: rec["geom_version"] as? String,
                                                      wallMsAtT0: num(rec["wall_ms_at_t0"]), ticks: ticks),
                           expectedRides: (expected["rides"] as? [Any])?.count ?? 0)
    }

    /// Privacy fixture cases on a real geometry with `ok` and at least one ride.
    static func realRideCaseIDs() throws -> [String] {
        let manifest = try json("schema/fixtures/privacy/manifest.json") as! [String: Any]
        return (manifest["cases"] as! [String]).filter { $0.hasPrefix("g") }
    }

    static func num(_ x: Any?) -> Double? { (x as? NSNumber)?.doubleValue }

    /// Stored ticks for a recording: its times and fixes, plus radio, probe and device
    /// values that differ from tick to tick. `salt` changes the non-location values only.
    static func rawTicks(_ rec: FilterRecording, salt: Int = 0, shiftWallMs: Double = 0) -> [RawTick] {
        let wall = (rec.wallMsAtT0 ?? 0) + shiftWallMs
        return rec.ticks.enumerated().map { i, t in
            let tMs = t.tMs ?? 0
            let fix = t.fix.map { f in
                LocationFix(reading: LocationReading(lat: f.lat ?? .nan, lon: f.lon ?? .nan, accuracyM: f.accM ?? .nan,
                                                     speedMps: f.speedMps, timestamp: Date(timeIntervalSince1970: 0),
                                                     isSimulated: f.mock ?? false),
                            ageS: (tMs - (f.fixTMs ?? .nan)) / 1000)
            }
            let k = i + salt
            return RawTick(index: i, monoS: tMs / 1000, wallTime: Date(timeIntervalSince1970: (wall + tMs) / 1000), fix: fix,
                           radio: RadioSnapshot(rat: k % 7 == 0 ? .nr : .lte, inService: true, dataState: .connected,
                                                transport: .cellular),
                           device: DeviceSnapshot(batteryPct: 90 - (k % 80), charging: k % 5 == 0, screenOn: k % 2 == 0),
                           probe: k % 3 == 0 ? ProbeRecord(outcome: .passed(latencyMs: Double(40 + k % 50), connReused: true),
                                                           colo: "TLV", asnGroup: "cellcom") : nil)
        }
    }

    static let template = RideHeader(
        geomVersion: "", platform: .ios, appVersion: "1.0.0", osVersion: "18", filterVersion: 1,
        budgetProfile: .light, consentVersion: 1, deviceMaker: "Apple", deviceModel: "iPhone16,1",
        operatorMccmnc: "42502", operatorSource: .user, startedHour: "", durationS: 0, sampleCount: 0,
        testBytesDown: 0, testBytesUp: 0)
}

/// A monotonic clock the test moves by hand. `wall` exists only so clock jumps have
/// something to move; the queue must never read it.
final class ManualClock: MonotonicSource, @unchecked Sendable {
    private let lock = NSLock()
    private var mono: Double
    private(set) var wall: Double = 1_800_000_000

    init(mono: Double = 5_000) { self.mono = mono }

    func monotonicNow() -> Double {
        lock.lock()
        defer { lock.unlock() }
        return mono
    }

    func advance(_ s: Double) {
        lock.lock()
        mono += s
        wall += s
        lock.unlock()
    }

    func jumpWall(_ s: Double) {
        lock.lock()
        wall += s
        lock.unlock()
    }

    /// A reboot: the monotonic clock starts again near zero.
    func reboot(to value: Double = 30) {
        lock.lock()
        mono = value
        lock.unlock()
    }
}

/// Answers every request as a healthy server would and keeps what was sent.
final class RecordingTransport: UploadTransport, @unchecked Sendable {
    private let lock = NSLock()
    private(set) var requests: [UploadRequest] = []

    func send(_ request: UploadRequest) async throws -> TransportOutcome {
        lock.withLock { requests.append(request) }
        let status: String
        switch request.call {
        case .chunk: status = "stored"
        case .finish: status = "accepted"
        case .delete: status = "deleted"
        }
        return .answered(status: 200, body: Data("{\"status\":\"\(status)\"}".utf8), retryAfterHeader: nil)
    }

    func cancel(rideId: String) async {}

    /// The JSON bodies sent, gunzipped.
    func jsonBodies() throws -> [Data] {
        try requests.map { try Gzip.decompress($0.body) }
    }
}
