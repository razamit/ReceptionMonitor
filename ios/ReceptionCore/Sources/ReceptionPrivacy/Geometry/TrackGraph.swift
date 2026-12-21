import Foundation

/// A straight piece of travel along one line, in travel order.
struct Stretch: Sendable, Equatable {
    let line: Int
    let from: Double
    let to: Double

    var length: Double { abs(to - from) }
    /// +1 when chainage rises, else -1.
    var dir: Double { to > from ? 1 : -1 }
}

/// A step between two positions (SPEC.md section 2, "Track graph").
struct Step: Sendable, Equatable {
    let stretches: [Stretch]
    let length: Double

    init(stretches: [Stretch]) {
        self.stretches = stretches
        length = stretches.reduce(0) { $0 + $1.length }
    }

    /// The position at `distance` metres along the step (clamped to its ends).
    func position(at distance: Double, start: TrackPos) -> TrackPos {
        guard !stretches.isEmpty else { return start }
        var left = max(0, distance)
        for s in stretches {
            if left <= s.length { return TrackPos(line: s.line, m: s.from + s.dir * left) }
            left -= s.length
        }
        let last = stretches[stretches.count - 1]
        return TrackPos(line: last.line, m: last.to)
    }
}

/// Nodes are line ends and junction points; consecutive nodes on a line are joined by an
/// edge of their chainage difference, each junction by an edge of length 0. Queries add
/// their two positions as nodes and run Dijkstra.
struct TrackGraph: Sendable {
    private let baseNodes: [TrackPos]
    private let junctionEdges: [(Int, Int)]

    init(lineEnds: [(Double, Double)], junctions: [(TrackPos, TrackPos)]) {
        var nodes: [TrackPos] = []
        var index: [String: Int] = [:]
        func node(_ p: TrackPos) -> Int {
            let key = "\(p.line):\(p.m)"
            if let i = index[key] { return i }
            nodes.append(p)
            index[key] = nodes.count - 1
            return nodes.count - 1
        }
        for (line, ends) in lineEnds.enumerated() {
            _ = node(TrackPos(line: line, m: ends.0))
            _ = node(TrackPos(line: line, m: ends.1))
        }
        var edges: [(Int, Int)] = []
        for (a, b) in junctions { edges.append((node(a), node(b))) }
        baseNodes = nodes
        junctionEdges = edges
    }

    /// Same line: the straight stretch. Different lines: the shortest graph path.
    func step(from a: TrackPos, to b: TrackPos) -> Step? {
        if a.line == b.line {
            return Step(stretches: a.m == b.m ? [] : [Stretch(line: a.line, from: a.m, to: b.m)])
        }
        return path(from: a, to: b, heading: nil)
    }

    /// Shortest graph path from `a` to `b`. With `heading` (+1 or -1) the path must leave
    /// `a` along its line in that direction of chainage (F7 reach).
    func path(from a: TrackPos, to b: TrackPos, heading: Double?) -> Step? {
        var nodes = baseNodes
        let src = nodes.count
        nodes.append(a)
        let dst = nodes.count
        nodes.append(b)
        let n = nodes.count
        var adj = [[(to: Int, w: Double)]](repeating: [], count: n)
        var byLine: [Int: [Int]] = [:]
        for i in 0..<n { byLine[nodes[i].line, default: []].append(i) }
        for (_, list) in byLine {
            let sorted = list.sorted { nodes[$0].m != nodes[$1].m ? nodes[$0].m < nodes[$1].m : $0 < $1 }
            guard sorted.count >= 2 else { continue }
            for k in 0..<(sorted.count - 1) {
                let u = sorted[k], v = sorted[k + 1]
                let w = nodes[v].m - nodes[u].m
                if let heading {
                    // u is before v in chainage order: src may only leave towards its heading.
                    if u == src && heading < 0 { continue }
                    if v == src && heading > 0 { continue }
                }
                adj[u].append((v, w))
                adj[v].append((u, w))
            }
        }
        for (u, v) in junctionEdges {
            adj[u].append((v, 0))
            adj[v].append((u, 0))
        }
        var dist = [Double](repeating: .infinity, count: n)
        var prev = [Int](repeating: -1, count: n)
        var done = [Bool](repeating: false, count: n)
        dist[src] = 0
        while true {
            var u = -1
            for i in 0..<n where !done[i] && dist[i] < .infinity {
                if u < 0 || dist[i] < dist[u] { u = i }
            }
            if u < 0 || u == dst { break }
            done[u] = true
            for e in adj[u] where !done[e.to] {
                let alt = dist[u] + e.w
                if alt < dist[e.to] {
                    dist[e.to] = alt
                    prev[e.to] = u
                }
            }
        }
        guard dist[dst] < .infinity else { return nil }
        var chain = [dst]
        while chain[chain.count - 1] != src { chain.append(prev[chain[chain.count - 1]]) }
        chain.reverse()
        var stretches: [Stretch] = []
        for k in 0..<(chain.count - 1) {
            let p = nodes[chain[k]], q = nodes[chain[k + 1]]
            guard p.line == q.line, p.m != q.m else { continue }
            if let last = stretches.last, last.line == p.line, last.to == p.m, (q.m > p.m) == (last.to > last.from) {
                stretches[stretches.count - 1] = Stretch(line: p.line, from: last.from, to: q.m)
            } else {
                stretches.append(Stretch(line: p.line, from: p.m, to: q.m))
            }
        }
        return Step(stretches: stretches)
    }
}
