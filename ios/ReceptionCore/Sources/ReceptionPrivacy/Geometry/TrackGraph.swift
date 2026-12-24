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
    /// Every line the step is on, in travel order, also one it has no length on (a fix
    /// exactly at a junction). Progress P needs them all, or it misses a crossing.
    let visits: [Stretch]
    /// The visits that have a length (F7 and F8).
    let stretches: [Stretch]
    /// For a path the sum from node to node, from its start. It can differ in the last bit
    /// from the sum of the stretches, and SPEC.md section 2 names this one.
    let length: Double

    init(visits: [Stretch], length: Double) {
        self.visits = visits
        stretches = visits.filter { $0.from != $0.to }
        self.length = length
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
            return Step(visits: [Stretch(line: a.line, from: a.m, to: b.m)], length: abs(b.m - a.m))
        }
        return path(from: a, to: b, heading: nil)
    }

    /// Shortest graph path from `a` to `b`. With `heading` (+1 or -1) the path must leave
    /// `a` along its line in that direction of chainage (F7 reach).
    ///
    /// Two paths of equal length: the one that goes over a junction first wins (SPEC.md,
    /// "Track graph"; two pairs of lines of the bundle are joined at two places). Lengths
    /// are added up from node to node from the start, which gives both paths the same
    /// double, the nearer node is settled first, and only a shorter path replaces one. A
    /// change to how the lengths are added must keep that, or count lengths within 0.001 m
    /// of each other as equal.
    func path(from a: TrackPos, to b: TrackPos, heading: Double?) -> Step? {
        var nodes = baseNodes
        func node(_ p: TrackPos) -> Int {
            if let i = nodes.firstIndex(of: p) { return i }
            nodes.append(p)
            return nodes.count - 1
        }
        let src = node(a), dst = node(b)
        if src == dst {
            // A path of no length does not leave `a` in any heading.
            return heading == nil ? Step(visits: [Stretch(line: a.line, from: a.m, to: b.m)], length: 0) : nil
        }
        let n = nodes.count
        var adj = [[(to: Int, w: Double)]](repeating: [], count: n)
        var byLine: [Int: [Int]] = [:]
        for i in 0..<n { byLine[nodes[i].line, default: []].append(i) }
        for (_, list) in byLine {
            let sorted = list.sorted { nodes[$0].m < nodes[$1].m }
            for (u, v) in zip(sorted, sorted.dropFirst()) {
                let w = nodes[v].m - nodes[u].m
                adj[u].append((v, w))
                adj[v].append((u, w))
            }
        }
        for (u, v) in junctionEdges {
            adj[u].append((v, 0))
            adj[v].append((u, 0))
        }
        if let heading {
            adj[src].removeAll { nodes[$0.to].line != a.line || (nodes[$0.to].m > a.m ? 1 : -1) != heading }
        }
        var dist = [Double](repeating: .infinity, count: n)
        var prev = [Int](repeating: -1, count: n)
        var done = [Bool](repeating: false, count: n)
        dist[src] = 0
        // Settled in order of distance, then line, then chainage, as in the model.
        let before = { (i: Int, j: Int) in
            (dist[i], nodes[i].line, nodes[i].m) < (dist[j], nodes[j].line, nodes[j].m)
        }
        while let u = (0..<n).filter({ !done[$0] && dist[$0] < .infinity }).min(by: before), u != dst {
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
        var visits: [Stretch] = []
        for p in chain.reversed().map({ nodes[$0] }) {
            if let last = visits.last, last.line == p.line {
                visits[visits.count - 1] = Stretch(line: p.line, from: last.from, to: p.m)
            } else {
                visits.append(Stretch(line: p.line, from: p.m, to: p.m))
            }
        }
        return Step(visits: visits, length: dist[dst])
    }
}
