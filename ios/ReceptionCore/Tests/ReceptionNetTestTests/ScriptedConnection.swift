import Foundation
import ReceptionRecorder
@testable import ReceptionNetTest

/// A fake `ByteConnection` that answers each request with a scripted reply. Replies are
/// delivered in random-sized pieces (seeded) so the parser sees every kind of split.
final class ScriptedConnection: ByteConnection, @unchecked Sendable {
    enum Reply: Sendable {
        /// These bytes, then the connection stays open.
        case bytes(Data)
        /// These bytes, then nothing until cancelled.
        case bytesThenHang(Data)
        /// These bytes, then the peer closes (EOF).
        case bytesThenClose(Data)
        /// The peer closes (EOF) without answering.
        case close
    }

    private let lock = NSLock()
    private var openFailure: ConnectionFailure?
    private var replies: [Reply]
    private var inbound = Data()
    private var hangs = false
    private var eof = false
    private var cancelled = false
    private var waiters: [CheckedContinuation<Void, Never>] = []
    private var generator: SeededGenerator
    private let sendDelayNs: UInt64
    private(set) var sent = Data()
    private(set) var opened = false

    init(replies: [Reply], openFailure: ConnectionFailure? = nil, seed: UInt64 = 1, sendDelayNs: UInt64 = 0) {
        self.replies = replies
        self.openFailure = openFailure
        generator = SeededGenerator(seed: seed)
        self.sendDelayNs = sendDelayNs
    }

    var wasCancelled: Bool { locked { cancelled } }
    var sentText: String { locked { String(decoding: sent, as: UTF8.self) } }

    func open() async throws {
        try locked {
            if cancelled { throw ConnectionFailure.cancelled }
            if let openFailure { throw openFailure }
            opened = true
        }
    }

    func send(_ data: Data) async throws {
        if sendDelayNs > 0 {
            try? await Task.sleep(nanoseconds: sendDelayNs)
        }
        try locked {
            if cancelled { throw ConnectionFailure.cancelled }
            let isHead = data.starts(with: Data("GET ".utf8)) || data.starts(with: Data("POST ".utf8))
            sent.append(data)
            guard isHead else { return }
            if replies.isEmpty {
                hangs = true
                return
            }
            switch replies.removeFirst() {
            case .bytes(let bytes): inbound.append(bytes)
            case .bytesThenHang(let bytes):
                inbound.append(bytes)
                hangs = true
            case .bytesThenClose(let bytes):
                inbound.append(bytes)
                eof = true
            case .close: eof = true
            }
        }
    }

    func receive(maxBytes: Int) async throws -> Data {
        while true {
            let step: Result<Data, ConnectionFailure>? = locked {
                if cancelled { return .failure(.cancelled) }
                if !inbound.isEmpty {
                    let n = Int.random(in: 1...min(maxBytes, inbound.count), using: &generator)
                    let piece = inbound.prefix(n)
                    inbound.removeFirst(n)
                    return .success(Data(piece))
                }
                if eof { return .success(Data()) }
                return nil
            }
            if let step { return try step.get() }
            // Nothing to read: wait for cancel (a hang) or more script.
            await withCheckedContinuation { (continuation: CheckedContinuation<Void, Never>) in
                lock.lock()
                if cancelled || !inbound.isEmpty || eof {
                    lock.unlock()
                    continuation.resume()
                } else {
                    waiters.append(continuation)
                    lock.unlock()
                }
            }
        }
    }

    func cancel() {
        let waiting: [CheckedContinuation<Void, Never>] = locked {
            cancelled = true
            let all = waiters
            waiters.removeAll()
            return all
        }
        waiting.forEach { $0.resume() }
    }

    private func locked<T>(_ body: () throws -> T) rethrows -> T {
        lock.lock()
        defer { lock.unlock() }
        return try body()
    }
}

/// Hands out scripted connections in order; fails the test run if it runs out.
final class ScriptedFactory: ByteConnectionFactory, @unchecked Sendable {
    private let box: LockedBox<[ScriptedConnection]>
    private let made = LockedBox<[ScriptedConnection]>([])

    init(_ connections: [ScriptedConnection]) {
        box = LockedBox(connections)
    }

    var connections: [ScriptedConnection] { made.get() }

    func makeConnection(host: String, port: Int, useTLS: Bool) -> ByteConnection {
        let next = box.update { list -> ScriptedConnection in
            list.isEmpty ? ScriptedConnection(replies: [], openFailure: .other) : list.removeFirst()
        }
        made.update { $0.append(next) }
        return next
    }
}

/// SplitMix64, for reproducible random cases.
struct SeededGenerator: RandomNumberGenerator, Sendable {
    private var state: UInt64

    init(seed: UInt64) { state = seed }

    mutating func next() -> UInt64 {
        state &+= 0x9E37_79B9_7F4A_7C15
        var z = state
        z = (z ^ (z >> 30)) &* 0xBF58_476D_1CE4_E5B9
        z = (z ^ (z >> 27)) &* 0x94D0_49BB_1331_11EB
        return z ^ (z >> 31)
    }
}

enum Responses {
    static func ping(colo: String = "TLV", asn: String = "cellcom", extra: String = "") -> Data {
        Data("HTTP/1.1 204 No Content\r\nX-Asn-Group: \(asn)\r\nX-Colo: \(colo)\r\nCache-Control: no-store\r\n\(extra)\r\n".utf8)
    }

    static func status(_ code: Int, _ reason: String = "X", body: String = "") -> Data {
        Data("HTTP/1.1 \(code) \(reason)\r\nContent-Length: \(body.utf8.count)\r\n\r\n\(body)".utf8)
    }

    static func download(_ size: Int, chunked: Bool = false) -> Data {
        let body = Data(repeating: 0xAB, count: size)
        guard chunked else {
            return Data("HTTP/1.1 200 OK\r\nContent-Length: \(size)\r\n\r\n".utf8) + body
        }
        var out = Data("HTTP/1.1 200 OK\r\nTransfer-Encoding: chunked\r\n\r\n".utf8)
        var offset = 0
        var piece = 1000
        while offset < size {
            let n = min(piece, size - offset)
            out += Data("\(String(n, radix: 16));ext=1\r\n".utf8) + body.subdata(in: offset..<offset + n) + Data("\r\n".utf8)
            offset += n
            piece = piece * 3 + 7
        }
        out += Data("0\r\nX-Trailer: 1\r\n\r\n".utf8)
        return out
    }

    static func uploaded(_ count: Int) -> Data {
        Data("HTTP/1.1 204 No Content\r\nX-Received-Bytes: \(count)\r\n\r\n".utf8)
    }
}
