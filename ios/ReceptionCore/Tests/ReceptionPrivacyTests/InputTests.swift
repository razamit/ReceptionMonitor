import Foundation
import Testing
@testable import ReceptionPrivacy

/// The parameters and the geometry the app ships with.
@Suite struct InputTests {
    @Test func defaultParamsEqualTheFile() throws {
        #expect(try PrivacyCases.params() == FilterParams())
    }

    @Test func missingParamKeyFails() throws {
        let data = try Data(contentsOf: PrivacyCases.repoRoot.appendingPathComponent("schema/params.json"))
        let text = String(decoding: data, as: UTF8.self).replacingOccurrences(of: "\"f2_corridor_m\"", with: "\"f2_corridor\"")
        #expect(throws: (any Error).self) { try FilterParams(paramsJSON: Data(text.utf8)) }
    }

    /// The package resource is the phone bundle of `schema/geometry/LATEST`, byte for byte,
    /// so a new geometry version cannot ship without updating the app copy.
    @Test func bundledGeometryIsTheLatest() throws {
        let latest = try PrivacyCases.latestGeomVersion()
        let file = try Data(contentsOf: PrivacyCases.repoRoot.appendingPathComponent("schema/geometry/\(latest)/phone_bundle.json"))
        let shipped = try Data(contentsOf: try #require(PhoneBundle.bundledURL))
        #expect(shipped == file)
        let bundle = try PhoneBundle.bundled()
        #expect(bundle.geom_version == latest)
        _ = try TrackGeometry(bundle: bundle)
    }
}
