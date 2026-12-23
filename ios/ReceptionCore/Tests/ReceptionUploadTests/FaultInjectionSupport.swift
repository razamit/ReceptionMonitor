import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif
import ReceptionRecorder
@testable import ReceptionUpload

// Fakes of the W12 and W21 review's fault injection (ReviewFaultInjectionTests.swift).

/// Counts effects (store writes and requests) and can end the process at one of them:
/// from that effect on every store and transport call throws, as if the app had died.
final class Fuse: @unchecked Sendable {
    struct Dead: Error {}
    enum Mode: Sendable, CustomStringConvertible {
        case never
        /// Dies before effect number `k` (counted from 1) takes place.
        case before(Int)
        /// Dies right after effect number `k` took place.
        case after(Int)

        var description: String {
            switch self {
            case .never: return "no kill"
            case let .before(k): return "kill before effect \(k)"
            case let .after(k): return "kill after effect \(k)"
            }
        }
    }

    private let lock = NSLock()
    private let mode: Mode
    private var _count = 0
    private var _dead = false
    private var _log: [String] = []

    init(_ mode: Mode = .never) { self.mode = mode }

    var count: Int { lock.withLock { _count } }
    var dead: Bool { lock.withLock { _dead } }
    var log: [String] { lock.withLock { _log } }

    func alive() throws {
        if dead { throw Dead() }
    }

    func run<T>(_ name: String, _ effect: () throws -> T) throws -> T {
        try lock.withLock {
            if _dead { throw Dead() }
            _count += 1
            _log.append(name)
            if case let .before(k) = mode, k == _count {
                _dead = true
                throw Dead()
            }
        }
        let value = try effect()
        try lock.withLock {
            if case let .after(k) = mode, k == _count {
                _dead = true
                throw Dead()
            }
        }
        return value
    }
}

/// The real file store behind a fuse, plus a "disk full" switch that makes every state
/// save throw while the bodies and reads keep working.
final class FaultyStore: UploadStore, @unchecked Sendable {
    struct DiskFull: Error {}

    let inner: FileUploadStore
    let fuse: Fuse
    private let lock = NSLock()
    private var _saves = 0
    private var _fullFromSave: Int?

    init(root: URL, fuse: Fuse = Fuse()) throws {
        inner = try FileUploadStore(root: root, protection: NoStorageProtection())
        self.fuse = fuse
    }

    /// State saves so far, failed ones included.
    var saves: Int { lock.withLock { _saves } }

    /// The disk is full from state save number `k` on (counted from 1); nil frees it.
    func diskFull(fromSave k: Int?) { lock.withLock { _fullFromSave = k } }

    func loadState() throws -> QueueState {
        try fuse.alive()
        return try inner.loadState()
    }

    func saveState(_ state: QueueState) throws {
        let full = lock.withLock { () -> Bool in
            _saves += 1
            return _fullFromSave.map { _saves >= $0 } ?? false
        }
        if full { throw DiskFull() }
        try fuse.run("save") { try inner.saveState(state) }
    }

    func writeBodies(of ride: PreparedRide) throws {
        try fuse.run("writeBodies") { try inner.writeBodies(of: ride) }
    }

    func body(rideId: String, call: UploadCall, seq: Int?) throws -> Data {
        try fuse.alive()
        return try inner.body(rideId: rideId, call: call, seq: seq)
    }

    func bodyFile(rideId: String, call: UploadCall, seq: Int?) -> URL? {
        inner.bodyFile(rideId: rideId, call: call, seq: seq)
    }

    func removeBodies(rideId: String, keepDelete: Bool) throws {
        try fuse.run("removeBodies") { try inner.removeBodies(rideId: rideId, keepDelete: keepDelete) }
    }

    func noteDelete(rideId: String, reason: String) throws {
        try fuse.run("noteDelete") { try inner.noteDelete(rideId: rideId, reason: reason) }
    }

    func notedDelete(rideId: String) -> String? { inner.notedDelete(rideId: rideId) }

    func removeOrphans(keeping rideIds: Set<String>) throws {
        try inner.removeOrphans(keeping: rideIds)
    }
}

/// The network and a small server: keeps every request that left the phone (`wire`) and
/// which rides the server holds. A kill "after" a send means the server got the request
/// and the phone never saw the answer.
final class WireTransport: UploadTransport, @unchecked Sendable {
    struct Sent: Equatable, CustomStringConvertible {
        let call: UploadCall
        let rideId: String
        let seq: Int?
        var description: String { "\(call.rawValue)\(seq.map { " \($0)" } ?? "")" }
    }

    private let lock = NSLock()
    private var _fuse = Fuse()
    private var _wire: [Sent] = []
    private var _held: Set<String> = []
    private var _cancelled: [String] = []
    private var attempts: [String: Int] = [:]
    /// An answer in place of the healthy server's, by request and attempt (from 1). nil
    /// lets the server take the request.
    private let script: (UploadRequest, Int) -> TransportOutcome?

    init(_ script: @escaping (UploadRequest, Int) -> TransportOutcome? = { _, _ in nil }) {
        self.script = script
    }

    var fuse: Fuse {
        get { lock.withLock { _fuse } }
        set { lock.withLock { _fuse = newValue } }
    }
    var wire: [Sent] { lock.withLock { _wire } }
    var held: Set<String> { lock.withLock { _held } }
    var cancelled: [String] { lock.withLock { _cancelled } }

    func send(_ request: UploadRequest) async throws -> TransportOutcome {
        let name = "send \(request.call.rawValue)\(request.seq.map { " \($0)" } ?? "")"
        return try fuse.run(name) {
            lock.withLock {
                _wire.append(Sent(call: request.call, rideId: request.rideId, seq: request.seq))
                attempts[request.key, default: 0] += 1
                if let scripted = script(request, attempts[request.key]!) { return scripted }
                let status: String
                switch request.call {
                case .chunk:
                    _held.insert(request.rideId)
                    status = "stored"
                case .finish:
                    status = "accepted"
                case .delete:
                    _held.remove(request.rideId)
                    status = "deleted"
                }
                return .answered(status: 200, body: Data("{\"status\":\"\(status)\"}".utf8), retryAfterHeader: nil)
            }
        }
    }

    func cancel(rideId: String) async {
        lock.withLock { _cancelled.append(rideId) }
    }
}

/// Answers every request 200 without a network and keeps the paths asked for.
final class StubProtocol: URLProtocol, @unchecked Sendable {
    private static let lock = NSLock()
    nonisolated(unsafe) private static var _paths: [String] = []

    static var paths: [String] { lock.withLock { _paths } }
    static func reset() { lock.withLock { _paths = [] } }

    override class func canInit(with request: URLRequest) -> Bool { true }
    override class func canonicalRequest(for request: URLRequest) -> URLRequest { request }

    override func startLoading() {
        let url = request.url!
        Self.lock.withLock { Self._paths.append(url.path) }
        let response = HTTPURLResponse(url: url, statusCode: 200, httpVersion: "HTTP/1.1", headerFields: nil)!
        client?.urlProtocol(self, didReceive: response, cacheStoragePolicy: .notAllowed)
        client?.urlProtocol(self, didLoad: Data("{\"status\":\"stored\"}".utf8))
        client?.urlProtocolDidFinishLoading(self)
    }

    override func stopLoading() {}
}
