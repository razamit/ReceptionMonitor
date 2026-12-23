import Foundation
import Testing
@testable import ReceptionPrivacy

/// S1: every case of the shared fixture set gives the expected result (SPEC.md section 5).
@Suite struct FixtureTests {
    @Test func everySharedFixtureMatches() throws {
        let dir = PrivacyCases.fixtureDir
        let ids = try PrivacyCases.caseIDs(in: dir)
        #expect(ids.count == 826)
        let params = try PrivacyCases.params()
        let geometries = PrivacyCases.GeometryCache(dir: dir)
        var failures: [String] = []
        for id in ids {
            let c = try PrivacyCases.load(id, in: dir)
            let filter = PrivacyFilter(geometry: try geometries.geometry(c.geometry), params: params)
            if let why = PrivacyCases.mismatch(filter.run(c.recording), c.expected) {
                failures.append("\(id): \(why)")
            }
        }
        if !failures.isEmpty {
            let report = failures.map { String($0.prefix(600)) }.joined(separator: "\n")
            Issue.record("\(failures.count) of \(ids.count) cases differ:\n\(report)")
        }
    }

    @Test func manifestNamesTheLatestGeometry() throws {
        let manifest = try PrivacyCases.parse(
            Data(contentsOf: PrivacyCases.fixtureDir.appendingPathComponent("manifest.json"))) as! [String: Any]
        #expect(manifest["geom_version"] as? String == (try PrivacyCases.latestGeomVersion()))
        #expect(manifest["filter_version"] as? Int == PrivacyFilter.builtFilterVersion)
    }
}
