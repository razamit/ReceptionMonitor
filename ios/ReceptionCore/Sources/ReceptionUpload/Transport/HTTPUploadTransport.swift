import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

/// A plain URLSession transport (foreground session). Used by the Linux tests against the
/// local stack and as the fallback where a background session is not available. Refuses
/// redirects: a 307 or 308 would post the body to another host.
public final class HTTPUploadTransport: NSObject, UploadTransport, URLSessionDataDelegate, @unchecked Sendable {
    private struct Flight {
        let request: UploadRequest
        let task: URLSessionTask
        let continuation: CheckedContinuation<TransportOutcome, Never>
        var body = Data()
    }

    private let endpoint: IngestEndpoint
    private let stops = UploadStopList()
    private let lock = NSLock()
    private var inFlight: [Int: Flight] = [:]
    private var session: URLSession!

    /// With `session`, its configuration is used (tests); the delegate is always this one.
    public init(endpoint: IngestEndpoint, session given: URLSession? = nil) {
        self.endpoint = endpoint
        super.init()
        let config = given?.configuration ?? .ephemeral
        config.httpCookieStorage = nil
        config.urlCache = nil
        config.requestCachePolicy = .reloadIgnoringLocalCacheData
        session = URLSession(configuration: config, delegate: self, delegateQueue: nil)
    }

    public func send(_ request: UploadRequest) async throws -> TransportOutcome {
        try Task.checkCancellation()
        let ticket = request.ticket ?? stops.ticket()
        var urlRequest = endpoint.request(for: request.call)
        urlRequest.httpBody = request.body
        return await withCheckedContinuation { (continuation: CheckedContinuation<TransportOutcome, Never>) in
            let started = stops.start(request, ticket: ticket) {
                let task = session.dataTask(with: urlRequest)
                lock.withLock {
                    inFlight[task.taskIdentifier] = Flight(request: request, task: task, continuation: continuation)
                }
                task.resume()
            }
            if !started { continuation.resume(returning: .noAnswer) }
        }
    }

    public func cancel(rideId: String) async {
        stops.stop(rideId: rideId)
        cancelTasks { $0.rideId == rideId && $0.call != .delete }
    }

    public func cancelUploads() async {
        stops.stopUploads()
        cancelTasks { $0.call != .delete }
    }

    public func uploadTicket() -> Int { stops.ticket() }

    private func cancelTasks(where matches: (UploadRequest) -> Bool) {
        let tasks = lock.withLock { inFlight.values.filter { matches($0.request) }.map(\.task) }
        tasks.forEach { $0.cancel() }
    }

    public func urlSession(_ session: URLSession, task: URLSessionTask,
                           willPerformHTTPRedirection response: HTTPURLResponse, newRequest request: URLRequest,
                           completionHandler: @escaping @Sendable (URLRequest?) -> Void) {
        completionHandler(nil)
    }

    public func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        lock.withLock { inFlight[dataTask.taskIdentifier]?.body.append(data) }
    }

    public func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        guard let flight = lock.withLock({ inFlight.removeValue(forKey: task.taskIdentifier) }) else { return }
        flight.continuation.resume(returning: error == nil
            ? endpoint.outcome(of: flight.request.call, response: task.response, body: flight.body) : .noAnswer)
    }
}
