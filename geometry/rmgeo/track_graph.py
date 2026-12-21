"""Track graph: OSM rail ways become an undirected graph in metres (EPSG:2039)."""

from __future__ import annotations

import math

import networkx as nx
from shapely.geometry import Point
from shapely.strtree import STRtree

from .projection import to_itm

# Routing weight factors. Lines should follow running lines, not crossovers.
WEIGHT_FACTOR = {"main": 1.0, "branch": 1.0}
DEFAULT_FACTOR = 1.3
CROSSOVER_FACTOR = 5.0


def _flag(tags: dict, key: str) -> bool:
    value = tags.get(key)
    return value is not None and value != "no"


def build_graph(ways: list[dict]) -> nx.Graph:
    """Nodes are OSM node ids with x, y (ITM) and lon, lat. Edges carry length_m,
    weight, way_id, tunnel, bridge."""
    g = nx.Graph()
    for way in ways:
        tags = way["tags"]
        tunnel = _flag(tags, "tunnel")
        bridge = _flag(tags, "bridge")
        if tags.get("service") == "crossover":
            factor = CROSSOVER_FACTOR
        else:
            factor = WEIGHT_FACTOR.get(tags.get("usage"), DEFAULT_FACTOR)
        nodes = way["nodes"]
        for nid, (lon, lat) in zip(nodes, way["coords"]):
            if nid not in g:
                x, y = to_itm(lon, lat)
                g.add_node(nid, x=x, y=y, lon=lon, lat=lat)
        for a, b in zip(nodes, nodes[1:]):
            if a == b:
                continue
            na, nb = g.nodes[a], g.nodes[b]
            length = math.hypot(na["x"] - nb["x"], na["y"] - nb["y"])
            prev = g.get_edge_data(a, b)
            if prev is not None and prev["weight"] <= length * factor:
                continue
            g.add_edge(a, b, length_m=length, weight=length * factor, way_id=way["id"],
                       tunnel=tunnel, bridge=bridge)
    return g


class NodeLocator:
    """Find the graph node nearest to a point (ITM metres)."""

    def __init__(self, g: nx.Graph, nodes=None) -> None:
        self.ids = list(nodes if nodes is not None else g.nodes)
        self.points = [Point(g.nodes[n]["x"], g.nodes[n]["y"]) for n in self.ids]
        self.tree = STRtree(self.points)

    def nearest(self, x: float, y: float) -> tuple[int, float]:
        idx = self.tree.nearest(Point(x, y))
        p = self.points[idx]
        return self.ids[idx], math.hypot(p.x - x, p.y - y)


class EdgeLocator:
    """Find the track edge nearest to a point (ITM metres)."""

    def __init__(self, g: nx.Graph) -> None:
        from shapely.geometry import LineString

        self.g = g
        self.edges = list(g.edges)
        self.geoms = [LineString([(g.nodes[a]["x"], g.nodes[a]["y"]),
                                  (g.nodes[b]["x"], g.nodes[b]["y"])]) for a, b in self.edges]
        self.tree = STRtree(self.geoms)

    def nearest(self, x: float, y: float) -> tuple[int, float]:
        """Return (the nearer end node of the nearest edge, distance to that edge)."""
        node, dist, _ = self.nearest_edge(x, y)
        return node, dist

    def nearest_edge(self, x: float, y: float) -> tuple[int, float, tuple[int, int]]:
        """Return (nearer end node, distance, the edge as (a, b))."""
        p = Point(x, y)
        idx = self.tree.nearest(p)
        a, b = self.edges[idx]
        dist = self.geoms[idx].distance(p)
        na, nb = self.g.nodes[a], self.g.nodes[b]
        da = math.hypot(na["x"] - x, na["y"] - y)
        db = math.hypot(nb["x"] - x, nb["y"] - y)
        return (a if da <= db else b), dist, (a, b)


def nodes_near(locator: "EdgeLocator", x: float, y: float, within_m: float) -> set:
    """End nodes of every edge within within_m of the point."""
    idx = locator.tree.query(Point(x, y), predicate="dwithin", distance=within_m)
    out = set()
    for i in idx:
        out.update(locator.edges[i])
    return out


def graph_summary(g: nx.Graph) -> dict:
    comps = sorted(nx.connected_components(g), key=len, reverse=True)
    total = sum(d["length_m"] for _, _, d in g.edges(data=True))
    tunnel = sum(d["length_m"] for _, _, d in g.edges(data=True) if d["tunnel"])
    biggest = g.subgraph(comps[0]) if comps else g
    return {
        "nodes": g.number_of_nodes(),
        "edges": g.number_of_edges(),
        "track_km": round(total / 1000, 1),
        "tunnel_km": round(tunnel / 1000, 1),
        "components": len(comps),
        "largest_component_km": round(
            sum(d["length_m"] for _, _, d in biggest.edges(data=True)) / 1000, 1),
    }
