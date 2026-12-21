import Foundation

/// Why a connection failed, in the terms of the contract's `probe_err` / `test_err`.
public enum ConnectionFailure: Error, Sendable, Equatable {
    /// No usable network (on iOS: no cellular path).
    case noNetwork
    case dns
    case connect
    case tls
    /// The peer closed or reset the connection.
    case closed
    /// `cancel()` was called (by a deadline or by stop).
    case cancelled
    case other
}

/// A byte stream to the test endpoint: TCP, with TLS for https. On iOS it is an
/// `NWConnection` that may use cellular only (`NWByteConnection`); on Linux tests a plain
/// socket (`PosixByteConnection`); in unit tests a scripted fake.
///
/// One owner uses a connection at a time; only `cancel()` may come from another task.
public protocol ByteConnection: AnyObject, Sendable {
    /// Resolves, connects and handshakes. Throws `ConnectionFailure`.
    func open() async throws
    /// Sends all of `data`. Throws `ConnectionFailure`.
    func send(_ data: Data) async throws
    /// Receives up to `maxBytes`. Empty data means the peer closed. Throws `ConnectionFailure`.
    func receive(maxBytes: Int) async throws -> Data
    /// Closes the connection at once. Pending and later calls fail with `.cancelled`.
    /// Safe to call more than once and from any task.
    func cancel()
}

/// Makes connections to one endpoint.
public protocol ByteConnectionFactory: Sendable {
    func makeConnection(host: String, port: Int, useTLS: Bool) -> ByteConnection
}
