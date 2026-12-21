import Foundation
import ReceptionModel

/// A finished latency probe and the bytes it moved (for the Budget Manager).
public struct ProbeResult: Sendable, Equatable {
    public var record: ProbeRecord
    /// Request and response bytes on the wire, headers included, TLS overhead not.
    public var wireBytes: Int

    public init(record: ProbeRecord, wireBytes: Int) {
        self.record = record
        self.wireBytes = wireBytes
    }
}

/// One direction of a throughput test. A failed or cut test is still a result (plan
/// section 3): the bytes moved so far and the time spent.
public struct TransferResult: Sendable, Equatable {
    /// Body bytes received (download) or confirmed sent (upload). An upload counts only
    /// what the Worker confirmed in its answer: bytes handed to the socket may still sit
    /// in the phone's send buffer, so a cut or failed upload has 0 here and no kbps.
    public var bytes: Int
    /// Milliseconds from sending the request to the last body byte (download) or to the
    /// response (upload), or to the cut.
    public var ms: Int
    public var error: TestError?
    /// Bytes handed to the connection and received, heads included, for the Budget
    /// Manager. Unlike `bytes` this counts unconfirmed upload bytes too.
    public var wireBytes: Int
    /// False for an upload the Worker never answered: `bytes` is 0 and `kbps` nil, since
    /// how much left the phone is unknown.
    public var bytesConfirmed: Bool

    public init(bytes: Int, ms: Int, error: TestError?, wireBytes: Int, bytesConfirmed: Bool = true) {
        self.bytes = bytes
        self.ms = ms
        self.error = error
        self.wireBytes = wireBytes
        self.bytesConfirmed = bytesConfirmed
    }

    /// kbit/s (1,000 bits per second), one decimal. Nil when no time passed or the bytes
    /// are not confirmed.
    public var kbps: Double? {
        guard ms > 0, bytesConfirmed else { return nil }
        return (Double(bytes) * 8 / Double(ms) * 10).rounded() / 10
    }

    public var direction: ThroughputRecord.Direction {
        ThroughputRecord.Direction(bytes: bytes, ms: ms, kbps: kbps)
    }
}

/// The network side of the active tests. `HTTP1NetTestClient` is the one the app uses
/// (over a cellular-only `NWConnection` on iOS); `URLSessionNetTestClient` is the portable
/// one. Calls never throw: every failure is a result.
public protocol NetTestClient: Sendable {
    /// HTTPS GET /ping on the kept-alive connection; reconnects when there is none.
    func probe(timeoutS: Double) async -> ProbeResult
    /// GET of the download object of `bytes` size on its own connection, cut at `cutS`.
    func download(bytes: Int, cutS: Double) async -> TransferResult
    /// POST of `bytes` random bytes to /up on its own connection, cut at `cutS`.
    func upload(bytes: Int, cutS: Double) async -> TransferResult
    /// Closes the kept-alive connection.
    func close() async
}

/// Rounds milliseconds to one decimal.
func roundedMs(_ seconds: Double) -> Double {
    (seconds * 10_000).rounded() / 10
}

/// Whole milliseconds, never negative.
func wholeMs(_ seconds: Double) -> Int {
    max(0, Int((seconds * 1000).rounded()))
}

/// Random bytes for an upload body, so no proxy can compress it.
func randomBody<G: RandomNumberGenerator>(_ size: Int, using generator: inout G) -> Data {
    var body = Data(count: size)
    body.withUnsafeMutableBytes { raw in
        var i = 0
        while i < raw.count {
            var word = generator.next()
            for _ in 0..<min(8, raw.count - i) {
                raw[i] = UInt8(truncatingIfNeeded: word)
                word >>= 8
                i += 1
            }
        }
    }
    return body
}
