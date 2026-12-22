#if os(iOS)
import Foundation

/// The iPhone transport: a background `URLSession`, so an upload the system has taken
/// over finishes even when the app is suspended (plan section 2). Bodies are uploaded from
/// the queue's files. Each task carries the request key as its description:
/// - an answer that arrives while the queue waits resumes it;
/// - an answer that arrives after the app was ended goes to the `LateResultJournal`, and
///   the queue's next send of that request takes it instead of sending again;
/// - a send for a request whose task is still running waits for that task.
/// Not built or run on a device yet (W21 runs on Linux); the portable parts are tested.
public final class BackgroundUploadTransport: NSObject, UploadTransport, URLSessionDataDelegate, @unchecked Sendable {
    public static let sessionIdentifier = "com.rzailabs.receptionmonitor.upload"

    private let endpoint: IngestEndpoint
    private let journal: LateResultJournal
    private let lock = NSLock()
    private var waiting: [Int: CheckedContinuation<TransportOutcome, Never>] = [:]
    private var received: [Int: Data] = [:]
    private var eventsDone: (() -> Void)?
    private var session: URLSession!

    public init(endpoint: IngestEndpoint, journal: LateResultJournal) {
        self.endpoint = endpoint
        self.journal = journal
        super.init()
        let config = URLSessionConfiguration.background(withIdentifier: Self.sessionIdentifier)
        config.sessionSendsLaunchEvents = true
        config.isDiscretionary = false
        config.httpCookieStorage = nil
        config.urlCache = nil
        session = URLSession(configuration: config, delegate: self, delegateQueue: nil)
    }

    /// From `application(_:handleEventsForBackgroundURLSession:completionHandler:)`.
    public func handleEvents(completion: @escaping () -> Void) {
        lock.withLock { eventsDone = completion }
    }

    public func send(_ request: UploadRequest) async throws -> TransportOutcome {
        try Task.checkCancellation()
        if let late = journal.take(key: request.key) { return late }
        guard let file = request.bodyFile else { return .noAnswer }
        let running = await session.allTasks.first { $0.taskDescription == request.key && $0.state == .running }
        return await withCheckedContinuation { (c: CheckedContinuation<TransportOutcome, Never>) in
            let task: URLSessionTask
            if let running {
                task = running
            } else {
                task = session.uploadTask(with: endpoint.request(for: request.call), fromFile: file)
                task.taskDescription = request.key
            }
            let now: TransportOutcome? = lock.withLock {
                if running != nil && task.state != .running {
                    // Finished between the lookup and here: its answer is in the journal.
                    return journal.take(key: request.key) ?? .noAnswer
                }
                waiting[task.taskIdentifier] = c
                return nil
            }
            if let now { c.resume(returning: now) } else if running == nil { task.resume() }
        }
    }

    public func cancel(rideId: String) async {
        for task in await session.allTasks where task.taskDescription?.hasPrefix(rideId + "|") == true {
            task.cancel()
        }
        journal.drop(rideId: rideId)
    }

    public func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        lock.withLock { received[dataTask.taskIdentifier, default: Data()].append(data) }
    }

    public func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        let body = lock.withLock { received.removeValue(forKey: task.taskIdentifier) } ?? Data()
        let outcome: TransportOutcome
        if error == nil, let http = task.response as? HTTPURLResponse {
            outcome = .answered(status: http.statusCode, body: body,
                                retryAfterHeader: http.value(forHTTPHeaderField: "Retry-After"))
        } else {
            outcome = .noAnswer
        }
        let waiter: CheckedContinuation<TransportOutcome, Never>? = lock.withLock {
            if let c = waiting.removeValue(forKey: task.taskIdentifier) { return c }
            if let key = task.taskDescription { journal.record(key: key, outcome: outcome) }
            return nil
        }
        waiter?.resume(returning: outcome)
    }

    public func urlSessionDidFinishEvents(forBackgroundURLSession session: URLSession) {
        let done = lock.withLock { () -> (() -> Void)? in
            defer { eventsDone = nil }
            return eventsDone
        }
        if let done { DispatchQueue.main.async(execute: done) }
    }
}
#endif
