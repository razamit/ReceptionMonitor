import Foundation
import ReceptionModel

/// Runs one recording at a time: starts location, ticks every 5 s on a fixed grid,
/// appends each tick to the store, applies the end rules, and closes the recording.
/// Active tests (if given) start after location and stop before it.
///
/// Concurrency: the manager is an actor and the whole life of a recording is one task
/// (`run`), so create, ticks and finish happen in order. Location callbacks only write
/// to `LatestFixBox` (its own lock). `stop()` cancels the run task and waits for it, so
/// no tick is appended after the recording is finished, and concurrent `stop()` calls
/// share one result.
public actor RecordingManager {
    private let clock: RecorderClock
    private let location: LocationSource
    private let fixes: LatestFixBox
    private let engine: TickEngine
    private let activeTests: ActiveTestRunner?
    private let store: RideStore
    private let deviceInfo: DeviceInfoReader
    private let judge: TrackFixJudge
    private let policy: RecordingEndPolicy
    private let tickS: Double
    /// Grid slots inside the 5 hour limit (3,600 at the defaults).
    private let maxTicks: Int
    /// The least time between the stored times of two ticks (ticket 0041).
    private static let minTickGapMs: Double = 1000

    private var run: Task<RecordingSummary, Never>?
    private var status = RecorderStatus.idle
    private var lastSummary: RecordingSummary?
    private var observers: [UUID: AsyncStream<RecorderStatus>.Continuation] = [:]

    public init(
        clock: RecorderClock,
        location: LocationSource,
        radio: RadioReader,
        device: DeviceStateReader,
        store: RideStore,
        deviceInfo: DeviceInfoReader,
        params: RecordingParams = RecordingParams(),
        judge: TrackFixJudge? = nil,
        activeTests: ActiveTestRunner? = nil
    ) {
        self.clock = clock
        self.location = location
        fixes = LatestFixBox(clock: clock)
        engine = TickEngine(fixes: fixes, radio: radio, device: device, activeTests: activeTests)
        self.activeTests = activeTests
        self.store = store
        self.deviceInfo = deviceInfo
        self.judge = judge ?? UsableFixJudge(params: params)
        policy = RecordingEndPolicy(params: params)
        tickS = params.tickS
        maxTicks = Int((params.maxRecordingS / params.tickS).rounded(.up))
    }

    // MARK: Public API

    /// Starts a recording. The first tick is taken at once, then one every 5 s.
    public func start(_ info: RecordingStartInfo) throws -> RecordingID {
        guard run == nil else { throw RecorderError.alreadyRecording }
        let startMono = clock.monotonicNow()
        let startWall = clock.wallNow()
        let meta = RecordingMeta(id: .make(), startedMono: startMono, startedWall: startWall,
                                 tickIntervalS: tickS, device: deviceInfo.read(), start: info)
        lastSummary = nil
        setStatus(RecorderStatus(phase: .recording, recordingID: meta.id, startedWall: startWall, elapsedS: 0,
                                 tickCount: 0, missedTicks: 0, lastTick: nil, lastOnTrackS: nil))
        run = Task { await self.perform(meta) }
        return meta.id
    }

    /// Stops the recording and returns its summary once it is saved. Without a running
    /// recording, returns the last summary (or nil).
    @discardableResult
    public func stop() async -> RecordingSummary? {
        guard let run else { return lastSummary }
        run.cancel()
        return await run.value
    }

    /// Waits for the running recording to end by itself or by `stop()`.
    public func waitUntilFinished() async -> RecordingSummary? {
        guard let run else { return lastSummary }
        return await run.value
    }

    public var isRecording: Bool { run != nil }

    public func currentStatus() -> RecorderStatus { status }

    /// A stream of status updates, starting with the current one.
    public func statusUpdates() -> AsyncStream<RecorderStatus> {
        let (stream, continuation) = AsyncStream<RecorderStatus>.makeStream(bufferingPolicy: .bufferingNewest(1))
        let key = UUID()
        observers[key] = continuation
        continuation.yield(status)
        continuation.onTermination = { [weak self] _ in
            Task { await self?.removeObserver(key) }
        }
        return stream
    }

    // MARK: Recording life

    private func perform(_ meta: RecordingMeta) async -> RecordingSummary {
        do {
            try await store.create(meta)
        } catch {
            return conclude(RecordingSummary(id: meta.id, reason: .storageError, tickCount: 0, missedTicks: 0,
                                             durationS: 0, saved: false))
        }
        fixes.reset()
        await location.start(sink: fixes)
        await activeTests?.start(startMono: meta.startedMono, profile: meta.budgetProfile)
        let outcome = await tickLoop(meta)
        await activeTests?.stop()
        await location.stop()

        let endMono = clock.monotonicNow()
        let end = RecordingEnd(reason: outcome.reason, endedMono: endMono, endedWall: clock.wallNow(),
                               tickCount: outcome.ticks, missedTicks: outcome.missed)
        var saved = true
        if outcome.ticks == 0 {
            try? await store.discard(meta.id, force: true)
            saved = false
        } else {
            do { try await store.finish(meta.id, end: end) } catch { saved = false }
        }
        return conclude(RecordingSummary(id: meta.id, reason: outcome.reason, tickCount: outcome.ticks,
                                         missedTicks: outcome.missed, durationS: endMono - meta.startedMono,
                                         saved: saved))
    }

    private struct LoopOutcome {
        var reason: EndReason
        var ticks: Int
        var missed: Int
    }

    private func tickLoop(_ meta: RecordingMeta) async -> LoopOutcome {
        var index = 0
        var outcome = LoopOutcome(reason: .user, ticks: 0, missed: 0)
        var lastOnTrackS: Double?
        var lastTickMs: Double?
        while true {
            do {
                try await clock.sleep(untilMonotonic: meta.startedMono + Double(index) * tickS)
            } catch {
                return outcome  // cancelled by stop()
            }
            if Task.isCancelled { return outcome }
            let now = clock.monotonicNow()
            // The 5 hour rule is checked before the tick, so the tick due at 18,000 s is
            // never stored and a full recording keeps to the server's 3,600 samples.
            if now - meta.startedMono >= policy.params.maxRecordingS {
                outcome.missed += max(0, maxTicks - index)
                outcome.reason = .maxDuration
                return outcome
            }
            // Woken late (the app was suspended): take the newest due tick, count the rest
            // as missed, never catch up in a burst.
            let due = max(index, Int(((now - meta.startedMono) / tickS).rounded(.down)))
            outcome.missed += due - index
            index = due

            // A late tick can come just before this slot. Two ticks less than a second apart
            // may get the same whole-second offset, and the server refuses such a ride, so
            // this slot is missed. In whole milliseconds, as `RecordingAdapter` rounds them.
            let nowMs = (now * 1000).rounded()
            if let last = lastTickMs, nowMs - last < Self.minTickGapMs {
                outcome.missed += 1
                index += 1
                continue
            }

            let tick = await engine.makeTick(index: index, monoS: now, wallTime: clock.wallNow())
            do {
                try await store.append(tick, to: meta.id)
            } catch {
                outcome.reason = .storageError
                return outcome
            }
            outcome.ticks += 1
            lastTickMs = nowMs
            let elapsed = now - meta.startedMono
            if let fix = tick.fix, judge.isOnTrack(fix) { lastOnTrackS = elapsed }
            var next = status
            next.elapsedS = elapsed
            next.tickCount = outcome.ticks
            next.missedTicks = outcome.missed
            next.lastTick = tick
            next.lastOnTrackS = lastOnTrackS
            setStatus(next)

            if let reason = policy.endReason(elapsedS: elapsed, lastOnTrackS: lastOnTrackS, device: tick.device) {
                outcome.reason = reason
                return outcome
            }
            index += 1
        }
    }

    private func conclude(_ summary: RecordingSummary) -> RecordingSummary {
        var next = status
        next.phase = .finished(summary.reason)
        next.tickCount = summary.tickCount
        next.missedTicks = summary.missedTicks
        setStatus(next)
        lastSummary = summary
        run = nil
        return summary
    }

    private func setStatus(_ next: RecorderStatus) {
        status = next
        for continuation in observers.values { continuation.yield(next) }
    }

    private func removeObserver(_ key: UUID) {
        observers.removeValue(forKey: key)
    }
}
