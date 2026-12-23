import Foundation

/// The junction signs of SPEC.md section 3, "Progress P": +1 when the chainages of the two
/// lines of a junction rise the same way through it, -1 when they rise opposite ways.
/// They depend only on the bundle, so they are computed once, when it is loaded.
struct JunctionSigns: Sendable {
    /// How far to each side of the junction a line's direction is taken.
    static let wayM = 50.0

    private struct Crossing: Hashable {
        let fromLine: Int
        let fromM: Double
        let toLine: Int
        let toM: Double
    }

    private let signs: [Crossing: Double]

    init(lines: [TrackGeometry.Line], junctions: [TrackGeometry.Junction]) {
        var signs: [Crossing: Double] = [:]
        for j in junctions {
            let (kx, ky) = TrackGeometry.scales(lat: lines[j.a.line].point(at: j.a.m).lat)
            let way = { (p: TrackPos) -> (x: Double, y: Double) in
                let before = lines[p.line].point(at: p.m - Self.wayM)
                let after = lines[p.line].point(at: p.m + Self.wayM)
                return ((after.lon - before.lon) * kx, (after.lat - before.lat) * ky)
            }
            let a = way(j.a), b = way(j.b)
            // A dot product of exactly 0 counts as the same way.
            let sign = a.x * b.x + a.y * b.y >= 0 ? 1.0 : -1.0
            signs[Crossing(fromLine: j.a.line, fromM: j.a.m, toLine: j.b.line, toM: j.b.m)] = sign
            signs[Crossing(fromLine: j.b.line, fromM: j.b.m, toLine: j.a.line, toM: j.a.m)] = sign
        }
        self.signs = signs
    }

    /// The sign of the junction that joins the two positions, in either direction of
    /// travel; nil when no junction does.
    func sign(from a: TrackPos, to b: TrackPos) -> Double? {
        signs[Crossing(fromLine: a.line, fromM: a.m, toLine: b.line, toM: b.m)]
    }
}
