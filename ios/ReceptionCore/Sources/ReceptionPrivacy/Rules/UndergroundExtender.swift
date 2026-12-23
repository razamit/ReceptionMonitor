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
    /// Step 1's chain, outward from G to F (indices into the run's fixes). When F7
    /// applies these are on fixes of the leg, and its range ends (starts) at F.
    let chain: [Int]
}

/// F7 underground station: extends a leg end through a tunnel to an underground station.
struct UndergroundExtender: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    enum End { case arrival, departure }

    /// - Parameter floor: for a departure, the last tick taken by the previous leg's
    ///   arrival extension; the stretch does not reach back to it.
    func extend(_ leg: Leg, run: Run, end: End, classified: ClassifiedTicks, floor: Int?) -> Extension? {
        let ticks = classified.ticks, usable = classified.usable
        // Step 1: only the last (first) train stretch of its split range. G is the leg's
        // last moving fix (departure: first); the chain runs from G outward over the run's
        // later (earlier) on fixes inside the split range to the outermost fix F.
        guard end == .arrival ? leg.outerLast : leg.outerFirst,
              let g = end == .arrival ? leg.moving.last : leg.moving.first,
              let groupDir = end == .arrival ? leg.arrivalGroupDir : leg.departureGroupDir
        else { return nil }
        let outward: [Int] = end == .arrival
            ? run.fixes.indices.filter { $0 > g && run.fixes[$0].tick <= leg.splitLastTick }
            : run.fixes.indices.filter { $0 < g && run.fixes[$0].tick >= leg.splitFirstTick }.reversed()
        let chain = [g] + outward
        guard stillMoving(chain, run: run, classes: classified.classes) else { return nil }
        let anchor = run.fixes[chain[chain.count - 1]]
        // The orientation of F, not of G: the chain can go over a junction.
        let forward = anchor.progress.orientation * groupDir
        let heading = end == .arrival ? forward : -forward
        guard heading != 0, let reach = reach(from: anchor.pos, heading: heading) else { return nil }
        // Step 2, station before the target: a fix of the leg or of the chain in a zone of
        // a station near the target stops F7 (no other target is tried).
        let nearTarget = geometry.nearStations(to: reach.station, maxTrackM: params.f7MaxTrackM,
                                               maxOpenM: params.f7MaxOpenM)
        if !nearTarget.isEmpty, (leg.onFixes + chain).contains(where: { k in
            geometry.station(at: run.fixes[k].pos).map(nearTarget.contains) ?? false
        }) { return nil }

        // Step 3, stretch: the ticks next to the anchor without a fix F1 accepts. Any usable
        // fix ends it, whatever its F2 class (the rider is seen again).
        var stretch: [Int] = []
        if end == .arrival {
            var i = anchor.tick + 1
            while i < ticks.count, !usable[i] { stretch.append(i); i += 1 }
        } else {
            var i = anchor.tick - 1
            while i >= 0, !usable[i], floor.map({ i > $0 }) ?? true { stretch.append(i); i -= 1 }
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
            let s = Self.profileM(tau: t, dist: dist, speed: speed, brake: a, duration: profileD)
            out.append((i, reach.step.position(at: s, start: anchor.pos)))
        }
        guard !out.isEmpty, let lo = stretch.first, let hi = stretch.last else { return nil }
        return Extension(station: reach.station, mode: mode, ticks: out, stretch: lo...hi, chain: chain)
    }

    /// F7 step 6: metres from F along the path, `tau` seconds from F (always positive, also
    /// for a departure): cruise at `speed`, then from `speed / brake` seconds before the end
    /// brake to a stop at the station. The part is chosen by the time left. The brake part is
    /// never above the cruise part, so the lesser of the two would be braking everywhere. On
    /// a run shorter than the braking distance the train stands at F first: the 0.
    static func profileM(tau: Double, dist: Double, speed: Double, brake: Double, duration: Double) -> Double {
        let left = duration - tau
        return left > speed / brake ? speed * tau : max(0, dist - (brake / 2) * (left * left))
    }

    /// F7 step 1: every on fix after G, going outward, comes at most `f4_max_fix_gap_s`
    /// after the chain fix before it, with no off fix between the two, and moves at
    /// `f4_min_speed_mps` or more: its reported speed or, when that is missing, its P
    /// change from the fix before it in the chain divided by the seconds between them. A
    /// rider who stood on the platform or walked away fails this, so F7 does not extend a
    /// ride for a rider who left the train; nor does a fix after a long gap.
    private func stillMoving(_ chain: [Int], run: Run, classes: [TickClass]) -> Bool {
        for n in chain.indices.dropFirst() {
            let prev = run.fixes[chain[n - 1]], cur = run.fixes[chain[n]]
            let seconds = abs(Double(cur.tMs - prev.tMs)) / 1000
            if seconds > params.f4MaxFixGapS { return false }
            let lo = min(prev.tick, cur.tick), hi = max(prev.tick, cur.tick)
            if lo + 1 < hi, classes[(lo + 1)..<hi].contains(.off) { return false }
            let speed = cur.fix.speed ?? abs(cur.p - prev.p) / seconds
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
            for z in s.zones {
                guard let step = geometry.graph.path(from: pos, to: TrackPos(line: z.line, m: z.m), heading: heading),
                      step.length <= params.f7MaxTrackM
                else { continue }
                guard geometry.withinReach(step, maxTrackM: params.f7MaxTrackM, maxOpenM: params.f7MaxOpenM),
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
