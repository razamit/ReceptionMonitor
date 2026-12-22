import Foundation
import ReceptionModel
import Testing
@testable import ReceptionPrivacy

/// S2: invariants, determinism and non-interference (SPEC.md section 5) on the shared
/// fixtures, and on the cases `tools/privacy_ref/gen/platform_cases.py` writes when
/// `PRIVACY_PROPERTY_DIR` names its output (CI: 500 per run, 10,000 nightly).
@Suite struct PropertyTests {
    struct Loaded: @unchecked Sendable {
        let cases: [PrivacyCases.Case]
        let filters: [String: PrivacyFilter]
    }

    /// The shared fixtures, read once per test process.
    static let shared: Loaded = {
        let dir = PrivacyCases.fixtureDir
        let params = try! PrivacyCases.params()
        let cache = PrivacyCases.GeometryCache(dir: dir)
        let cases = try! PrivacyCases.caseIDs(in: dir).map { try PrivacyCases.load($0, in: dir) }
        var filters: [String: PrivacyFilter] = [:]
        for c in cases where filters[c.geometry] == nil {
            filters[c.geometry] = PrivacyFilter(geometry: try! cache.geometry(c.geometry), params: params)
        }
        return Loaded(cases: cases, filters: filters)
    }()

    @Test func invariantsAndDeterminismOnSharedFixtures() throws {
        let s = Self.shared
        var failures: [String] = []
        for c in s.cases {
            let filter = s.filters[c.geometry]!
            let first = filter.run(c.recording)
            let bad = Properties.invariants(c.recording, first, filter: filter)
            if !bad.isEmpty { failures.append("\(c.id): \(bad.prefix(3))") }
            // 6: same input, same bytes, also from a filter built anew.
            let again = PrivacyFilter(geometry: filter.geometry, params: filter.params).run(c.recording)
            if try first.canonicalJSON() != again.canonicalJSON() { failures.append("\(c.id): not deterministic") }
        }
        #expect(failures.isEmpty, "\(failures.prefix(20))")
    }

    @Test func nonInterferenceOnSharedFixtures() throws {
        let s = Self.shared
        var failures: [String] = []
        var checked = 0
        for c in s.cases where c.id.hasPrefix("g") {
            let filter = s.filters[c.geometry]!
            let base = filter.run(c.recording)
            guard !base.rides.isEmpty else { continue }
            checked += 1
            var rng = SeededGenerator(state: c.id.utf8.reduce(UInt64(17)) { $0 &* 31 &+ UInt64($1) })
            let baseRides = try encode(base.rides)
            let baseAll = try base.canonicalJSON()
            if let v = Properties.ni1(c.recording, base, filter, rng: &rng) {
                if try encode(filter.run(v).rides) != baseRides { failures.append("\(c.id): NI-1 changed the rides") }
            } else { failures.append("\(c.id): NI-1 no replacement") }
            if let v = Properties.ni2(c.recording, filter, rng: &rng) {
                if try filter.run(v).canonicalJSON() != baseAll { failures.append("\(c.id): NI-2 changed the result") }
            } else { failures.append("\(c.id): NI-2 no replacement") }
            if let v = Properties.ni3(c.recording, filter, rng: &rng) {
                if try filter.run(v).canonicalJSON() != baseAll { failures.append("\(c.id): NI-3 changed the result") }
            } else { failures.append("\(c.id): NI-3 no replacement") }
        }
        #expect(checked >= 100)
        #expect(failures.isEmpty, "\(failures.prefix(20))")
    }

    /// NI-4 on every shared case with a ride (generated and edge, real geometry included).
    @Test func stationVisitsAreEnoughOnSharedFixtures() throws {
        let s = Self.shared
        var failures: [String] = []
        var rides = 0
        for c in s.cases {
            let r = Properties.ni4(c.recording, s.filters[c.geometry]!)
            rides += r.rides
            failures += r.failures.map { "\(c.id): \($0)" }
        }
        print("NI-4 on shared fixtures: \(rides) rides, failures \(failures.count)")
        #expect(rides >= 150)
        #expect(failures.isEmpty, "\(failures.prefix(20))")
    }

    /// The plan's version, on the upload itself: with ride ID and secret fixed, NI-1
    /// leaves every chunk byte-identical, header included.
    @Test func uploadIsByteIdenticalUnderNI1() throws {
        let s = Self.shared
        var failures: [String] = []
        var checked = 0
        for c in s.cases where c.id.hasPrefix("g") {
            let filter = s.filters[c.geometry]!
            let base = filter.run(c.recording)
            guard !base.rides.isEmpty, checked < 60 else { continue }
            checked += 1
            var rng = SeededGenerator(state: UInt64(checked) * 7919)
            guard let v = Properties.ni1(c.recording, base, filter, rng: &rng) else {
                failures.append("\(c.id): no replacement")
                continue
            }
            let a = try UploadHarness.uploadBytes(UploadHarness.rawTicks(c.recording), filter: filter)
            let b = try UploadHarness.uploadBytes(UploadHarness.rawTicks(v), filter: filter)
            if a.isEmpty || a != b { failures.append("\(c.id): upload bytes differ (\(a.count) vs \(b.count))") }
        }
        #expect(checked == 60)
        #expect(failures.isEmpty, "\(failures.prefix(20))")
    }

    /// The app path (stored ticks, adapter, filter, packager) gives the fixture's rides.
    @Test func storedTickPathMatchesTheFixtures() throws {
        let s = Self.shared
        var failures: [String] = []
        for c in s.cases where (c.expected["status"] as? String) == "ok" {
            let filter = s.filters[c.geometry]!
            let ticks = UploadHarness.rawTicks(c.recording)
            let (result, rides) = RidePackager.filterAndPackage(ticks, filter: filter)
            if let why = PrivacyCases.mismatch(result, c.expected) { failures.append("\(c.id): \(why.prefix(300))") }
            for (ride, packaged) in zip(result.rides, rides) {
                let contract = packaged.samples
                guard contract.count == ride.samples.count else { failures.append("\(c.id): sample count"); continue }
                for (a, b) in zip(ride.samples, contract)
                where a.lat != b.lat || a.lon != b.lon || a.tOffsetS != b.tOffsetS || a.locSource != b.locSource
                    || a.accuracyM != b.accuracyM || a.speedMps != b.speedMps {
                    failures.append("\(c.id): sample \(a.tick) differs")
                    break
                }
                // The equator bundles of the exact cases lie outside the contract's Israel
                // bounds on purpose (SPEC.md section 5); only their rides are compared.
                guard !c.geometry.hasPrefix("synthetic.eq") else { continue }
                let violations = ContractValidator.validate(ChunkRequest(
                    rideId: "6f1c0c1e-8f0a-4b7e-9d53-2a4c1e7b9f10", rideSecret: String(repeating: "A", count: 43), seq: 0,
                    ride: { var h = packaged.header(from: UploadHarness.template); h.geomVersion = "2026-12-20.2"; return h }(),
                    samples: Array(contract.prefix(500))))
                if !violations.isEmpty { failures.append("\(c.id): contract \(violations.prefix(2))") }
            }
        }
        #expect(failures.isEmpty, "\(failures.prefix(20))")
    }

    @Test func generatedPropertyCases() throws {
        guard let path = ProcessInfo.processInfo.environment["PRIVACY_PROPERTY_DIR"] else { return }
        let dir = URL(fileURLWithPath: path)
        let ids = try PrivacyCases.caseIDs(in: dir)
        #expect(!ids.isEmpty)
        let params = try PrivacyCases.params()
        let cache = PrivacyCases.GeometryCache(dir: dir)
        var own: [String: FilterResult] = [:]
        var failures: [String] = []
        var counts = ["cases": 0, "ni": 0, "rides": 0, "ni4_rides": 0]
        for id in ids {
            let c = try PrivacyCases.load(id, in: dir)
            let filter = PrivacyFilter(geometry: try cache.geometry(c.geometry), params: params)
            let result = filter.run(c.recording)
            let head = c.raw["case"] as! [String: Any]
            if let rule = head["ni"] as? String, let of = head["of"] as? String {
                counts["ni", default: 0] += 1
                guard let base = own[of] else { failures.append("\(id): original \(of) missing"); continue }
                let same = rule == "NI-1"
                    ? try encode(result.rides) == encode(base.rides)
                    : try result.canonicalJSON() == base.canonicalJSON()
                if !same { failures.append("\(id): \(rule) changed this filter's output") }
                continue
            }
            counts["cases", default: 0] += 1
            counts["rides", default: 0] += result.rides.count
            own[id] = result
            if let why = PrivacyCases.mismatch(result, c.expected) { failures.append("\(id): \(why.prefix(300))") }
            let bad = Properties.invariants(c.recording, result, filter: filter)
            if !bad.isEmpty { failures.append("\(id): invariants \(bad.prefix(3))") }
            let ni4 = Properties.ni4(c.recording, filter)
            counts["ni4_rides", default: 0] += ni4.rides
            failures += ni4.failures.map { "\(id): \($0)" }
            if try filter.run(c.recording).canonicalJSON() != result.canonicalJSON() { failures.append("\(id): not deterministic") }
        }
        print("generated property cases: \(counts), failures \(failures.count)")
        #expect(failures.isEmpty, "\(failures.count) failures: \(failures.prefix(20))")
    }

    private func encode(_ rides: [FilteredRide]) throws -> Data {
        let e = JSONEncoder()
        e.outputFormatting = [.sortedKeys]
        return try e.encode(rides)
    }
}
