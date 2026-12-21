#if os(Linux)
import Foundation
import Glibc

/// Plain TCP over a POSIX socket, for running the HTTP/1.1 client against a local
/// `wrangler dev` in the Linux tests. No TLS: https endpoints fail with `.tls`.
/// The blocking calls run on a dispatch queue; `cancel()` shuts the socket down, which
/// wakes a blocked `recv` or `send`. The descriptor is closed when the object goes away,
/// so a cancel can never hit a reused descriptor.
public final class PosixByteConnection: ByteConnection, @unchecked Sendable {
    private let host: String
    private let port: Int
    private let useTLS: Bool
    private let lock = NSLock()
    private var fd: Int32 = -1
    private var cancelled = false
    private let queue = DispatchQueue(label: "ReceptionMonitor.posix-connection")

    public init(host: String, port: Int, useTLS: Bool) {
        self.host = host
        self.port = port
        self.useTLS = useTLS
    }

    deinit {
        if fd >= 0 { Glibc.close(fd) }
    }

    public func open() async throws {
        if useTLS { throw ConnectionFailure.tls }
        try await blocking { try self.connectBlocking() }
    }

    public func send(_ data: Data) async throws {
        try await blocking {
            let socket = try self.liveDescriptor()
            try data.withUnsafeBytes { raw in
                var offset = 0
                while offset < raw.count {
                    let n = Glibc.send(socket, raw.baseAddress! + offset, raw.count - offset, Int32(MSG_NOSIGNAL))
                    if n < 0 {
                        if errno == EINTR { continue }
                        throw self.isCancelled ? ConnectionFailure.cancelled : ConnectionFailure.closed
                    }
                    offset += n
                }
            }
        }
    }

    public func receive(maxBytes: Int) async throws -> Data {
        try await blocking {
            let socket = try self.liveDescriptor()
            var buffer = [UInt8](repeating: 0, count: max(1, maxBytes))
            while true {
                let n = Glibc.recv(socket, &buffer, buffer.count, 0)
                if n < 0 && errno == EINTR { continue }
                if self.isCancelled { throw ConnectionFailure.cancelled }
                if n < 0 { throw ConnectionFailure.closed }
                return Data(buffer[0..<n])
            }
        }
    }

    public func cancel() {
        lock.lock()
        cancelled = true
        let socket = fd
        lock.unlock()
        if socket >= 0 { shutdown(socket, Int32(SHUT_RDWR)) }
    }

    private var isCancelled: Bool {
        lock.lock()
        defer { lock.unlock() }
        return cancelled
    }

    private func liveDescriptor() throws -> Int32 {
        lock.lock()
        defer { lock.unlock() }
        if cancelled { throw ConnectionFailure.cancelled }
        guard fd >= 0 else { throw ConnectionFailure.other }
        return fd
    }

    private func blocking<T: Sendable>(_ work: @escaping @Sendable () throws -> T) async throws -> T {
        try await withCheckedThrowingContinuation { continuation in
            queue.async { continuation.resume(with: Result { try work() }) }
        }
    }

    private func connectBlocking() throws {
        var hints = addrinfo()
        hints.ai_family = AF_UNSPEC
        hints.ai_socktype = Int32(SOCK_STREAM.rawValue)
        var list: UnsafeMutablePointer<addrinfo>?
        guard getaddrinfo(host, String(port), &hints, &list) == 0, let first = list else {
            throw ConnectionFailure.dns
        }
        defer { freeaddrinfo(list) }
        var node: UnsafeMutablePointer<addrinfo>? = first
        while let info = node {
            node = info.pointee.ai_next
            let socket = Glibc.socket(info.pointee.ai_family, info.pointee.ai_socktype, info.pointee.ai_protocol)
            if socket < 0 { continue }
            lock.lock()
            if cancelled {
                lock.unlock()
                Glibc.close(socket)
                throw ConnectionFailure.cancelled
            }
            fd = socket
            lock.unlock()
            if Glibc.connect(socket, info.pointee.ai_addr, info.pointee.ai_addrlen) == 0 {
                var one: Int32 = 1
                setsockopt(socket, Int32(IPPROTO_TCP), TCP_NODELAY, &one, socklen_t(MemoryLayout<Int32>.size))
                return
            }
            lock.lock()
            fd = -1
            let wasCancelled = cancelled
            lock.unlock()
            Glibc.close(socket)
            if wasCancelled { throw ConnectionFailure.cancelled }
        }
        throw ConnectionFailure.connect
    }
}

public struct PosixConnectionFactory: ByteConnectionFactory {
    public init() {}

    public func makeConnection(host: String, port: Int, useTLS: Bool) -> ByteConnection {
        PosixByteConnection(host: host, port: port, useTLS: useTLS)
    }
}
#endif
