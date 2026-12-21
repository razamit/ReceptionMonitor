// Cleans device and operator names before they go into a ride header. The schema
// (device_text, operator_text) refuses the whole ride for one bad character, so the
// phone sends only text that passes, or nothing.

public enum NameCleaner {
    /// A device maker or model as `device_text`, or nil when nothing safe is left.
    public static func deviceText(_ raw: String) -> String? {
        clean(raw, hebrewArabic: false)
    }

    /// An operator display name as `operator_text`, or nil when nothing safe is left.
    public static func operatorText(_ raw: String) -> String? {
        clean(raw, hebrewArabic: true)
    }

    /// Rules, in order:
    /// 1. Text with an `@` is dropped whole: it may be an email address.
    /// 2. Format and control characters (bidi marks, zero-width characters, C0 and C1
    ///    controls) are removed without a trace.
    /// 3. Any other character outside the allowed set becomes a space.
    /// 4. Text that looks like a phone number is dropped whole (checked before step 5,
    ///    so a leading "+" cannot be stripped away to hide one).
    /// 5. Spaces are collapsed, leading characters that cannot start a name are removed,
    ///    and the text is cut to 64 characters.
    /// 6. The result is checked once more against the schema rules.
    static func clean(_ raw: String, hebrewArabic: Bool) -> String? {
        if raw.unicodeScalars.contains("@") || raw.unicodeScalars.contains("\u{FF20}") { return nil }
        var scalars: [Unicode.Scalar] = []
        for u in raw.unicodeScalars {
            if isInvisible(u) { continue }
            let mapped: Unicode.Scalar = TextPatterns.isNameScalar(u, allowHebrewArabic: hebrewArabic) ? u : " "
            if mapped == " ", scalars.last == " " { continue }
            scalars.append(mapped)
        }
        var mapped = ""
        mapped.unicodeScalars.append(contentsOf: scalars)
        if TextPatterns.looksLikePhoneNumber(mapped) { return nil }
        while let first = scalars.first, !TextPatterns.isNameStart(first, allowHebrewArabic: hebrewArabic) {
            scalars.removeFirst()
        }
        if scalars.count > 64 { scalars = Array(scalars.prefix(64)) }
        while scalars.last == " " { scalars.removeLast() }
        var text = ""
        text.unicodeScalars.append(contentsOf: scalars)
        let valid = hebrewArabic ? TextPatterns.operatorText(text) : TextPatterns.deviceText(text)
        return valid ? text : nil
    }

    private static func isInvisible(_ u: Unicode.Scalar) -> Bool {
        switch u.properties.generalCategory {
        case .control, .format: return true
        default: return false
        }
    }
}
