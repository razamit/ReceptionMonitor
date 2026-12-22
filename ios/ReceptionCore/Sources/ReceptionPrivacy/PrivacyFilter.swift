import Foundation

/// The privacy filter of `schema/privacy/SPEC.md`, filter_version 1: a pure function from
/// a whole recording to station-to-station rides. No clock, no randomness, no I/O; ride
/// IDs and secrets are made by the caller. Any failure gives an `error` result with no
/// rides (F11).
public struct PrivacyFilter: Sendable {
    /// The filter version this code implements. A params file with another
    /// `filter_version` makes every run fail closed.
    public static let builtFilterVersion = 1

    public let geometry: TrackGeometry
    public let params: FilterParams

    public init(geometry: TrackGeometry, params: FilterParams) {
        self.geometry = geometry
        self.params = params
    }

    /// Runs the filter with a bundle that may be missing (F11: `bundle` error).
    public static func run(_ recording: FilterRecording, bundle: PhoneBundle?, params: FilterParams) -> FilterResult {
        guard let bundle, let geometry = try? TrackGeometry(bundle: bundle) else { return .failed(.bundle) }
        return PrivacyFilter(geometry: geometry, params: params).run(recording)
    }

    public func run(_ recording: FilterRecording) -> FilterResult {
        var spans: [ClosedRange<Int>] = []
        return run(recording, spans: &spans)
    }

    /// Runs the filter and gives, per ride, NI-4's span (SPEC.md section 5): from the
    /// first tick of the start station visit to the last tick of the end station visit,
    /// widened to the whole F7 stretch at either end where F7 applied. The spans do not
    /// change the result; only the property tests read them.
    func run(_ recording: FilterRecording, spans: inout [ClosedRange<Int>]) -> FilterResult {
        spans = []
        do {
            return try evaluate(recording, spans: &spans)
        } catch let error as FilterError {
            spans = []
            return .failed(error)
        } catch {
            spans = []
            return .failed(.computation)
        }
    }

    private func evaluate(_ recording: FilterRecording, spans: inout [ClosedRange<Int>]) throws -> FilterResult {
        let checked: CheckedRecording
        switch TickClassifier.check(recording, geometry: geometry, params: params,
                                    builtFilterVersion: Self.builtFilterVersion) {
        case let .success(value): checked = value
        case let .failure(error): return .failed(error)
        }
        let ticks = checked.ticks
        let classes = TickClassifier(params: params, geometry: geometry).classify(ticks)
        let runs = RunBuilder(params: params, geometry: geometry).runs(ticks: ticks, classes: classes)
        let legBuilder = LegBuilder(params: params, geometry: geometry)
        var legs: [Leg] = []
        for (i, run) in runs.enumerated() { legs += legBuilder.legs(run, index: i, ticks: ticks) }

        // F7, legs in time order, arrival before departure.
        let extender = UndergroundExtender(params: params, geometry: geometry)
        var ends: [Extension?] = Array(repeating: nil, count: legs.count)
        var starts: [Extension?] = Array(repeating: nil, count: legs.count)
        var floor: Int?
        for i in legs.indices where legs[i].outcome == .kept {
            let run = runs[legs[i].run]
            ends[i] = extender.extend(legs[i], run: run, end: .arrival, ticks: ticks, classes: classes, floor: nil)
            starts[i] = extender.extend(legs[i], run: run, end: .departure, ticks: ticks, classes: classes, floor: floor)
            if let e = ends[i] { floor = e.ticks[e.ticks.count - 1].tick }
        }

        // F8, F6, F9, F10.
        let placer = LegPlacer()
        let clipper = StationClipper(params: params, geometry: geometry)
        let writer = RideWriter(params: params, geometry: geometry)
        var rides: [FilteredRide] = []
        for i in legs.indices where legs[i].outcome == .kept {
            let placed = placer.place(legs[i], run: runs[legs[i].run], ticks: ticks, start: starts[i], end: ends[i])
            guard let clip = clipper.clip(placed, start: starts[i], end: ends[i]) else {
                legs[i].outcome = .oneStation
                continue
            }
            switch try writer.write(placed[clip.kept], from: clip.from, to: clip.to, ticks: ticks,
                                    wallMsAtT0: checked.wallMsAtT0) {
            case let .ride(ride):
                rides.append(ride)
                spans.append(span(placed, clip: clip, start: starts[i], end: ends[i]))
            case let .dropped(outcome): legs[i].outcome = outcome
            }
        }
        let reports = legs.indices.map { i in
            LegReport(firstTick: legs[i].firstTick, lastTick: legs[i].lastTick, outcome: legs[i].outcome,
                      f7End: ends[i].map { ExtensionReport(station: geometry.stations[$0.station].id, mode: $0.mode) },
                      f7Start: starts[i].map { ExtensionReport(station: geometry.stations[$0.station].id, mode: $0.mode) })
        }
        return FilterResult(status: .ok, error: nil, legs: reports, rides: rides)
    }

    /// NI-4's span for one ride: the placed ticks in S1 right up to `a`, and in Sn from
    /// `b` on, widened to the F7 stretches.
    private func span(_ placed: [PlacedTick], clip: StationClipper.Clip, start: Extension?, end: Extension?) -> ClosedRange<Int> {
        var byTick: [Int: PlacedTick] = [:]
        for p in placed { byTick[p.tick] = p }
        var lo = clip.aTick + 1
        while let p = byTick[lo - 1], geometry.station(at: p.pos) == clip.from { lo -= 1 }
        var hi = clip.bTick - 1
        while let p = byTick[hi + 1], geometry.station(at: p.pos) == clip.to { hi += 1 }
        if let start { lo = min(lo, start.stretch.lowerBound) }
        if let end { hi = max(hi, end.stretch.upperBound) }
        return lo...hi
    }
}
