import Foundation
import Testing
@testable import ReceptionModel

/// The hand-written matchers against the schema's own regular expressions, and the
/// name cleaner against the schema rules.
@Suite struct TextRuleTests {
    static let devicePattern = "^[A-Za-z0-9][A-Za-z0-9 ._,()+/-]{0,63}$"
    static let operatorPattern = "^[A-Za-z0-9\\u05D0-\\u05EA\\u0621-\\u064A][A-Za-z0-9\\u05D0-\\u05EA\\u0621-\\u064A ._,()+/-]{0,63}$"
    static let phonePattern = "\\+[0-9]|(^|[^0-9])0[0-9]{1,3}[ -]?[0-9]{3}[ -]?[0-9]{3,4}($|[^0-9])"

    static func regexMatches(_ pattern: String, _ text: String) -> Bool {
        let regex = try! NSRegularExpression(pattern: pattern)
        let range = NSRange(text.startIndex..<text.endIndex, in: text)
        return regex.firstMatch(in: text, range: range) != nil
    }

    /// Random strings over an alphabet that hits every branch, compared with the regex
    /// (a simple model) on many cases.
    @Test func handMatchersEqualTheSchemaRegexes() {
        let alphabet: [Character] = Array("0123456789 -+.,_()/aZ@\u{05D0}\u{05EA}\u{0628}\u{200F}\u{202E}\u{0007}")
        var rng = SeededGenerator(seed: 2026)
        var phoneHits = 0
        for round in 0..<20_000 {
            let length = Int.random(in: 0...(round % 4 == 0 ? 70 : 16), using: &rng)
            let digitHeavy = round % 2 == 0
            let text = String((0..<length).map { _ in
                digitHeavy && Bool.random(using: &rng)
                    ? Character(String(Int.random(in: 0...9, using: &rng)))
                    : alphabet[Int.random(in: 0..<alphabet.count, using: &rng)]
            })
            let phone = Self.regexMatches(Self.phonePattern, text)
            if phone { phoneHits += 1 }
            #expect(TextPatterns.looksLikePhoneNumber(text) == phone, "phone: \(text.debugDescription)")
            #expect(TextPatterns.deviceTextShape(text) == Self.regexMatches(Self.devicePattern, text), "device: \(text.debugDescription)")
            #expect(TextPatterns.operatorTextShape(text) == Self.regexMatches(Self.operatorPattern, text), "operator: \(text.debugDescription)")
        }
        #expect(phoneHits > 500)
    }

    @Test(arguments: [
        ("iPhone16,1", "iPhone16,1"),
        ("SM-S921B", "SM-S921B"),
        ("Pixel 8 Pro", "Pixel 8 Pro"),
        ("  Galaxy\u{200B} S24\u{202E}", "Galaxy S24"),
        ("Model\u{0007}X", "ModelX"),
        ("Phone of Dana \u{2764}", "Phone of Dana"),
        ("-_Nokia", "Nokia"),
    ])
    func deviceNamesAreCleaned(raw: String, expected: String) {
        #expect(NameCleaner.deviceText(raw) == expected)
    }

    @Test(arguments: ["dana@example.com", "call 054-123-4567", "+972541234567", "\u{200F}\u{202E}", ""])
    func unsafeDeviceNamesAreDropped(raw: String) {
        #expect(NameCleaner.deviceText(raw) == nil)
    }

    @Test func operatorNamesKeepHebrewAndArabic() {
        #expect(NameCleaner.operatorText("\u{202B}סלקום\u{202C}") == "סלקום")
        #expect(NameCleaner.operatorText("جوال") == "جوال")
        #expect(NameCleaner.deviceText("סלקום") == nil)
        #expect(NameCleaner.operatorText("Cellcom IL") == "Cellcom IL")
    }

    @Test func longNamesAreCutToSixtyFour() throws {
        let cleaned = try #require(NameCleaner.deviceText(String(repeating: "ab ", count: 40)))
        #expect(cleaned.unicodeScalars.count <= 64 && TextPatterns.deviceText(cleaned))
    }

    @Test func cleanerOutputAlwaysPasses() {
        var rng = SeededGenerator(seed: 9)
        let alphabet: [Character] = Array("0123456789 -+.,_()/aZ@#\u{05D0}\u{0628}\u{200F}\u{202E}\u{00AD}\u{0085}é")
        for _ in 0..<5_000 {
            let text = String((0..<Int.random(in: 0...80, using: &rng)).map { _ in alphabet[Int.random(in: 0..<alphabet.count, using: &rng)] })
            if let d = NameCleaner.deviceText(text) { #expect(TextPatterns.deviceText(d), "\(d.debugDescription)") }
            if let o = NameCleaner.operatorText(text) { #expect(TextPatterns.operatorText(o), "\(o.debugDescription)") }
        }
    }

    @Test func networkGroupsEqualOperatorsJSON() throws {
        struct File: Decodable { let network_groups: [String: JSONValue] }
        let data = try Data(contentsOf: Fixtures.repoRoot.appendingPathComponent("schema/operators.json"))
        let groups = try JSONDecoder().decode(File.self, from: data).network_groups.keys
        #expect(Set(groups) == TextPatterns.networkGroups)
    }

    @Test func androidOnlyKeysEqualDisclosureJSON() throws {
        struct Field: Decodable { let field: String; let schemas: [String]; let platforms: [String] }
        struct File: Decodable { let fields: [Field] }
        let data = try Data(contentsOf: Fixtures.repoRoot.appendingPathComponent("schema/disclosure.json"))
        let fields = try JSONDecoder().decode(File.self, from: data).fields
        let androidOnly = fields.filter { $0.schemas.contains("sample") && $0.platforms == ["android"] }.map(\.field)
        #expect(Set(androidOnly) == Set(Sample.androidOnlyKeys))
        #expect(Set(Sample.androidOnlyKeys).isSubset(of: Set(Sample.CodingKeys.allCases.map(\.rawValue))))
    }
}
