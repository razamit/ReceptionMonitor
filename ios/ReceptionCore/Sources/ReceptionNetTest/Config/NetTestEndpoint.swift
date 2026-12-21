import Foundation

/// Where the test endpoint (the W08 Worker) answers. Routes are fixed by the Worker:
/// `GET /ping`, `GET /down-1m.bin`, `GET /down-4m.bin`, `POST /up`.
public struct NetTestEndpoint: Sendable, Equatable {
    public enum Scheme: String, Sendable {
        case https
        /// Local tests against `wrangler dev` only. The apps always use https.
        case http
    }

    public var scheme: Scheme
    public var host: String
    public var port: Int

    public init(scheme: Scheme = .https, host: String, port: Int? = nil) {
        self.scheme = scheme
        self.host = host
        self.port = port ?? (scheme == .https ? 443 : 80)
    }

    /// Placeholder until the owner picks the hostname (W08 open item 1, decision 14).
    public static let placeholder = NetTestEndpoint(host: "rm-test.rzailabs.com")

    /// Parses `https://host[:port]` or `http://host[:port]` with no path.
    public init?(baseURL: String) {
        guard let url = URL(string: baseURL), let raw = url.scheme?.lowercased(), let scheme = Scheme(rawValue: raw),
              let host = url.host, !host.isEmpty, url.path.isEmpty || url.path == "/", url.query == nil
        else { return nil }
        self.init(scheme: scheme, host: host, port: url.port)
    }

    /// The value of the Host header: the port only when it is not the scheme's default.
    public var hostHeader: String {
        let defaultPort = scheme == .https ? 443 : 80
        return port == defaultPort ? host : "\(host):\(port)"
    }

    public var useTLS: Bool { scheme == .https }

    public static let pingPath = "/ping"
    public static let uploadPath = "/up"

    /// The static download object for a budget's `down_bytes`, or nil when the Worker has
    /// no object of that size.
    public static func downloadPath(forBytes bytes: Int) -> String? {
        switch bytes {
        case 1_048_576: "/down-1m.bin"
        case 4_194_304: "/down-4m.bin"
        default: nil
        }
    }

    /// The Worker accepts at most this many bytes on `/up` (W08).
    public static let maxUploadBytes = 1_048_576

    public func url(_ path: String) -> URL {
        URL(string: "\(scheme.rawValue)://\(hostHeader)\(path)")!
    }
}
