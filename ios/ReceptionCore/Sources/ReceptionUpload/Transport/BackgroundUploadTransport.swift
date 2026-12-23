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
///
/// A background session follows every redirect and never asks its delegate, so this
/// transport cannot refuse one: a 307 or 308 from the ingest host would post the body to
/// the new address. The hosted address must therefore never redirect (phone test list).
/// What can be done is done after the fact: `IngestEndpoint.outcome` reports such an answer
/// as 308, so the ride is given up and nothing more is sent there.
public final class BackgroundUploadTransport: NSObject, UploadTransport, URLSessionDataDelegate, @unchecked Sendable {
    public static let sessionIdentifier = "com.rzailabs.receptionmonitor.upload"

    /// The system's completion handler, called once, on the main queue.
    private struct EventsDone: @unchecked Sendable {
        let call: () -> Void
    }

    private let endpoint: IngestEndpoint
    private let journal: LateResultJournal
    private let stops = UploadStopList()
    private let lock = NSLock()
    private var waiting: [Int: CheckedContinuation<TransportOutcome, Never>] = [:]
    private var received: [Int: Data] = [:]
    private var eventsDone: EventsDone?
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
        lock.withLock { eventsDone = EventsDone(call: completion) }
    }

    public func send(_ request: UploadRequest) async throws -> TransportOutcome {
        try Task.checkCancellation()
        let ticket = request.ticket ?? stops.ticket()
        if let late = journal.take(key: request.key) { return late }
        guard let file = request.bodyFile else { return .noAnswer }
        let running = await session.allTasks.first { $0.taskDescription == request.key && $0.state == .running }
        return await withCheckedContinuation { (c: CheckedContinuation<TransportOutcome, Never>) in
            var now: TransportOutcome?
            let started = stops.start(request, ticket: ticket) {
                if let running {
                    now = lock.withLock {
                        // Finished between the lookup and here: its answer is in the journal.
                        guard running.state == .running else { return journal.take(key: request.key) ?? .noAnswer }
                        waiting[running.taskIdentifier] = c
                        return nil
                    }
                } else {
                    let task = session.uploadTask(with: endpoint.request(for: request.call), fromFile: file)
                    task.taskDescription = request.key
                    lock.withLock { waiting[task.taskIdentifier] = c }
                    task.resume()
                }
            }
            if !started { c.resume(returning: .noAnswer) } else if let now { c.resume(returning: now) }
        }
    }

    public func cancel(rideId: String) async {
        stops.stop(rideId: rideId)
        await cancelTasks { $0.hasPrefix(rideId + "|") && UploadRequest.isUpload(key: $0) }
        journal.drop(rideId: rideId)
    }

    /// Also reaches tasks of an earlier launch that the system still holds.
    public func cancelUploads() async {
        stops.stopUploads()
        await cancelTasks(where: UploadRequest.isUpload(key:))
    }

    public func uploadTicket() -> Int { stops.ticket() }

    private func cancelTasks(where matches: (String) -> Bool) async {
        for task in await session.allTasks {
            if let key = task.taskDescription, matches(key) { task.cancel() }
        }
    }

    public func urlSession(_ session: URLSession, dataTask: URLSessionDataTask, didReceive data: Data) {
        lock.withLock { received[dataTask.taskIdentifier, default: Data()].append(data) }
    }

    public func urlSession(_ session: URLSession, task: URLSessionTask, didCompleteWithError error: Error?) {
        let body = lock.withLock { received.removeValue(forKey: task.taskIdentifier) } ?? Data()
        let call = task.taskDescription.flatMap(UploadRequest.call(key:))
        let outcome = error == nil
            ? call.map { endpoint.outcome(of: $0, response: task.response, body: body) } ?? .noAnswer : .noAnswer
        let waiter: CheckedContinuation<TransportOutcome, Never>? = lock.withLock {
            if let c = waiting.removeValue(forKey: task.taskIdentifier) { return c }
            if let key = task.taskDescription { journal.record(key: key, outcome: outcome) }
            return nil
        }
        waiter?.resume(returning: outcome)
    }

    public func urlSessionDidFinishEvents(forBackgroundURLSession session: URLSession) {
        let done = lock.withLock { () -> EventsDone? in
            defer { eventsDone = nil }
            return eventsDone
        }
        if let done { DispatchQueue.main.async { done.call() } }
    }
}
#endif
