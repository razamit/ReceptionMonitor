import Foundation

extension TrackGeometry {
    /// The geometry as the filter sees it (SPEC.md F6, "Same place"): each group of station
    /// ids is one station. It has the first listed id that the bundle holds, the place in
    /// bundle order of the group's earliest station, and the zones of all members in bundle
    /// order; it is underground when a member is. Ids the bundle lacks are skipped.
    func samePlace(_ groups: [[String]]) -> TrackGeometry {
        let known = Set(stations.map(\.id))
        var mergedID: [String: String] = [:]
        for group in groups {
            let present = group.filter(known.contains)
            for id in present.dropFirst() { mergedID[id] = present[0] }
        }
        guard !mergedID.isEmpty else { return self }
        var merged: [Station] = []
        var index: [String: Int] = [:]
        for s in stations {
            let id = mergedID[s.id] ?? s.id
            if let i = index[id] {
                merged[i] = Station(id: id, underground: merged[i].underground || s.underground,
                                    zones: merged[i].zones + s.zones)
            } else {
                index[id] = merged.count
                merged.append(Station(id: id, underground: s.underground, zones: s.zones))
            }
        }
        return TrackGeometry(geomVersion: geomVersion, lines: lines, stations: merged, junctions: junctions,
                             graph: graph, junctionSigns: junctionSigns)
    }
}
