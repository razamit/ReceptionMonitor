import Foundation
import ReceptionModel

/// F9 output of one kept leg and the F10 minimum.
struct RideWriter: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    enum Written {
        case ride(FilteredRide)
        case dropped(LegOutcome)
    }

    func write(_ kept: ArraySlice<PlacedTick>, from: Int, to: Int, ticks: [Tick], wallMsAtT0: Double) throws -> Written {
        guard let first = kept.first, let last = kept.last else { throw FilterError.computation }
        // F10. A leg over the upload limit is `too_long` whatever its length, as in the model.
        if kept.count > params.f10MaxTicks { return .dropped(.tooLong) }
        if kept.count < params.f10MinTicks { return .dropped(.tooShort) }
        guard let span = geometry.graph.step(from: first.pos, to: last.pos) else { throw FilterError.computation }
        if span.length < params.f10MinLengthM { return .dropped(.tooShort) }

        let t0 = ticks[first.tick].tMs
        let samples = kept.map { p -> FilteredSample in
            let pt = geometry.point(p.pos)
            let gps = p.source == .gps ? p.fix : nil
            return FilteredSample(
                tick: p.tick,
                tOffsetS: Int((ticks[p.tick].tMs - t0) / 1000),
                lat: round(pt.lat, params.f9CoordDecimals),
                lon: round(pt.lon, params.f9CoordDecimals),
                locSource: p.source,
                line: geometry.lines[p.pos.line].id,
                m: round(p.pos.m, 2),
                accuracyM: gps?.fix.accM,
                speedMps: gps?.fix.speed
            )
        }
        let lateral = kept.compactMap { $0.source == .gps ? $0.fix?.nearest.d : nil }.sorted()
        let hour: String
        do {
            hour = try IsraelHour.string(containing: Date(timeIntervalSince1970: (wallMsAtT0 + Double(t0)) / 1000))
        } catch {
            throw FilterError.startedHour
        }
        return .ride(FilteredRide(
            fromStation: geometry.stations[from].id,
            toStation: geometry.stations[to].id,
            startedHour: hour,
            durationS: samples[samples.count - 1].tOffsetS,
            sampleCount: samples.count,
            lateralP50M: rank(lateral, 50),
            lateralP90M: rank(lateral, 90),
            samples: samples
        ))
    }

    /// Nearest-rank percentile: the value at sorted position ceil(p/100 * n), from 1.
    private func rank(_ sorted: [Double], _ p: Double) -> Double? {
        guard !sorted.isEmpty else { return nil }
        let k = Int((p / 100 * Double(sorted.count)).rounded(.up))
        return round(sorted[min(max(k, 1), sorted.count) - 1], params.f9LateralDecimals)
    }

    private func round(_ x: Double, _ decimals: Int) -> Double {
        let f = pow(10, Double(decimals))
        return (x * f).rounded() / f
    }
}
