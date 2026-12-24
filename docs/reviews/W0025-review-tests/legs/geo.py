"""Reviewer's own track graph, read from the server tables (lines, junctions, zones), not from the
derived relations (track_nodes, track_node_dist) and not from the model."""
import bisect, heapq, json, psycopg
DSN = "postgresql://postgres:postgres@127.0.0.1:56622/postgres"

class Geo:
    def __init__(self, version, conn=None):
        self.v = version
        c = conn or psycopg.connect(DSN, autocommit=True)
        self.conn = c
        self.length = {l: m for l, m in c.execute(
            "select line_id, extensions.st_m(extensions.st_endpoint(geom)) from app.track where geom_version=%s", (version,))}
        self.j = [(a, ka * 1000, b, kb * 1000) for a, ka, b, kb in c.execute(
            "select line_id, km, other_line_id, other_km from app.junctions where geom_version=%s", (version,))]
        # nodes: line ends and junction points
        pts = {}
        for l, m in self.length.items():
            pts.setdefault(l, set()).update([0.0, m])
        for a, ma, b, mb in self.j:
            pts[a].add(round(ma, 3)); pts[b].add(round(mb, 3))
        self.nodes = {l: sorted(s) for l, s in pts.items()}
        adj = {}
        def edge(u, w, d):
            adj.setdefault(u, []).append((w, d)); adj.setdefault(w, []).append((u, d))
        for l, ms in self.nodes.items():
            for x, y in zip(ms, ms[1:]):
                edge((l, x), (l, y), y - x)
        for a, ma, b, mb in self.j:
            edge((a, round(ma, 3)), (b, round(mb, 3)), 0.0)
        self.adj = adj
        self.dist = {}
        for s in adj:
            d = {s: 0.0}; h = [(0.0, s)]
            while h:
                du, u = heapq.heappop(h)
                if du > d[u]: continue
                for w, x in adj[u]:
                    if du + x < d.get(w, 1e99):
                        d[w] = du + x; heapq.heappush(h, (du + x, w))
            self.dist[s] = d
        # places and zones
        cfg = c.execute("select value from app.config where key='filter_recheck'").fetchone()[0]
        ids = {r[0] for r in c.execute("select station_id from app.stations where geom_version=%s", (version,))}
        place = {i: i for i in ids}
        for grp in cfg["f6_same_place"]:
            have = [i for i in grp if i in ids]
            for i in have:
                place[i] = have[0]
        self.place = place
        self.zones = [(place[s], l, z0 * 1000, z1 * 1000) for s, l, z0, z1 in c.execute(
            "select station_id, line_id, zone_km_start, zone_km_end from app.station_lines where geom_version=%s", (version,))]

    def near_nodes(self, l, m):
        ms = self.nodes[l]
        i = bisect.bisect_left(ms, m)
        out = set()
        if i < len(ms) and ms[i] == m:
            return [(l, m)]
        if i > 0: out.add((l, ms[i - 1]))
        if i < len(ms): out.add((l, ms[i]))
        return list(out)

    def step(self, la, ma, lb, mb):
        if la == lb:
            return abs(mb - ma)
        best = None
        for u in self.near_nodes(la, ma):
            for w in self.near_nodes(lb, mb):
                d = self.dist[u].get(w)
                if d is None: continue
                x = abs(ma - u[1]) + d + abs(mb - w[1])
                if best is None or x < best: best = x
        return best
