import Foundation
#if canImport(FoundationNetworking)
import FoundationNetworking
#endif

/// A plain URLSession transport (foreground session). Used by the Linux tests against the
/// local stack and as the fallback where a background session is not available.
public final class HTTPUploadTransport: UploadTransport, @unchecked Sendable {
    private let endpoint: IngestEndpoint
    private let session: URLSession
    private let lock = NSLock()
    private var inFlight: [String: [URLSessionTask]] = [:]

    public init(endpoint: IngestEndpoint, session: URLSession? = nil) {
        self.endpoint = endpoint
        if let session {
            self.session = session
        } else {
            let config = URLSessionConfiguration.ephemeral
            config.httpCookieStorage = nil
            config.urlCache = nil
            config.requestCachePolicy = .reloadIgnoringLocalCacheData
            self.session = URLSession(configuration: config)
        }
    }

    public func send(_ request: UploadRequest) async throws -> TransportOutcome {
        try Task.checkCancellation()
        var urlRequest = endpoint.request(for: request.call)
        urlRequest.httpBody = request.body
        return await withCheckedContinuation { (continuation: CheckedContinuation<TransportOutcome, Never>) in
            let holder = TaskHolder()
            let task = session.dataTask(with: urlRequest) { [weak self] data, response, error in
                self?.forget(request.rideId, holder.task)
                guard error == nil, let http = response as? HTTPURLResponse else {
                    continuation.resume(returning: .noAnswer)
                    return
                }
                continuation.resume(returning: .answered(status: http.statusCode, body: data ?? Data(),
                                                         retryAfterHeader: http.value(forHTTPHeaderField: "Retry-After")))
            }
            holder.task = task
            lock.withLock { inFlight[request.rideId, default: []].append(task) }
            task.resume()
        }
    }

    public func cancel(rideId: String) async {
        let tasks = lock.withLock { inFlight.removeValue(forKey: rideId) ?? [] }
        tasks.forEach { $0.cancel() }
    }

    private func forget(_ rideId: String, _ task: URLSessionTask?) {
        guard let task else { return }
        lock.withLock {
            inFlight[rideId]?.removeAll { $0 === task }
            if inFlight[rideId]?.isEmpty == true { inFlight[rideId] = nil }
        }
    }
}

private final class TaskHolder: @unchecked Sendable {
    var task: URLSessionTask?
}
