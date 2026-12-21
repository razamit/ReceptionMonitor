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
        do {
            return try evaluate(recording)
        } catch let error as FilterError {
            return .failed(error)
        } catch {
            return .failed(.computation)
        }
    }

    private func evaluate(_ recording: FilterRecording) throws -> FilterResult {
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
            case let .ride(ride): rides.append(ride)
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
}
