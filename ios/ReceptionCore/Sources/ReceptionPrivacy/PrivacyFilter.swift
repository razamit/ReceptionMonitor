import Foundation

/// The privacy filter of `schema/privacy/SPEC.md`, filter_version 1: a pure function from
/// a whole recording to station-to-station rides. No clock, no randomness, no I/O; ride
/// IDs and secrets are made by the caller. Any failure gives an `error` result with no
/// rides (F11).
public struct PrivacyFilter: Sendable {
    /// The filter version this code implements. A params file with another
    /// `filter_version` makes every run fail closed.
    public static let builtFilterVersion = 1

    /// The geometry with each `f6_same_place` group merged into one station: every rule and
    /// every station id in the output uses it.
    public let geometry: TrackGeometry
    public let params: FilterParams

    public init(geometry: TrackGeometry, params: FilterParams) {
        self.geometry = geometry.samePlace(params.f6SamePlace)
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

    /// Runs the filter and gives, per ride, NI-4's span (SPEC.md section 5, see `span`).
    /// The spans do not change the result; only the property tests read them.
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
        let classified = TickClassifier(params: params, geometry: geometry).classifyAll(ticks)
        let runs = try RunBuilder(params: params, geometry: geometry).runs(ticks: ticks, classes: classified.classes)
        let legBuilder = LegBuilder(params: params, geometry: geometry)
        var legs: [Leg] = []
        var groups: [[MovingGroup]] = []
        for (i, run) in runs.enumerated() {
            groups.append(legBuilder.groups(run))
            legs += legBuilder.legs(run, index: i, groups: groups[i], classified: classified)
        }

        // F7, legs in time order, arrival before departure. Where it applies, the leg's
        // range grows to F and the chain fixes join the leg (the departure's near station
        // check then sees the arrival chain too, as in the model).
        let extender = UndergroundExtender(params: params, geometry: geometry)
        var ends: [Extension?] = Array(repeating: nil, count: legs.count)
        var starts: [Extension?] = Array(repeating: nil, count: legs.count)
        var floor: Int?
        for i in legs.indices where legs[i].outcome == .kept {
            let run = runs[legs[i].run]
            ends[i] = extender.extend(legs[i], run: run, end: .arrival, classified: classified, floor: nil)
            if let e = ends[i] { absorb(e.chain, into: &legs[i], run: run, end: .arrival) }
            starts[i] = extender.extend(legs[i], run: run, end: .departure, classified: classified, floor: floor)
            if let s = starts[i] { absorb(s.chain, into: &legs[i], run: run, end: .departure) }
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
                spans.append(span(legs[i], run: runs[legs[i].run], groups: groups[legs[i].run],
                                  start: starts[i], end: ends[i]))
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

    /// F7 step 1: the chain fixes become on fixes of the leg, and its range ends (for a
    /// departure: starts) at F.
    private func absorb(_ chain: [Int], into leg: inout Leg, run: Run, end: UndergroundExtender.End) {
        let f = run.fixes[chain[chain.count - 1]].tick
        if end == .arrival { leg.lastTick = f } else { leg.firstTick = f }
        leg.onFixes = Array(Set(leg.onFixes).union(chain)).sorted()
    }

    /// NI-4's span for one ride (SPEC.md section 5, the model's `_cut_span`): the leg's
    /// range, widened over an F5 split at either end of its split range to the whole F4
    /// group on the other side, then back to the latest on fix of the run at or before
    /// that start which F8a places where the nearest track alone would (F8a's line memory
    /// starts there), then to the F7 stretches.
    private func span(_ leg: Leg, run: Run, groups: [MovingGroup], start: Extension?, end: Extension?) -> ClosedRange<Int> {
        var lo = leg.firstTick, hi = leg.lastTick
        let lastTick = { (g: MovingGroup) in run.fixes[g.fixes[g.fixes.count - 1]].tick }
        if let g = groups.last(where: { lastTick($0) < leg.splitFirstTick }) { lo = min(lo, run.fixes[g.fixes[0]].tick) }
        if let g = groups.first(where: { lastTick($0) > leg.splitLastTick }) { hi = max(hi, lastTick(g)) }
        if let f = run.fixes.last(where: { $0.tick <= lo && $0.pos == TrackPos(line: $0.nearest.line, m: $0.nearest.m) }) {
            lo = f.tick
        }
        if let start { lo = min(lo, start.stretch.lowerBound) }
        if let end { hi = max(hi, end.stretch.upperBound) }
        return lo...hi
    }
}
