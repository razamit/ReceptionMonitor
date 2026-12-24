import Foundation

/// Progress P and the orientation `o` at an on fix (SPEC.md section 3, "Progress P"):
/// `o` is +1 where rising chainage counts as forward, -1 where it counts as back.
struct Progress: Sendable, Equatable {
    let p: Double
    let orientation: Double

    /// The first on fix of a run.
    static let start = Progress(p: 0, orientation: 1)
}

/// Carries P and the orientation over a step. Nothing else is remembered, so the direction
/// of a line never depends on what the recording holds before.
struct ProgressCounter: Sendable {
    let params: FilterParams
    let geometry: TrackGeometry

    /// - Parameter seconds: the time between the two on fixes of the step.
    func advance(_ from: Progress, over step: Step, seconds: Double) throws -> Progress {
        var p = from.p, o = from.orientation
        var before: Stretch?
        for visit in step.visits {
            if let before { o *= try crossingSign(from: before, to: visit, seconds: seconds) }
            p += o * (visit.to - visit.from)
            before = visit
        }
        return Progress(p: p, orientation: o)
    }

    /// What the orientation is multiplied by where the step leaves `a` over a junction and
    /// goes on along `b`: the junction's sign, or the opposite at a turn-off over a track
    /// that the bundle lacks. All positions are on the lines, not those of the fixes.
    private func crossingSign(from a: Stretch, to b: Stretch, seconds: Double) throws -> Double {
        guard let sign = geometry.junctionSigns.sign(from: TrackPos(line: a.line, m: a.to), to: TrackPos(line: b.line, m: b.from))
        else { throw FilterError.computation }
        // Both ends on the side where the two lines run together, which a train that goes
        // on over the junction never has (0 at an end that lies at the junction).
        guard Self.sign(a.from - a.to) * Self.sign(b.to - b.from) == sign else { return sign }
        // The lines are apart at both ends, and a train can have made it in the time.
        let start = geometry.point(TrackPos(line: a.line, m: a.from))
        let end = geometry.point(TrackPos(line: b.line, m: b.to))
        guard geometry.distance(lat: start.lat, lon: start.lon, line: b.line).d > params.f2CorridorM,
              geometry.distance(lat: end.lat, lon: end.lon, line: a.line).d > params.f2CorridorM,
              TrackGeometry.distance(start, end) <= params.f7MaxFitSpeedMps * seconds
        else { return sign }
        return -sign
    }

    private static func sign(_ x: Double) -> Double {
        x > 0 ? 1 : (x < 0 ? -1 : 0)
    }
}
