// Random per-ride identity (plan section 2 and F9): a lowercase UUID v4 and a 32 byte
// secret in base64url without padding. Made on the phone, tied to nothing else.

public struct RideIdentity: Sendable, Equatable {
    public let rideId: String
    public let rideSecret: String

    /// Uses the system's secure random source.
    public static func make() -> RideIdentity {
        var rng = SystemRandomNumberGenerator()
        return make(using: &rng)
    }

    /// Tests pass a seeded generator; the app uses `make()`.
    public static func make<R: RandomNumberGenerator>(using rng: inout R) -> RideIdentity {
        var idBytes = (0..<16).map { _ in UInt8.random(in: 0...255, using: &rng) }
        idBytes[6] = (idBytes[6] & 0x0F) | 0x40  // version 4
        idBytes[8] = (idBytes[8] & 0x3F) | 0x80  // RFC 4122 variant
        let secretBytes = (0..<32).map { _ in UInt8.random(in: 0...255, using: &rng) }
        return RideIdentity(rideId: uuidString(idBytes), rideSecret: base64URL(secretBytes))
    }

    static func uuidString(_ bytes: [UInt8]) -> String {
        let hex = bytes.map { byte -> String in
            let s = String(byte, radix: 16)
            return s.count == 1 ? "0" + s : s
        }
        let groups = [hex[0..<4], hex[4..<6], hex[6..<8], hex[8..<10], hex[10..<16]]
        return groups.map { $0.joined() }.joined(separator: "-")
    }

    static func base64URL(_ bytes: [UInt8]) -> String {
        let alphabet = Array("ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_")
        var out = ""
        var index = 0
        while index < bytes.count {
            let b0 = UInt32(bytes[index])
            let b1 = index + 1 < bytes.count ? UInt32(bytes[index + 1]) : 0
            let b2 = index + 2 < bytes.count ? UInt32(bytes[index + 2]) : 0
            let triple = (b0 << 16) | (b1 << 8) | b2
            let available = min(3, bytes.count - index)
            for k in 0...available {
                out.append(alphabet[Int((triple >> UInt32(18 - 6 * k)) & 0x3F)])
            }
            index += 3
        }
        return out
    }
}
