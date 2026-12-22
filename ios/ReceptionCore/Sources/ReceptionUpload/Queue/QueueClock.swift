import Foundation
import ReceptionRecorder

/// A clock that only moves forward and that a change of the phone's wall clock does not
/// move (ingest_ref decision 11: clock jumps change nothing).
public protocol MonotonicSource: Sendable {
    func monotonicNow() -> Double
}

extension SystemRecorderClock: MonotonicSource {}

/// Queue time: the monotonic clock plus a stored offset. The monotonic clock restarts at
/// a reboot; when it reads less than the queue time at the last save, the offset is raised
/// so queue time continues from there. Time while the phone was off is not counted, so a
/// reboot can only make retries come sooner and the 30 and 14 day limits come later,
/// never the other way round (review note 16, open in ticket form in docs/reports/W21.md).
struct QueueClock: Sendable {
    let source: any MonotonicSource
    private(set) var offset: Double

    init(source: any MonotonicSource, state: QueueState) {
        self.source = source
        let mono = source.monotonicNow()
        offset = mono + state.clockOffset < state.lastNow ? state.lastNow - mono : state.clockOffset
    }

    func now() -> Double { source.monotonicNow() + offset }
}
