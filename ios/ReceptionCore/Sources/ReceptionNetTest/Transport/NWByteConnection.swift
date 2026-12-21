#if canImport(Network)
import Foundation
import Network
import Security
import ReceptionModel

/// Makes `NWConnection`s that may use the cellular interface only (plan section 3), so
/// the tests measure the mobile network even when the phone joined the train Wi-Fi.
/// Not compiled on Linux; not yet run on a device (W20 S2 on the Mac).
public struct CellularConnectionFactory: ByteConnectionFactory {
    /// False only for the simulator and local debugging, where there is no cellular path.
    public var requireCellular: Bool
    /// Connections that were ready on another interface and so were refused.
    public let offCellular = OffCellularLog()

    public init(requireCellular: Bool = true) {
        self.requireCellular = requireCellular
    }

    public func makeConnection(host: String, port: Int, useTLS: Bool) -> ByteConnection {
        NWByteConnection(host: host, port: port, useTLS: useTLS, requireCellular: requireCellular,
                         offCellular: offCellular)
    }
}

/// A TCP (and TLS for https) connection through Network.framework.
///
/// - `requiredInterfaceType = .cellular`: the system never routes it over Wi-Fi. Without a
///   cellular path the connection goes to `.waiting`; that is reported at once as
///   `noNetwork` (the tests run in bad coverage too, and a failed test is a result).
///   When it is ready, its path is checked again: a ready path without cellular is
///   cancelled, failed as `noNetwork` and written to the `OffCellularLog`, so a Wi-Fi
///   measurement can never pass as a cellular one.
/// - Expensive and constrained (Low Data Mode) paths are allowed: cellular is expensive
///   by definition.
/// - TLS offers ALPN `http/1.1` only, since the client speaks HTTP/1.1.
public final class NWByteConnection: ByteConnection, @unchecked Sendable {
    private let connection: NWConnection
    private let queue = DispatchQueue(label: "ReceptionMonitor.nw-connection")
    private let lock = NSLock()
    private var openContinuation: CheckedContinuation<Void, Error>?
    private var cancelled = false
    private let requireCellular: Bool
    private let offCellular: OffCellularLog?

    public init(host: String, port: Int, useTLS: Bool, requireCellular: Bool, offCellular: OffCellularLog? = nil) {
        self.requireCellular = requireCellular
        self.offCellular = offCellular
        let tcp = NWProtocolTCP.Options()
        tcp.noDelay = true
        let parameters: NWParameters
        if useTLS {
            let tls = NWProtocolTLS.Options()
            sec_protocol_options_add_tls_application_protocol(tls.securityProtocolOptions, "http/1.1")
            parameters = NWParameters(tls: tls, tcp: tcp)
        } else {
            parameters = NWParameters(tls: nil, tcp: tcp)
        }
        if requireCellular { parameters.requiredInterfaceType = .cellular }
        parameters.prohibitExpensivePaths = false
        parameters.prohibitConstrainedPaths = false
        let nwPort = NWEndpoint.Port(rawValue: UInt16(clamping: port)) ?? .https
        connection = NWConnection(host: NWEndpoint.Host(host), port: nwPort, using: parameters)
    }

    deinit {
        connection.cancel()
    }

    public func open() async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            lock.lock()
            if cancelled {
                lock.unlock()
                continuation.resume(throwing: ConnectionFailure.cancelled)
                return
            }
            openContinuation = continuation
            lock.unlock()
            connection.stateUpdateHandler = { [weak self] state in self?.handle(state) }
            connection.start(queue: queue)
        }
    }

    public func send(_ data: Data) async throws {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Void, Error>) in
            connection.send(content: data, completion: .contentProcessed { [weak self] error in
                if let error {
                    continuation.resume(throwing: self?.ioFailure(error) ?? ConnectionFailure.cancelled)
                } else {
                    continuation.resume()
                }
            })
        }
    }

    public func receive(maxBytes: Int) async throws -> Data {
        try await withCheckedThrowingContinuation { (continuation: CheckedContinuation<Data, Error>) in
            connection.receive(minimumIncompleteLength: 1, maximumLength: max(1, maxBytes)) {
                [weak self] data, _, isComplete, error in
                if let data, !data.isEmpty {
                    continuation.resume(returning: data)
                } else if let error {
                    continuation.resume(throwing: self?.ioFailure(error) ?? ConnectionFailure.cancelled)
                } else if isComplete {
                    continuation.resume(returning: Data())
                } else {
                    continuation.resume(throwing: ConnectionFailure.other)
                }
            }
        }
    }

    public func cancel() {
        lock.lock()
        cancelled = true
        lock.unlock()
        connection.cancel()
        resumeOpen(throwing: .cancelled)
    }

    // MARK: State

    private func handle(_ state: NWConnection.State) {
        switch state {
        case .ready:
            if requireCellular, connection.currentPath?.usesInterfaceType(.cellular) != true {
                offCellular?.record(Self.transport(of: connection.currentPath))
                resumeOpen(throwing: .noNetwork)
                connection.cancel()
            } else {
                resumeOpen(throwing: nil)
            }
        case .waiting(let error):
            resumeOpen(throwing: Self.openFailure(error, waiting: true))
            connection.cancel()
        case .failed(let error):
            resumeOpen(throwing: Self.openFailure(error, waiting: false))
        case .cancelled:
            resumeOpen(throwing: .cancelled)
        default:
            break
        }
    }

    private func resumeOpen(throwing failure: ConnectionFailure?) {
        lock.lock()
        let continuation = openContinuation
        openContinuation = nil
        lock.unlock()
        guard let continuation else { return }
        if let failure { continuation.resume(throwing: failure) } else { continuation.resume() }
    }

    private var isCancelled: Bool {
        lock.lock()
        defer { lock.unlock() }
        return cancelled
    }

    private func ioFailure(_ error: NWError) -> ConnectionFailure {
        if isCancelled { return .cancelled }
        switch error {
        case .posix(let code) where code == .ECANCELED: return .cancelled
        case .tls: return .tls
        default: return .closed
        }
    }

    /// The interface a refused path was on, in `transport` terms.
    static func transport(of path: NWPath?) -> Transport {
        guard let path else { return .none }
        return path.usesInterfaceType(.wifi) ? .wifi : .other
    }

    static func openFailure(_ error: NWError, waiting: Bool) -> ConnectionFailure {
        switch error {
        case .dns: return .dns
        case .tls: return .tls
        case .posix(let code):
            switch code {
            case .ECONNREFUSED, .ECONNRESET, .ETIMEDOUT: return .connect
            case .ENETDOWN, .ENETUNREACH, .EHOSTUNREACH, .ENOTCONN: return .noNetwork
            case .ECANCELED: return .cancelled
            default: return waiting ? .noNetwork : .connect
            }
        default:
            return waiting ? .noNetwork : .other
        }
    }
}
#endif
