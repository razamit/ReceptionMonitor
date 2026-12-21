import Foundation

/// A small JSON reader for the fixture files: objects become `[String: Any]`, arrays
/// `[Any]`, whole numbers `Int`, other numbers `Double` (parsed by `Double(String)`, which
/// is correctly rounded), `null` `NSNull`. Linux `JSONSerialization` is not correctly
/// rounded (it read 32.792808127333224 as 32.79280812733324), and `JSONDecoder` into an
/// enum is slow on 12 MB of fixtures.
struct PlainJSON {
    enum Failure: Error { case bad(Int) }

    private let b: [UInt8]
    private var i = 0

    static func parse(_ data: Data) throws -> Any {
        var p = PlainJSON(b: [UInt8](data))
        let v = try p.value()
        p.skip()
        guard p.i == p.b.count else { throw Failure.bad(p.i) }
        return v
    }

    private init(b: [UInt8]) { self.b = b }

    private mutating func skip() {
        while i < b.count, b[i] == 0x20 || b[i] == 0x0A || b[i] == 0x0D || b[i] == 0x09 { i += 1 }
    }

    private mutating func value() throws -> Any {
        skip()
        guard i < b.count else { throw Failure.bad(i) }
        switch b[i] {
        case UInt8(ascii: "{"):
            i += 1
            var o: [String: Any] = [:]
            skip()
            if b[i] == UInt8(ascii: "}") { i += 1; return o }
            while true {
                skip()
                let k = try string()
                skip()
                guard b[i] == UInt8(ascii: ":") else { throw Failure.bad(i) }
                i += 1
                o[k] = try value()
                skip()
                if b[i] == UInt8(ascii: ",") { i += 1; continue }
                guard b[i] == UInt8(ascii: "}") else { throw Failure.bad(i) }
                i += 1
                return o
            }
        case UInt8(ascii: "["):
            i += 1
            var a: [Any] = []
            skip()
            if b[i] == UInt8(ascii: "]") { i += 1; return a }
            while true {
                a.append(try value())
                skip()
                if b[i] == UInt8(ascii: ",") { i += 1; continue }
                guard b[i] == UInt8(ascii: "]") else { throw Failure.bad(i) }
                i += 1
                return a
            }
        case UInt8(ascii: "\""):
            return try string()
        case UInt8(ascii: "t"):
            i += 4
            return true
        case UInt8(ascii: "f"):
            i += 5
            return false
        case UInt8(ascii: "n"):
            i += 4
            return NSNull()
        default:
            return try number()
        }
    }

    private mutating func string() throws -> String {
        guard b[i] == UInt8(ascii: "\"") else { throw Failure.bad(i) }
        i += 1
        var out: [UInt8] = []
        while b[i] != UInt8(ascii: "\"") {
            if b[i] == UInt8(ascii: "\\") {
                // Escapes: decode the whole string with JSONDecoder (rare in fixtures).
                var j = i
                while !(b[j] == UInt8(ascii: "\"") && b[j - 1] != UInt8(ascii: "\\")) { j += 1 }
                let start = b[..<i].lastIndex(of: UInt8(ascii: "\""))!
                let s = try JSONDecoder().decode(String.self, from: Data(b[start...j]))
                i = j + 1
                return s
            }
            out.append(b[i])
            i += 1
        }
        i += 1
        return String(decoding: out, as: UTF8.self)
    }

    private mutating func number() throws -> Any {
        let start = i
        var whole = true
        while i < b.count {
            let c = b[i]
            if (c >= 0x30 && c <= 0x39) || c == UInt8(ascii: "-") || c == UInt8(ascii: "+") {
                i += 1
            } else if c == UInt8(ascii: ".") || c == UInt8(ascii: "e") || c == UInt8(ascii: "E") {
                whole = false
                i += 1
            } else {
                break
            }
        }
        let text = String(decoding: b[start..<i], as: UTF8.self)
        if whole, let n = Int(text) { return n }
        guard let x = Double(text) else { throw Failure.bad(start) }
        return x
    }
}
