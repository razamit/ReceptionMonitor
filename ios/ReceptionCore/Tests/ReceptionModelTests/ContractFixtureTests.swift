import Foundation
import Testing
@testable import ReceptionModel

/// S1: the Swift model matches the shared fixtures of `schema/fixtures/v1`.
@Suite struct ContractFixtureTests {
    static let validCases: [(String, String)] = ContractCheck.schemas.flatMap { schema in
        Fixtures.files(schema, "valid").map { (schema, $0) }
    }

    static let invalidCases: [(String, String)] = ContractCheck.schemas.flatMap { schema in
        Fixtures.files(schema, "invalid").map { (schema, $0) }
    }

    @Test func fixturesArePresent() {
        #expect(Self.validCases.count >= 20)
        #expect(Self.invalidCases.count >= 40)
    }

    /// Every valid fixture decodes, passes the validator, and encodes back to the same
    /// JSON: no field is lost, renamed or added.
    @Test(arguments: validCases)
    func validFixtureRoundTrips(schema: String, name: String) throws {
        let data = try Fixtures.data(schema, "valid", name)
        let result = ContractCheck.check(schema, data)
        #expect(result.violations.isEmpty, "\(schema)/\(name): \(result.violations)")
        let encoded = try #require(result.encoded)
        #expect(try Fixtures.tree(encoded) == Fixtures.tree(data), "\(schema)/\(name) changed on round trip")
    }

    /// Every invalid fixture is rejected at the JSON Pointer Ajv reports. Rule-based
    /// rejections also name the same schema keyword.
    @Test(arguments: invalidCases)
    func invalidFixtureIsRejected(schema: String, name: String) throws {
        let expected = try #require(try Fixtures.expectations(schema)[name], "no _expect entry for \(name)")
        let result = ContractCheck.check(schema, try Fixtures.data(schema, "invalid", name))
        #expect(!result.violations.isEmpty, "\(schema)/\(name) was accepted")
        let atPath = result.violations.filter { $0.instancePath == expected.instancePath }
        #expect(!atPath.isEmpty, "\(schema)/\(name): expected \(expected.instancePath), got \(result.violations)")
        let ruleHits = atPath.filter { $0.origin == .rule }
        if !ruleHits.isEmpty {
            #expect(ruleHits.contains { $0.keyword == expected.keyword },
                    "\(schema)/\(name): expected \(expected.keyword), got \(ruleHits)")
        }
    }

    @Test func nullIsRejectedNotTreatedAsAbsent() throws {
        let json = #"{"t_offset_s":0,"lat":32,"lon":35,"loc_source":"interpolated","rat":"LTE","in_service":true,"data_state":"connected","transport":"cellular","rsrp":null}"#
        let result = ContractCheck.check("sample", Data(json.utf8))
        #expect(result.violations.map(\.instancePath) == ["/rsrp"])
    }

    /// Every radio detail field needs the group, checked against the schema's own list.
    @Test func everyDetailFieldNeedsTheRadioGroup() throws {
        for key in Sample.androidOnlyKeys {
            let value = key == "display_override" ? #""NONE""# : ["rsrp", "rssi", "nr_ss_rsrp"].contains(key) ? "-100" : "1"
            func json(_ group: String) -> Data {
                Data(#"{"t_offset_s":0,"lat":32,"lon":35,"loc_source":"interpolated",\#(group)"\#(key)":\#(value)}"#.utf8)
            }
            let without = ContractCheck.check("sample", json(""))
            #expect(without.violations.map(\.keyword) == ["dependentRequired"], "\(key)")
            let group = #""rat":"LTE","in_service":true,"data_state":"connected","transport":"cellular","#
            #expect(ContractCheck.check("sample", json(group)).violations.isEmpty, "\(key)")
        }
    }

    @Test func aSampleWithoutARadioReadingHasNoneOfTheKeys() throws {
        let sample = Sample(tOffsetS: 0, lat: 32.1, lon: 34.8, locSource: .interpolated, radio: nil)
        #expect(ContractValidator.validate(sample).isEmpty)
        let text = String(decoding: try ContractCoding.encode(sample), as: UTF8.self)
        #expect(text == #"{"lat":32.1,"loc_source":"interpolated","lon":34.8,"t_offset_s":0}"#)
    }

    @Test func absentOptionalsAreOmittedFromOutput() throws {
        let sample = Sample(tOffsetS: 0, lat: 32.1, lon: 34.8, locSource: .interpolated,
                            radio: RadioReading(rat: .lte, dataState: .connected, transport: .cellular))
        let text = String(decoding: try ContractCoding.encode(sample), as: UTF8.self)
        #expect(!text.contains("null"))
        #expect(text == #"{"data_state":"connected","in_service":true,"lat":32.1,"loc_source":"interpolated","lon":34.8,"rat":"LTE","t_offset_s":0,"transport":"cellular"}"#)
    }
}
