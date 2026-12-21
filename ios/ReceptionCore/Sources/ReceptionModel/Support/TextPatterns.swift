// Hand-written matchers for the anchored patterns of the v1 schemas. Each function
// names the schema pattern it implements. Written by hand so that they are cheap,
// Sendable and identical on every platform.

enum TextPatterns {
    private static func isDigit(_ c: Character) -> Bool { c >= "0" && c <= "9" }
    private static func isLowerHex(_ c: Character) -> Bool { isDigit(c) || (c >= "a" && c <= "f") }
    private static func isUpper(_ c: Character) -> Bool { c >= "A" && c <= "Z" }
    private static func isLower(_ c: Character) -> Bool { c >= "a" && c <= "z" }

    private static func digits(_ s: Substring, _ range: ClosedRange<Int>) -> Bool {
        range.contains(s.count) && s.allSatisfy(isDigit)
    }

    /// `^[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}$`
    static func rideId(_ s: String) -> Bool {
        let chars = Array(s)
        guard chars.count == 36 else { return false }
        for (i, c) in chars.enumerated() {
            switch i {
            case 8, 13, 18, 23: if c != "-" { return false }
            case 14: if c != "4" { return false }
            case 19: if !"89ab".contains(c) { return false }
            default: if !isLowerHex(c) { return false }
            }
        }
        return true
    }

    /// `^[A-Za-z0-9_-]{42}[AEIMQUYcgkosw048]$`: 32 bytes in base64url without padding.
    static func rideSecret(_ s: String) -> Bool {
        let chars = Array(s)
        guard chars.count == 43, let last = chars.last else { return false }
        let body = chars.dropLast().allSatisfy { isUpper($0) || isLower($0) || isDigit($0) || $0 == "_" || $0 == "-" }
        return body && "AEIMQUYcgkosw048".contains(last)
    }

    /// `^[0-9]{5,6}$`
    static func mccmnc(_ s: String) -> Bool { digits(Substring(s), 5...6) }

    /// `^[0-9]{4}-[0-9]{2}-[0-9]{2}\.[0-9]{1,3}$`
    static func geomVersion(_ s: String) -> Bool {
        let parts = s.split(separator: ".", omittingEmptySubsequences: false)
        guard parts.count == 2, digits(parts[1], 1...3) else { return false }
        let date = parts[0].split(separator: "-", omittingEmptySubsequences: false)
        return date.count == 3 && digits(date[0], 4...4) && digits(date[1], 2...2) && digits(date[2], 2...2)
    }

    /// `^[0-9]{1,3}\.[0-9]{1,3}\.[0-9]{1,4}$`
    static func appVersion(_ s: String) -> Bool {
        let parts = s.split(separator: ".", omittingEmptySubsequences: false)
        return parts.count == 3 && digits(parts[0], 1...3) && digits(parts[1], 1...3) && digits(parts[2], 1...4)
    }

    /// `^[0-9]{1,3}$`
    static func osVersion(_ s: String) -> Bool { digits(Substring(s), 1...3) }

    /// `^20[2-9][0-9]-(0[1-9]|1[0-2])-(0[1-9]|[12][0-9]|3[01])T([01][0-9]|2[0-3]):00:00\+0[23]:00$`
    static func startedHour(_ s: String) -> Bool {
        let c = Array(s)
        guard c.count == 25 else { return false }
        func num(_ from: Int, _ len: Int) -> Int? {
            let slice = c[from..<(from + len)]
            guard slice.allSatisfy(isDigit) else { return nil }
            return Int(String(slice))
        }
        guard let year = num(0, 4), (2020...2099).contains(year),
              c[4] == "-", let month = num(5, 2), (1...12).contains(month),
              c[7] == "-", let day = num(8, 2), (1...31).contains(day),
              c[10] == "T", let hour = num(11, 2), (0...23).contains(hour)
        else { return false }
        let rest = String(c[13...])
        return rest == ":00:00+02:00" || rest == ":00:00+03:00"
    }

    /// `^[A-Z]{3}$`
    static func colo(_ s: String) -> Bool { s.count == 3 && s.allSatisfy(isUpper) }

    /// network_group enum of common.schema.json; equals the network_groups keys of
    /// operators.json (a test checks it).
    static let networkGroups: Set<String> = ["partner_hot", "cellcom", "pelephone", "jawwal", "ooredoo_ps", "other"]

    static func networkGroup(_ s: String) -> Bool { networkGroups.contains(s) }

    private static func isAsciiAlnum(_ u: Unicode.Scalar) -> Bool {
        (u >= "A" && u <= "Z") || (u >= "a" && u <= "z") || (u >= "0" && u <= "9")
    }

    private static func isHebrewOrArabicLetter(_ u: Unicode.Scalar) -> Bool {
        (0x05D0...0x05EA).contains(u.value) || (0x0621...0x064A).contains(u.value)
    }

    private static let textPunctuation: Set<Unicode.Scalar> = [" ", ".", "_", ",", "(", ")", "+", "/", "-"]

    /// A scalar allowed after the first one in device_text (or operator_text).
    static func isNameScalar(_ u: Unicode.Scalar, allowHebrewArabic: Bool) -> Bool {
        isAsciiAlnum(u) || textPunctuation.contains(u) || (allowHebrewArabic && isHebrewOrArabicLetter(u))
    }

    /// A scalar allowed as the first one.
    static func isNameStart(_ u: Unicode.Scalar, allowHebrewArabic: Bool) -> Bool {
        isAsciiAlnum(u) || (allowHebrewArabic && isHebrewOrArabicLetter(u))
    }

    /// device_text: `^[A-Za-z0-9][A-Za-z0-9 ._,()+/-]{0,63}$` (the `pattern` part).
    static func deviceTextShape(_ s: String) -> Bool { nameShape(s, allowHebrewArabic: false) }

    /// operator_text: the same with Hebrew (U+05D0 to U+05EA) and Arabic (U+0621 to U+064A) letters.
    static func operatorTextShape(_ s: String) -> Bool { nameShape(s, allowHebrewArabic: true) }

    private static func nameShape(_ s: String, allowHebrewArabic: Bool) -> Bool {
        let scalars = Array(s.unicodeScalars)
        guard let first = scalars.first, (1...64).contains(scalars.count),
              isNameStart(first, allowHebrewArabic: allowHebrewArabic) else { return false }
        return scalars.dropFirst().allSatisfy { isNameScalar($0, allowHebrewArabic: allowHebrewArabic) }
    }

    /// The `not` part of device_text and operator_text: true when the text holds
    /// `\+[0-9]` or `(^|[^0-9])0[0-9]{1,3}[ -]?[0-9]{3}[ -]?[0-9]{3,4}($|[^0-9])`.
    static func looksLikePhoneNumber(_ s: String) -> Bool {
        let c = Array(s.unicodeScalars)
        func digit(_ i: Int) -> Bool { i >= 0 && i < c.count && c[i] >= "0" && c[i] <= "9" }
        func sep(_ i: Int) -> Bool { i < c.count && (c[i] == " " || c[i] == "-") }
        for i in c.indices where c[i] == "+" && digit(i + 1) { return true }
        // Every way to match `[ -]?[0-9]{n}` at i with n in counts, as end positions.
        func ends(from i: Int, digits counts: ClosedRange<Int>) -> [Int] {
            var out: [Int] = []
            for start in sep(i) ? [i, i + 1] : [i] {
                for n in counts where (start..<(start + n)).allSatisfy(digit) { out.append(start + n) }
            }
            return out
        }
        for i in c.indices where c[i] == "0" && !digit(i - 1) {
            for a in 1...3 where (i + 1...i + a).allSatisfy(digit) {
                for b in ends(from: i + 1 + a, digits: 3...3) {
                    for e in ends(from: b, digits: 3...4) where !digit(e) { return true }
                }
            }
        }
        return false
    }

    static func deviceText(_ s: String) -> Bool { deviceTextShape(s) && !looksLikePhoneNumber(s) }
    static func operatorText(_ s: String) -> Bool { operatorTextShape(s) && !looksLikePhoneNumber(s) }

    /// Attestation token: 16 to 8192 characters of `^[A-Za-z0-9_\-+/=.]+$`.
    static func attestationToken(_ s: String) -> Bool {
        (16...8192).contains(s.unicodeScalars.count) && s.allSatisfy {
            isUpper($0) || isLower($0) || isDigit($0) || "_-+/=.".contains($0)
        }
    }
}
