import Foundation

/// A point on a centerline: line index (bundle order) and chainage in metres.
struct TrackPos: Sendable, Equatable {
    let line: Int
    let m: Double
}

/// Distance of a point to one line: the nearest segment's `d` and the chainage there.
struct LineDistance: Sendable, Equatable {
    let line: Int
    let d: Double
    let m: Double
}

/// The geometry bundle in the form the rules use, with the distance formula of SPEC.md
/// section 2 (a plane tangent at each segment's middle latitude, WGS84 radii there).
public struct TrackGeometry: Sendable {
    public enum Failure: Error, Equatable {
        case bundleMissing
        case badBundle(String)
    }

    struct Segment: Sendable {
        let lonA: Double
        let latA: Double
        let lonB: Double
        let latB: Double
        let mA: Double
        let mB: Double
        let kx: Double
        let ky: Double
        let bx: Double
        let by: Double
        let len2: Double
    }

    struct Line: Sendable {
        let id: String
        let segments: [Segment]
        let tunnels: [(from: Double, to: Double)]
        let startM: Double
        let endM: Double

        /// The point at chainage `m`: on the lowest segment with `m_k <= m <= m_(k+1)`. A
        /// chainage outside the line gives the line's end (four junctions of the bundle lie
        /// up to 0.4 m past the last vertex, and F8 or F7 can place a tick there).
        func point(at m: Double) -> (lat: Double, lon: Double) {
            var chosen = m <= segments[0].mA ? segments[0] : segments[segments.count - 1]
            for s in segments where s.mA <= m && m <= s.mB {
                chosen = s
                break
            }
            let span = chosen.mB - chosen.mA
            let t = span > 0 ? min(1, max(0, (m - chosen.mA) / span)) : 0
            return (chosen.latA + t * (chosen.latB - chosen.latA), chosen.lonA + t * (chosen.lonB - chosen.lonA))
        }
    }

    struct Zone: Sendable {
        let line: Int
        let m: Double
        let from: Double
        let to: Double
    }

    struct Station: Sendable {
        let id: String
        let underground: Bool
        let zones: [Zone]
    }

    struct Junction: Sendable {
        let a: TrackPos
        let b: TrackPos
    }

    public let geomVersion: String
    let lines: [Line]
    let stations: [Station]
    let junctions: [Junction]
    let graph: TrackGraph
    /// How the chainages of two lines run through each junction (Progress P).
    let junctionSigns: JunctionSigns
    /// F7's near stations per target (see `nearStations(to:maxTrackM:maxOpenM:)`).
    let nearCache = NearStationCache()

    public init(bundle: PhoneBundle) throws {
        geomVersion = bundle.geom_version
        var index: [String: Int] = [:]
        var lines: [Line] = []
        for (i, raw) in bundle.lines.enumerated() {
            guard index[raw.id] == nil, raw.v.count >= 2, raw.v.allSatisfy({ $0.count == 3 && $0.allSatisfy(\.isFinite) })
            else { throw Failure.badBundle("line \(raw.id)") }
            index[raw.id] = i
            var segs: [Segment] = []
            for k in 0..<(raw.v.count - 1) {
                let a = raw.v[k], b = raw.v[k + 1]
                guard b[2] >= a[2] else { throw Failure.badBundle("chainage \(raw.id)") }
                segs.append(Self.segment(lonA: a[0], latA: a[1], mA: a[2], lonB: b[0], latB: b[1], mB: b[2]))
            }
            let tunnels = try (raw.tunnels_m ?? []).map { r -> (from: Double, to: Double) in
                guard r.count == 2, r[0] <= r[1] else { throw Failure.badBundle("tunnel \(raw.id)") }
                return (r[0], r[1])
            }
            lines.append(Line(id: raw.id, segments: segs, tunnels: tunnels, startM: raw.v[0][2], endM: raw.v[raw.v.count - 1][2]))
        }
        let stations = try bundle.stations.map { s -> Station in
            let zones = try s.on.map { on -> Zone in
                guard let line = index[on.line], on.zone_m.count == 2, on.zone_m[0] <= on.zone_m[1]
                else { throw Failure.badBundle("station \(s.id)") }
                return Zone(line: line, m: on.m, from: on.zone_m[0], to: on.zone_m[1])
            }
            return Station(id: s.id, underground: s.underground, zones: zones)
        }
        let junctions = try bundle.junctions.map { j -> Junction in
            guard let a = index[j.a], let b = index[j.b] else { throw Failure.badBundle("junction \(j.a) \(j.b)") }
            return Junction(a: TrackPos(line: a, m: j.a_m), b: TrackPos(line: b, m: j.b_m))
        }
        self.lines = lines
        self.stations = stations
        self.junctions = junctions
        graph = TrackGraph(lineEnds: lines.map { ($0.startM, $0.endM) }, junctions: junctions.map { ($0.a, $0.b) })
        junctionSigns = JunctionSigns(lines: lines, junctions: junctions)
    }

    /// The parts as they are, for a view with other stations (`samePlace`). The view gets
    /// a near station cache of its own: the cache is keyed by station index.
    init(geomVersion: String, lines: [Line], stations: [Station], junctions: [Junction], graph: TrackGraph,
         junctionSigns: JunctionSigns) {
        self.geomVersion = geomVersion
        self.lines = lines
        self.stations = stations
        self.junctions = junctions
        self.graph = graph
        self.junctionSigns = junctionSigns
    }

    /// Metres per degree of longitude (kx) and of latitude (ky) at a latitude.
    static func scales(lat: Double) -> (kx: Double, ky: Double) {
        let a = 6378137.0, e2 = 0.00669437999014
        // Degrees to radians as one multiplication by pi / 180, so the last bit agrees with
        // the reference model (ties at a vertex are decided by it).
        let phi0 = lat * (Double.pi / 180)
        // pow(sin, 2) rather than sin * sin: the model squares with pow, and the two can
        // differ in the last bit.
        let w = 1 - e2 * pow(sin(phi0), 2)
        let ky = a * (1 - e2) / pow(w, 1.5) * Double.pi / 180
        let kx = a / w.squareRoot() * cos(phi0) * Double.pi / 180
        return (kx, ky)
    }

    static func segment(lonA: Double, latA: Double, mA: Double, lonB: Double, latB: Double, mB: Double) -> Segment {
        let (kx, ky) = scales(lat: (latA + latB) / 2)
        let bx = (lonB - lonA) * kx, by = (latB - latA) * ky
        return Segment(lonA: lonA, latA: latA, lonB: lonB, latB: latB, mA: mA, mB: mB,
                       kx: kx, ky: ky, bx: bx, by: by, len2: bx * bx + by * by)
    }

    /// Distance from a point to one segment and the chainage of the foot point.
    static func distance(lat: Double, lon: Double, to s: Segment) -> (d: Double, m: Double) {
        let x = (lon - s.lonA) * s.kx, y = (lat - s.latA) * s.ky
        var t = 0.0
        if s.len2 > 0 { t = min(1, max(0, (x * s.bx + y * s.by) / s.len2)) }
        let dx = x - t * s.bx, dy = y - t * s.by
        return ((dx * dx + dy * dy).squareRoot(), s.mA + t * (s.mB - s.mA))
    }

    /// Distance to a line: the smallest over its segments, the lower index on a tie.
    func distance(lat: Double, lon: Double, line: Int) -> LineDistance {
        var best = Double.infinity, bestM = 0.0
        for s in lines[line].segments {
            let r = Self.distance(lat: lat, lon: lon, to: s)
            if r.d < best { best = r.d; bestM = r.m }
        }
        return LineDistance(line: line, d: best, m: bestM)
    }

    /// Nearest track: the smallest line distance, the earlier line on a tie.
    func nearest(lat: Double, lon: Double) -> LineDistance {
        var best = distance(lat: lat, lon: lon, line: 0)
        for line in 1..<lines.count {
            let r = distance(lat: lat, lon: lon, line: line)
            if r.d < best.d { best = r }
        }
        return best
    }

    /// Coordinates of a position. A position past an end of its line keeps its `m`; only
    /// its point is the line's end (`Line.point`).
    func point(_ p: TrackPos) -> (lat: Double, lon: Double) {
        lines[p.line].point(at: p.m)
    }

    /// Straight distance in metres between two points, by the formula of SPEC.md section 2
    /// at their middle latitude.
    static func distance(_ p: (lat: Double, lon: Double), _ q: (lat: Double, lon: Double)) -> Double {
        let (kx, ky) = scales(lat: (p.lat + q.lat) / 2)
        let dx = (q.lon - p.lon) * kx, dy = (q.lat - p.lat) * ky
        return (dx * dx + dy * dy).squareRoot()
    }

    /// Between two chainages of `line`, the length inside each of its tunnel ranges, in
    /// bundle order; ranges outside are left out.
    func tunnelLengths(line: Int, from: Double, to: Double) -> [Double] {
        let lo = min(from, to), hi = max(from, to)
        return lines[line].tunnels.compactMap { r in
            let a = max(lo, r.from), b = min(hi, r.to)
            return b > a ? b - a : nil
        }
    }

    /// F2 rule 1: inside a tunnel range and more than `portalM` from each portal. A
    /// portal is a range end more than 1 m from both ends of the line.
    func isDeepInTunnel(_ p: TrackPos, portalM: Double) -> Bool {
        let line = lines[p.line]
        for r in line.tunnels where r.from <= p.m && p.m <= r.to {
            var deep = true
            for end in [r.from, r.to] where abs(end - line.startM) > 1 && abs(end - line.endM) > 1 {
                if abs(p.m - end) <= portalM { deep = false }
            }
            if deep { return true }
        }
        return false
    }

    /// Station of a position (F6): in one of its zones, ends included. In two zones (a
    /// clipped meeting point) the station whose `m` is nearer wins, then bundle order.
    func station(at p: TrackPos) -> Int? {
        var best: Int?
        var bestGap = Double.infinity
        for (i, s) in stations.enumerated() {
            for z in s.zones where z.line == p.line && z.from <= p.m && p.m <= z.to {
                let gap = abs(p.m - z.m)
                if gap < bestGap { best = i; bestGap = gap }
            }
        }
        return best
    }

    /// Track distance from a position to a station's nearest zone end (0 inside a zone).
    func distance(from p: TrackPos, toStation station: Int) -> Double {
        var best = Double.infinity
        for z in stations[station].zones {
            if z.line == p.line && z.from <= p.m && p.m <= z.to { return 0 }
            for end in [z.from, z.to] {
                if let step = graph.step(from: p, to: TrackPos(line: z.line, m: end)) {
                    best = min(best, step.length)
                }
            }
        }
        return best
    }
}
