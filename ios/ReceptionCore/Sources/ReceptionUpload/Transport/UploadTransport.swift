import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

/// One request as the queue hands it over. `body` is the gzip body as stored; `bodyFile`
/// is the same bytes on disk, for transports that upload from a file.
public struct UploadRequest: Sendable, Equatable {
    public let call: UploadCall
    public let rideId: String
    public let seq: Int?
    public let body: Data
    public let bodyFile: URL?

    /// Identifies the request across app launches (background URLSession task description).
    public var key: String { "\(rideId)|\(call.rawValue)|\(seq.map(String.init) ?? "-")" }
}

/// What came back. `noAnswer` covers network errors, timeouts and cancelled requests:
/// the queue cannot tell whether the server handled it.
public enum TransportOutcome: Sendable, Equatable {
    case answered(status: Int, body: Data, retryAfterHeader: String?)
    case noAnswer
}

/// Sends queue requests. `send` throws only when the run must stop at once without
/// recording anything about the request (the app is being suspended or ended; tests use
/// it for app kills). Every other failure is an outcome.
public protocol UploadTransport: Sendable {
    func send(_ request: UploadRequest) async throws -> TransportOutcome
    /// Cancels the ride's requests in flight (a delete cancels them first, plan section 2).
    func cancel(rideId: String) async
}

/// The parts of an answer the queue reads (`schema/v1/response.schema.json`).
struct ParsedAnswer: Equatable {
    let status: Int
    /// The body's `status` field, such as `accepted` or `quarantined`.
    let bodyStatus: String?
    /// The longer of the body's `retry_after_s` and the `Retry-After` header, in seconds.
    let retryAfterS: Double

    init(status: Int, body: Data, retryAfterHeader: String?) {
        self.status = status
        let object = (try? JSONSerialization.jsonObject(with: body)) as? [String: Any]
        bodyStatus = object?["status"] as? String
        let fromBody = (object?["retry_after_s"] as? NSNumber)?.doubleValue ?? 0
        let fromHeader = retryAfterHeader.flatMap { Double($0.trimmingCharacters(in: .whitespaces)) } ?? 0
        retryAfterS = max(0, fromBody, fromHeader)
    }
}

/// The ingest base URL, such as `https://<project>.supabase.co/functions/v1/ingest` or a
/// local `http://127.0.0.1:54321/functions/v1/ingest`. Calls go to `<base>/v1/<call>`.
public struct IngestEndpoint: Sendable, Equatable {
    public let baseURL: URL

    public init?(baseURL string: String) {
        guard let url = URL(string: string.hasSuffix("/") ? String(string.dropLast()) : string),
              let scheme = url.scheme, scheme == "https" || scheme == "http", url.host != nil
        else { return nil }
        baseURL = url
    }

    public func url(for call: UploadCall) -> URL {
        baseURL.appendingPathComponent("v1").appendingPathComponent(call.rawValue)
    }

    /// The POST request for a call: JSON with `Content-Encoding: gzip`. IDs travel only in
    /// the body (plan section 2).
    public func request(for call: UploadCall) -> URLRequest {
        var r = URLRequest(url: url(for: call))
        r.httpMethod = "POST"
        r.setValue("application/json", forHTTPHeaderField: "Content-Type")
        r.setValue("gzip", forHTTPHeaderField: "Content-Encoding")
        r.timeoutInterval = 60
        return r
    }
}
