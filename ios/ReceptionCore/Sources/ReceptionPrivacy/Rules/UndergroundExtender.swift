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
    /// The whole no-fix stretch next to the outermost fix, ends included (NI-4's span).
    let stretch: ClosedRange<Int>
}

/// F7 underground station: extends a leg end through a tunnel to an underground station.
struct UndergroundExtender: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    enum End { case arrival, departure }

    /// - Parameter floor: for a departure, the last tick taken by the previous leg's
    ///   arrival extension; the stretch does not reach back to it.
    func extend(_ leg: Leg, run: Run, end: End, ticks: [Tick], classes: [TickClass], floor: Int?) -> Extension? {
        // Step 1: G is the leg's last moving fix (departure: first); the chain runs from G
        // outward over the leg's later (earlier) on fixes to the outermost fix F.
        guard let g = end == .arrival ? leg.moving.last : leg.moving.first,
              let groupDir = end == .arrival ? leg.arrivalGroupDir : leg.departureGroupDir
        else { return nil }
        let outward = end == .arrival ? leg.onFixes.filter { $0 > g } : leg.onFixes.filter { $0 < g }.reversed()
        let chain = [g] + outward
        guard stillMoving(chain, run: run) else { return nil }
        let anchor = run.fixes[chain[chain.count - 1]]
        guard let orientation = run.orientation[anchor.pos.line] else { return nil }
        let heading = end == .arrival ? orientation * groupDir : -(orientation * groupDir)
        guard heading != 0, let reach = reach(from: anchor.pos, heading: heading) else { return nil }

        // Step 3, stretch: the no-fix ticks next to the anchor.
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

        // Step 4, speed: the mean over the leg's last (first) moving fixes. Moving fixes all
        // have a speed of at least f4_min_speed_mps, so no missing speed enters it.
        let near = end == .arrival ? leg.moving.suffix(params.f7MeanSpeedFixes) : leg.moving.prefix(params.f7MeanSpeedFixes)
        let v = near.map { run.fixes[$0].fix.speedOrZero }.reduce(0, +) / Double(near.count)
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
        guard !out.isEmpty, let lo = stretch.first, let hi = stretch.last else { return nil }
        return Extension(station: reach.station, mode: mode, ticks: out, stretch: lo...hi)
    }

    /// F7 step 1: every on fix after G, going outward, moves at `f4_min_speed_mps` or more:
    /// its reported speed or, when that is missing, its P change from the fix before it in
    /// the chain divided by the seconds between them. A rider who stood on the platform or
    /// walked away fails this, so F7 does not extend a ride for a rider who left the train.
    private func stillMoving(_ chain: [Int], run: Run) -> Bool {
        for n in chain.indices.dropFirst() {
            let prev = run.fixes[chain[n - 1]], cur = run.fixes[chain[n]]
            let speed = cur.fix.speed ?? abs(cur.p - prev.p) / (abs(Double(cur.tMs - prev.tMs)) / 1000)
            if speed < params.f4MinSpeedMps { return false }
        }
        return true
    }

    /// The nearest underground station whose path from `pos`, leaving along its line in
    /// `heading`, is at most 20 km long with at most 3 km of open track, and where neither
    /// `pos` nor the path lies in a zone of another station (a train stops there, so the
    /// rider may have got off).
    private func reach(from pos: TrackPos, heading: Double) -> (station: Int, step: Step)? {
        var best: (station: Int, step: Step)?
        for (i, s) in geometry.stations.enumerated() where s.underground {
            for z in s.zones where !z.carried {
                guard let step = geometry.graph.path(from: pos, to: TrackPos(line: z.line, m: z.m), heading: heading),
                      step.length <= params.f7MaxTrackM
                else { continue }
                let tunnel = step.stretches.reduce(0) { $0 + geometry.tunnelLength(line: $1.line, from: $1.from, to: $1.to) }
                guard step.length - tunnel <= params.f7MaxOpenM,
                      !touchesOtherZone(pos, step: step, target: i)
                else { continue }
                if best == nil || step.length < best!.step.length { best = (i, step) }
            }
        }
        return best
    }

    /// True when `pos` or any stretch of the path lies in a zone (ends included, carried
    /// zones too) of a station other than `target`.
    private func touchesOtherZone(_ pos: TrackPos, step: Step, target: Int) -> Bool {
        for (i, s) in geometry.stations.enumerated() where i != target {
            for z in s.zones {
                if z.line == pos.line && z.from <= pos.m && pos.m <= z.to { return true }
                for r in step.stretches where r.line == z.line && min(r.from, r.to) <= z.to && max(r.from, r.to) >= z.from {
                    return true
                }
            }
        }
        return false
    }
}
