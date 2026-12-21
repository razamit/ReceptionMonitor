import Foundation
import ReceptionModel
@testable import ReceptionPrivacy

/// Loads the privacy fixture format of `schema/fixtures/privacy/README.md` and compares a
/// filter result with an expected one by the pass rule of SPEC.md section 5. Nothing of
/// the reference model is ported here: the expected values are read, never computed.
enum PrivacyCases {
    static let repoRoot: URL = {
        if let env = ProcessInfo.processInfo.environment["RC_REPO_ROOT"] {
            return URL(fileURLWithPath: env)
        }
        var dir = URL(fileURLWithPath: #filePath).deletingLastPathComponent()
        while dir.path != "/" {
            if FileManager.default.fileExists(atPath: dir.appendingPathComponent("schema/fixtures/privacy").path) {
                return dir
            }
            dir = dir.deletingLastPathComponent()
        }
        fatalError("schema/fixtures/privacy not found above \(#filePath)")
    }()

    static var fixtureDir: URL { repoRoot.appendingPathComponent("schema/fixtures/privacy") }

    static func params() throws -> FilterParams {
        try FilterParams(paramsJSON: Data(contentsOf: repoRoot.appendingPathComponent("schema/params.json")))
    }

    static func latestGeomVersion() throws -> String {
        try String(contentsOf: repoRoot.appendingPathComponent("schema/geometry/LATEST"), encoding: .utf8)
            .trimmingCharacters(in: .whitespacesAndNewlines)
    }

    /// Geometry by name: a synthetic bundle in `dir/geometry/`, else a real version.
    final class GeometryCache: @unchecked Sendable {
        private var cache: [String: TrackGeometry] = [:]
        private let lock = NSLock()
        let dir: URL

        init(dir: URL) { self.dir = dir }

        func geometry(_ name: String) throws -> TrackGeometry {
            lock.lock()
            defer { lock.unlock() }
            if let g = cache[name] { return g }
            let local = dir.appendingPathComponent("geometry/\(name).json")
            let url = FileManager.default.fileExists(atPath: local.path)
                ? local
                : repoRoot.appendingPathComponent("schema/geometry/\(name)/phone_bundle.json")
            let g = try TrackGeometry(bundle: PhoneBundle.decode(Data(contentsOf: url)))
            cache[name] = g
            return g
        }
    }

    struct Case {
        let id: String
        let geometry: String
        let recording: FilterRecording
        let expected: [String: Any]
        let raw: [String: Any]
    }

    static func caseIDs(in dir: URL) throws -> [String] {
        let manifest = try parse(Data(contentsOf: dir.appendingPathComponent("manifest.json")))
        return ((manifest as? [String: Any])?["cases"] as? [Any])?.compactMap { $0 as? String } ?? []
    }

    static func load(_ id: String, in dir: URL) throws -> Case {
        let data = try Data(contentsOf: dir.appendingPathComponent("cases/\(id).json"))
        let raw = try parse(data) as! [String: Any]
        let head = raw["case"] as! [String: Any]
        return Case(id: id, geometry: head["geometry"] as! String,
                    recording: recording(raw["recording"] as! [String: Any]),
                    expected: raw["expected"] as! [String: Any], raw: raw)
    }

    /// JSON to plain values with `JSONDecoder`. Linux `JSONSerialization` is not correctly
    /// rounded (it read 32.792808127333224 as 32.79280812733324), which flips ties that
    /// the model decides in the last bit. Whole numbers become `Int`.
    static func parse(_ data: Data) throws -> Any {
        plain(try JSONDecoder().decode(JSONValue.self, from: data))
    }

    private static func plain(_ v: JSONValue) -> Any {
        switch v {
        case .null: return NSNull()
        case let .bool(b): return b
        case let .number(x): return x == x.rounded() && abs(x) < 9e15 ? Int(x) as Any : x as Any
        case let .string(s): return s
        case let .array(a): return a.map(plain)
        case let .object(o): return o.mapValues(plain)
        }
    }

    static func recording(_ r: [String: Any]) -> FilterRecording {
        let ticks = (r["ticks"] as! [Any]).map { tick($0 as! [Any]) }
        return FilterRecording(filterVersion: r["filter_version"] as? Int, geomVersion: r["geom_version"] as? String,
                               wallMsAtT0: num(r["wall_ms_at_t0"]), ticks: ticks)
    }

    /// `[t_ms]` or `[t_ms, lat, lon, acc_m, fix_t_ms, speed_mps, mock]`.
    static func tick(_ a: [Any]) -> FilterTick {
        let t = num(a[0])
        guard a.count > 1 else { return FilterTick(tMs: t) }
        return FilterTick(tMs: t, fix: FilterFix(lat: num(a[1]), lon: num(a[2]), accM: num(a[3]), fixTMs: num(a[4]),
                                                 speedMps: num(a[5]), mock: bool(a[6])))
    }

    static func encodeTick(_ t: FilterTick) -> [Any] {
        let n = { (x: Double?) -> Any in x.map { $0 as Any } ?? NSNull() }
        guard let f = t.fix else { return [n(t.tMs)] }
        return [n(t.tMs), n(f.lat), n(f.lon), n(f.accM), n(f.fixTMs), n(f.speedMps), f.mock.map { $0 as Any } ?? NSNull()]
    }

    static func num(_ x: Any?) -> Double? {
        switch x {
        case let i as Int: return Double(i)
        case let d as Double: return d
        default: return nil
        }
    }

    static func bool(_ x: Any?) -> Bool? {
        guard let x, !(x is NSNull) else { return nil }
        return x as? Bool
    }

    /// The first difference between a result and the expected one, nil when it passes.
    static func mismatch(_ got: FilterResult, _ exp: [String: Any]) -> String? {
        if got.status.rawValue != exp["status"] as? String { return "status \(got.status) \(got.error?.rawValue ?? "")" }
        if got.status == .error { return got.error?.rawValue == exp["error"] as? String ? nil : "error \(got.error!)" }
        let legs = (exp["legs"] as! [Any]).map { $0 as! [String: Any] }
        if legs.count != got.legs.count { return "legs \(got.legs.map(describe)) expected \(legs)" }
        for (g, e) in zip(got.legs, legs) {
            if g.firstTick != e["first_tick"] as? Int || g.lastTick != e["last_tick"] as? Int
                || g.outcome.rawValue != e["outcome"] as? String
                || !same(g.f7End, e["f7_end"]) || !same(g.f7Start, e["f7_start"]) {
                return "leg \(describe(g)) expected \(e)"
            }
        }
        let rides = (exp["rides"] as! [Any]).map { $0 as! [String: Any] }
        if rides.count != got.rides.count { return "rides \(got.rides.count) expected \(rides.count)" }
        for (k, (g, e)) in zip(got.rides, rides).enumerated() {
            if g.fromStation != e["from_station"] as? String || g.toStation != e["to_station"] as? String
                || g.startedHour != e["started_hour"] as? String || g.durationS != e["duration_s"] as? Int
                || g.sampleCount != e["sample_count"] as? Int {
                return "ride \(k): \(g.fromStation)-\(g.toStation) \(g.startedHour) \(g.durationS) \(g.sampleCount) "
                    + "expected \(e.filter { $0.key != "samples" })"
            }
            if !close(g.lateralP50M, num(e["lateral_p50_m"]), 0.1) || !close(g.lateralP90M, num(e["lateral_p90_m"]), 0.1) {
                return "ride \(k): lateral \(String(describing: g.lateralP50M)) \(String(describing: g.lateralP90M))"
            }
            let samples = (e["samples"] as! [Any]).map { $0 as! [Any] }
            for (s, a) in zip(g.samples, samples) {
                let ok = s.tick == a[0] as? Int && s.tOffsetS == a[1] as? Int
                    && abs(s.lat - num(a[2])!) <= 0.0000100001 && abs(s.lon - num(a[3])!) <= 0.0000100001
                    && s.locSource.rawValue == a[4] as? String
                    && close(s.accuracyM, num(a[7]), 0) && close(s.speedMps, num(a[8]), 0)
                if !ok { return "ride \(k) sample \(s) expected \(a)" }
            }
        }
        return nil
    }

    static func describe(_ l: LegReport) -> String {
        "\(l.firstTick)-\(l.lastTick) \(l.outcome.rawValue) end \(l.f7End.map { "\($0.station) \($0.mode)" } ?? "-") "
            + "start \(l.f7Start.map { "\($0.station) \($0.mode)" } ?? "-")"
    }

    private static func same(_ g: ExtensionReport?, _ e: Any?) -> Bool {
        guard let e = e as? [String: Any] else { return g == nil }
        return g?.station == e["station"] as? String && g?.mode.rawValue == e["mode"] as? String
    }

    private static func close(_ a: Double?, _ b: Double?, _ tol: Double) -> Bool {
        switch (a, b) {
        case (nil, nil): return true
        case let (x?, y?): return abs(x - y) <= tol + 1e-9
        default: return false
        }
    }
}
