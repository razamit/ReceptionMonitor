import Foundation

/// How F7 applied at a leg end.
public enum ExtensionMode: String, Sendable, Equatable, Codable {
    case profile
    case fit
}

/// F7 at one end of a leg: the underground station and the extension ticks with their
/// profile positions, in tick order.
struct Extension: Sendable {
    let station: Int
    let mode: ExtensionMode
    let ticks: [(tick: Int, pos: TrackPos)]
}

/// F7 underground station: extends a leg end through a tunnel to an underground station.
struct UndergroundExtender: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    enum End { case arrival, departure }

    /// - Parameter floor: for a departure, the last tick taken by the previous leg's
    ///   arrival extension; the stretch does not reach back to it.
    func extend(_ leg: Leg, run: Run, end: End, ticks: [Tick], classes: [TickClass], floor: Int?) -> Extension? {
        guard let anchorIndex = end == .arrival ? leg.onFixes.last : leg.onFixes.first else { return nil }
        let anchor = run.fixes[anchorIndex]
        guard let orientation = run.orientation[anchor.pos.line] else { return nil }
        let heading = end == .arrival ? orientation * leg.lastGroupDir : -(orientation * leg.firstGroupDir)
        guard heading != 0, let reach = reach(from: anchor.pos, heading: heading) else { return nil }

        // Stretch: the no-fix ticks next to the anchor.
        var stretch: [Int] = []
        if end == .arrival {
            var i = anchor.tick + 1
            while i < ticks.count, classes[i] == .noFix { stretch.append(i); i += 1 }
        } else {
            var i = anchor.tick - 1
            while i >= 0, classes[i] == .noFix, floor.map({ i > $0 }) ?? true { stretch.append(i); i -= 1 }
            stretch.reverse()
        }
        let tau = { (i: Int) in abs(Double(ticks[i].tMs - anchor.tMs)) / 1000 }
        let outer = end == .arrival ? stretch.last : stretch.first
        let bigT = outer.map(tau) ?? 0

        let nearOn = end == .arrival ? leg.onFixes.suffix(params.f7MeanSpeedFixes) : leg.onFixes.prefix(params.f7MeanSpeedFixes)
        let v = nearOn.map { run.fixes[$0].fix.speedOrZero }.reduce(0, +) / Double(nearOn.count)
        let a = params.f7BrakeMps2
        let dist = reach.step.length
        let duration = v > 0 ? dist / v + v / (2 * a) : Double.infinity

        var speed = v, profileD = duration, mode = ExtensionMode.profile
        if duration <= params.f7MaxExtensionS && bigT >= duration {
            // Profile as measured.
        } else if bigT < duration {
            let disc = bigT * bigT - 2 * dist / a
            guard disc >= 0 else { return nil }
            let fitted = a * (bigT - disc.squareRoot())
            guard fitted > 0, fitted <= params.f7MaxFitSpeedMps, bigT <= params.f7MaxExtensionS else { return nil }
            speed = fitted
            profileD = bigT
            mode = .fit
        } else {
            return nil
        }
        var out: [(tick: Int, pos: TrackPos)] = []
        for i in stretch {
            let t = tau(i)
            guard t <= profileD else { continue }
            let rest = profileD - t
            let s = min(max(min(speed * t, dist - (a / 2) * rest * rest), 0), dist)
            out.append((i, reach.step.position(at: s, start: anchor.pos)))
        }
        guard !out.isEmpty else { return nil }
        return Extension(station: reach.station, mode: mode, ticks: out)
    }

    /// The nearest underground station whose path from `pos`, leaving along its line in
    /// `heading`, is at most 20 km long with at most 3 km of open track.
    private func reach(from pos: TrackPos, heading: Double) -> (station: Int, step: Step)? {
        var best: (station: Int, step: Step)?
        for (i, s) in geometry.stations.enumerated() where s.underground {
            for z in s.zones where !z.carried {
                guard let step = geometry.graph.path(from: pos, to: TrackPos(line: z.line, m: z.m), heading: heading),
                      step.length <= params.f7MaxTrackM
                else { continue }
                let tunnel = step.stretches.reduce(0) { $0 + geometry.tunnelLength(line: $1.line, from: $1.from, to: $1.to) }
                guard step.length - tunnel <= params.f7MaxOpenM else { continue }
                if best == nil || step.length < best!.step.length { best = (i, step) }
            }
        }
        return best
    }
}
