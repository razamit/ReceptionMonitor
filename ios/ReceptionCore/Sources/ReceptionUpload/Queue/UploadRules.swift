import Foundation

/// How the queue reacts to one answer (plan section 2; client.py `_handle` and `_delete`).
/// Pure functions on one entry, so the rules read in one place.
enum UploadRules {
    enum Next: Equatable {
        /// Send the ride's next request now.
        case next
        case stop
    }

    enum DeleteNext: Equatable {
        case retry
        case waitForUpdate
        /// The call is settled: 200, 404 and 410 mean the server holds no such ride; any
        /// other code is final and marks the ride delete_failed.
        case done
    }

    /// Delay after the n-th failure in a row: the backoff step, or Retry-After when longer.
    static func delay(failures: Int, retryAfterS: Double, params: UploadParams) -> Double {
        let steps = params.retryBackoffS
        return max(steps[min(failures, steps.count - 1)], retryAfterS)
    }

    static func handle(_ e: inout QueueEntry, call: UploadCall, seq: Int?, outcome: TransportOutcome,
                       now: Double, params: UploadParams) -> Next {
        guard case let .answered(code, body, header) = outcome else {
            backOff(&e, retryAfterS: 0, now: now, params: params)
            return .stop
        }
        let answer = ParsedAnswer(status: code, body: body, retryAfterHeader: header)
        switch code {
        case 200:
            e.fails = 0
            if call == .chunk, let seq {
                e.acked.insert(seq)
                e.status = .uploading
                return .next
            }
            e.status = .uploaded
            e.answer = answer.bodyStatus
            return .stop
        case 404 where call == .chunk && seq == 0:
            // The server does not know a ride at its first chunk: a restart cannot help.
            backOff(&e, retryAfterS: answer.retryAfterS, now: now, params: params)
            return .stop
        case 404:
            // The server dropped the unfinished ride: start again from seq 0.
            e.acked.removeAll()
            e.status = .queued
            return .next
        case 410:
            e.status = .deleted
            e.reason = "server"
            return .stop
        case 426:
            e.waitingUpdate = true
            return .stop
        case 429, 500...:
            e.other5xx = e.other5xx || (code >= 500 && code != 503)
            backOff(&e, retryAfterS: answer.retryAfterS, now: now, params: params)
            return .stop
        default:
            e.status = .rejected
            e.reason = String(code)
            return .stop
        }
    }

    static func handleDelete(_ e: inout QueueEntry, outcome: TransportOutcome, now: Double,
                             params: UploadParams) -> DeleteNext {
        let code: Int?
        var retryAfter: Double = 0
        if case let .answered(status, body, header) = outcome {
            code = status
            retryAfter = ParsedAnswer(status: status, body: body, retryAfterHeader: header).retryAfterS
        } else {
            code = nil
        }
        guard let code, code != 429, code < 500 else {
            e.deleteNextAt = now + delay(failures: e.deleteFails, retryAfterS: retryAfter, params: params)
            e.deleteFails += 1
            return .retry
        }
        if code == 426 {
            e.waitingUpdate = true
            return .waitForUpdate
        }
        e.deletePending = false
        if ![200, 404, 410].contains(code) {
            e.status = .deleteFailed
            e.reason = String(code)
        }
        return .done
    }

    private static func backOff(_ e: inout QueueEntry, retryAfterS: Double, now: Double, params: UploadParams) {
        e.nextAt = now + delay(failures: e.fails, retryAfterS: retryAfterS, params: params)
        e.fails += 1
    }
}
