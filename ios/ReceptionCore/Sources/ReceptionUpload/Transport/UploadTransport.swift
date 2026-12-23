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
    /// `UploadTransport.uploadTicket` from before the queue asked whether uploads may go
    /// out. Delete calls carry none.
    public var ticket: Int?

    /// Identifies the request across app launches (background URLSession task description).
    public var key: String { "\(rideId)|\(call.rawValue)|\(seq.map(String.init) ?? "-")" }

    /// The call a key names, or nil when it is no request key.
    static func call(key: String) -> UploadCall? {
        let parts = key.split(separator: "|")
        return parts.count == 3 ? UploadCall(rawValue: String(parts[1])) : nil
    }

    /// Whether a key names a chunk or finish (ride data), not a delete call.
    static func isUpload(key: String) -> Bool { call(key: key).map { $0 != .delete } ?? false }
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
    /// Cancels the ride's chunk or finish in flight (a delete cancels them first, plan
    /// section 2). One that has not started yet must not start any more. A delete call in
    /// flight goes on, and later ones still go out.
    func cancel(rideId: String) async
    /// Cancels every chunk and finish in flight, because uploads may not go out now, and
    /// refuses those whose ticket is from before this call. Delete calls go on, and later
    /// uploads may start.
    func cancelUploads() async
    /// The queue takes one before it asks whether uploads may go out, and hands it over
    /// with the chunk or finish.
    func uploadTicket() -> Int
}

extension UploadTransport {
    /// For transports that answer at once (test fakes).
    public func cancelUploads() async {}
    public func uploadTicket() -> Int { 0 }
}

/// The parts of an answer the queue reads (`schema/v1/response.schema.json`).
struct ParsedAnswer: Equatable {
    let status: Int
    /// The body's `status` field, such as `accepted` or `quarantined`.
    let bodyStatus: String?
    /// The longer of the body's `retry_after_s` and the `Retry-After` header, in seconds,
    /// each read as at most a day.
    let retryAfterS: Double

    /// A longer wait is read as a day, as on Android: a proxy's answer must not hold an
    /// owed delete for good. The queue tries daily anyway.
    static let maxRetryAfterS: Double = 86_400

    init(status: Int, body: Data, retryAfterHeader: String?) {
        self.status = status
        let object = (try? JSONSerialization.jsonObject(with: body)) as? [String: Any]
        bodyStatus = object?["status"] as? String
        retryAfterS = max(Self.wait((object?["retry_after_s"] as? NSNumber)?.doubleValue),
                          Self.wait(retryAfterHeader.flatMap { Double($0.trimmingCharacters(in: .whitespaces)) }))
    }

    /// Missing, negative, infinite and not-a-number all mean "no wait asked for".
    private static func wait(_ seconds: Double?) -> Double {
        guard let seconds, seconds.isFinite, seconds > 0 else { return 0 }
        return min(seconds, maxRetryAfterS)
    }
}

/// The ingest base URL, such as `https://<project>.supabase.co/functions/v1/ingest` or a
/// local `http://127.0.0.1:54321/functions/v1/ingest`. Calls go to `<base>/v1/<call>`.
/// Empty or unreadable gives nil: that build has no upload.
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
        // URLSession adds the phone's language list and a user agent with the app build and
        // system versions unless the request carries its own. Neither is in the consent text.
        r.setValue("en", forHTTPHeaderField: "Accept-Language")
        r.setValue("ReceptionMonitor", forHTTPHeaderField: "User-Agent")
        r.timeoutInterval = 60
        return r
    }

    /// The outcome of a finished task. An answer that came from another address, because
    /// the session followed a redirect (a background session always does), is reported as
    /// the redirect it was: the queue then gives the ride up, as it does when a redirect
    /// was refused, and sends nothing more there.
    func outcome(of call: UploadCall, response: URLResponse?, body: Data) -> TransportOutcome {
        guard let http = response as? HTTPURLResponse else { return .noAnswer }
        let asked = url(for: call)
        if let from = http.url, from.scheme != asked.scheme || from.host != asked.host || from.port != asked.port
            || from.path != asked.path {
            return .answered(status: 308, body: Data(), retryAfterHeader: nil)
        }
        return .answered(status: http.statusCode, body: body,
                         retryAfterHeader: http.value(forHTTPHeaderField: "Retry-After"))
    }
}
