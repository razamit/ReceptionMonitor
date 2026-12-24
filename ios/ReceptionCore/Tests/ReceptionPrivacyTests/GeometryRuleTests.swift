import Foundation
import Testing
@testable import ReceptionPrivacy

/// Geometry decisions that no stored case covers: what a "same place" group does on a
/// bundle unlike today's, and a path with a heading from a position at a junction.
@Suite struct GeometryRuleTests {
    /// Line `k` runs 0 to 2,000 m; line `l` starts at its 1,000 m and runs back beside it.
    static func geometry(stations: String, tunnelsK: String = "[]", tunnelsL: String = "[]") throws -> TrackGeometry {
        try TrackGeometry(bundle: PhoneBundle.decode(Data("""
        {"format": 1, "geom_version": "test",
         "lines": [{"id": "k", "length_m": 2000, "tunnels_m": \(tunnelsK), "v": [[0, 0, 0], [0.018, 0, 2000]]},
                   {"id": "l", "length_m": 1000, "tunnels_m": \(tunnelsL), "v": [[0.009, 0, 0], [0, 0.001, 1000]]}],
         "stations": [\(stations)],
         "junctions": [{"a": "k", "a_m": 1000, "b": "l", "b_m": 0}]}
        """.utf8)))
    }

    static func station(_ id: String, _ line: String, _ m: Int, underground: Bool = false) -> String {
        """
        {"id": "\(id)", "underground": \(underground),
         "on": [{"line": "\(line)", "m": \(m), "zone_m": [\(m - 50), \(m + 50)]}]}
        """
    }

    @Test func samePlaceMergesAGroup() throws {
        let g = try Self.geometry(stations: [
            Self.station("first", "k", 100), Self.station("late", "l", 500, underground: true),
            Self.station("between", "k", 700), Self.station("early", "k", 1500),
        ].joined(separator: ","))
        // The id is the first listed one the bundle has, the place that of the earliest member.
        let merged = g.samePlace([["absent", "early", "late"]])
        #expect(merged.stations.map(\.id) == ["first", "early", "between"])
        #expect(merged.stations[1].underground)
        #expect(merged.stations[1].zones.map(\.m) == [500, 1500])
        #expect(merged.station(at: TrackPos(line: 1, m: 510)) == 1)
        #expect(merged.station(at: TrackPos(line: 0, m: 1510)) == 1)
        // The near stations are kept by index, so the merged view must not share them.
        #expect(merged.nearCache !== g.nearCache)
        // Nothing to merge, and a second merge, change nothing.
        #expect(g.samePlace([["absent", "early"], []]).stations.map(\.id) == g.stations.map(\.id))
        #expect(merged.samePlace([["absent", "early", "late"]]).stations.map(\.id) == merged.stations.map(\.id))
    }

    @Test func aHeadingLeavesAlongTheLineAlsoFromAJunction() throws {
        let graph = try Self.geometry(stations: "").graph
        let junction = TrackPos(line: 0, m: 1000)
        // Over the junction at once is not along `k`, whichever the heading.
        #expect(graph.path(from: junction, to: TrackPos(line: 1, m: 300), heading: 1) == nil)
        #expect(graph.path(from: junction, to: TrackPos(line: 1, m: 300), heading: -1) == nil)
        #expect(graph.path(from: junction, to: TrackPos(line: 1, m: 300), heading: nil)?.length == 300)
        #expect(graph.path(from: junction, to: TrackPos(line: 0, m: 400), heading: -1)?.length == 600)
        #expect(graph.path(from: junction, to: TrackPos(line: 0, m: 400), heading: 1) == nil)
        #expect(graph.path(from: junction, to: junction, heading: 1) == nil)
        // The step still names the line it has no length on, for Progress P.
        let step = try #require(graph.step(from: junction, to: TrackPos(line: 1, m: 300)))
        #expect(step.visits.map(\.line) == [0, 1])
        #expect(step.stretches.map(\.line) == [1])
    }

    @Test func junctionSignFollowsTheTwoLines() throws {
        let signs = try Self.geometry(stations: "").junctionSigns
        #expect(signs.sign(from: TrackPos(line: 0, m: 1000), to: TrackPos(line: 1, m: 0)) == -1)
        #expect(signs.sign(from: TrackPos(line: 1, m: 0), to: TrackPos(line: 0, m: 1000)) == -1)
        #expect(signs.sign(from: TrackPos(line: 0, m: 999), to: TrackPos(line: 1, m: 0)) == nil)
    }

    /// SPEC.md section 2, "Step": a path is as long as its edges added up from its start.
    @Test func aPathIsAddedUpFromNodeToNode() throws {
        let graph = try Self.geometry(stations: "").graph
        let from = TrackPos(line: 0, m: 1854.8), to = TrackPos(line: 0, m: 238.6)
        // Over the junction's node at 1,000 m the last bit differs from the straight stretch.
        let nodeToNode = (1854.8 - 1000) + (1000 - 238.6)
        #expect(nodeToNode != 1854.8 - 238.6)
        #expect(graph.path(from: from, to: to, heading: nil)?.length == nodeToNode)
        #expect(graph.step(from: from, to: to)?.length == 1854.8 - 238.6)
    }

    /// F7 step 2: one running sum of tunnel lengths, also over a junction. No stored case
    /// shows it, for no F7 path of the real bundle goes over one.
    @Test func tunnelLengthsAreOneRunningSum() throws {
        let g = try Self.geometry(stations: "", tunnelsK: "[[545.8, 1000]]", tunnelsL: "[[0, 154.2], [340, 571.4]]")
        let step = try #require(g.graph.step(from: TrackPos(line: 0, m: 373.3), to: TrackPos(line: 1, m: 773.6)))
        let length = (1000 - 373.3) + 773.6
        let k = 1000 - 545.8, l1 = 154.2, l2 = 571.4 - 340
        let open = length - ((k + l1) + l2)
        #expect(open < length - (k + (l1 + l2)))
        #expect(g.withinReach(step, maxTrackM: 20_000, maxOpenM: open))
        #expect(!g.withinReach(step, maxTrackM: 20_000, maxOpenM: open.nextDown))
    }
}
