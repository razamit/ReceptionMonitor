"""Route hand-written lines (station sequences) along the track graph and cut off
track that an earlier line already owns."""

from __future__ import annotations

import math

import networkx as nx
from shapely.geometry import LineString, Point
from shapely.strtree import STRtree

from .projection import to_itm
from .track_graph import EdgeLocator

# A vertex closer than this to an earlier line is on track that line owns. Parallel
# tracks of one corridor are about 4 to 5 m apart; separate corridors are wider.
OWNED_DISTANCE_M = 20.0
# Short owned runs inside a line are crossings or bridges over another line, not
# shared track.
MIN_SHARED_RUN_M = 300.0
# A line left shorter than this after cutting is dropped with a warning.
MIN_LINE_M = 200.0
# A station must lie this close to the track graph.
STATION_TRACK_MAX_M = 150.0


class RoutingError(Exception):
    pass


def feature_point(feature: dict) -> tuple[float, float]:
    """ITM point of a node, or the centroid of a way."""
    pts = [to_itm(lon, lat) for lon, lat in feature["coords"]]
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return sum(xs) / len(xs), sum(ys) / len(ys)


def place_stations(cfg_stations: dict, osm: dict) -> dict:
    """Return station id -> {x, y, feature}. The position is the OSM station node, or
    the centroid when the station is mapped as a way."""
    by_ref = {(f["type"], f["id"]): f for f in osm["stations"]}
    placed = {}
    for sid, cfg in cfg_stations.items():
        feature = by_ref.get((cfg["osm_type"], cfg["osm_id"]))
        if feature is None:
            raise RoutingError(f"station {sid}: OSM {cfg['osm_type']} {cfg['osm_id']} "
                               "not found as a heavy rail station in the extract")
        x, y = feature_point(feature)
        placed[sid] = {"x": x, "y": y, "feature": feature}
    return placed


def main_component(g: nx.Graph) -> nx.Graph:
    biggest = max(nx.connected_components(g), key=len)
    return g.subgraph(biggest).copy()


def route_stops(g: nx.Graph, locator: EdgeLocator, stops: list[str], placed: dict) -> list:
    """Shortest path through each stop in order. Returns a list of graph nodes."""
    anchors = []
    for sid in stops:
        node, dist = locator.nearest(placed[sid]["x"], placed[sid]["y"])
        if dist > STATION_TRACK_MAX_M:
            raise RoutingError(f"station {sid} is {dist:.0f} m from any track")
        anchors.append(node)
    path = [anchors[0]]
    for a, b, sa, sb in zip(anchors, anchors[1:], stops, stops[1:]):
        try:
            leg = nx.shortest_path(g, a, b, weight="weight")
        except nx.NetworkXNoPath as exc:
            raise RoutingError(f"no track path from {sa} to {sb}") from exc
        path.extend(leg[1:])
    return remove_loops(path)


def remove_loops(path: list) -> list:
    """Cut out any stretch that returns to a node already visited (a dead end
    reached through a station anchor)."""
    out: list = []
    index: dict = {}
    for node in path:
        if node in index:
            cut = index[node]
            for dropped in out[cut + 1:]:
                index.pop(dropped, None)
            out = out[:cut + 1]
            continue
        index[node] = len(out)
        out.append(node)
    return out


def _cum_lengths(coords) -> list[float]:
    cum = [0.0]
    for (x0, y0), (x1, y1) in zip(coords, coords[1:]):
        cum.append(cum[-1] + math.hypot(x1 - x0, y1 - y0))
    return cum


def owned_flags(coords, prior: list[LineString]) -> list[bool]:
    if not prior:
        return [False] * len(coords)
    tree = STRtree(prior)
    flags = []
    for x, y in coords:
        p = Point(x, y)
        idx = tree.nearest(p)
        flags.append(prior[idx].distance(p) < OWNED_DISTANCE_M)
    return flags


def free_run(coords, flags) -> tuple[int, int, list[str]]:
    """Pick the stretch of the path not owned by an earlier line.

    Owned runs shorter than MIN_SHARED_RUN_M inside the path are crossings and are
    ignored. Returns (first index, last index, warnings). The run is widened by one
    vertex at each cut end so the line touches the junction."""
    cum = _cum_lengths(coords)
    n = len(coords)
    runs = []  # (owned, start, end)
    start = 0
    for i in range(1, n + 1):
        if i == n or flags[i] != flags[start]:
            runs.append([flags[start], start, i - 1])
            start = i
    for run in runs:
        owned, s, e = run
        inner = s > 0 and e < n - 1
        if owned and inner and cum[e] - cum[s] < MIN_SHARED_RUN_M:
            run[0] = False
    merged = []
    for run in runs:
        if merged and merged[-1][0] == run[0]:
            merged[-1][2] = run[2]
        else:
            merged.append(list(run))
    free = [r for r in merged if not r[0]]
    warnings = []
    if not free:
        return -1, -1, ["whole line runs on track of earlier lines"]
    if len(free) > 1:
        lens = [round((cum[r[2]] - cum[r[1]]) / 1000, 2) for r in free]
        warnings.append(f"line leaves and rejoins earlier lines; free runs km {lens}, "
                        "kept the longest")
    best = max(free, key=lambda r: cum[r[2]] - cum[r[1]])
    s, e = best[1], best[2]
    if s > 0:
        s -= 1
    if e < n - 1:
        e += 1
    return s, e, warnings


def build_lines(g: nx.Graph, cfg: dict, placed: dict) -> tuple[list[dict], list[str]]:
    """Route every line in priority order and cut shared track. Returns line records
    with ITM coords and the graph node path, plus warnings."""
    locator = EdgeLocator(g)
    prior: list[LineString] = []
    out, warnings = [], []
    for line in cfg["lines"]:
        path = route_stops(g, locator, line["stops"], placed)
        coords = [(g.nodes[n]["x"], g.nodes[n]["y"]) for n in path]
        s, e, w = free_run(coords, owned_flags(coords, prior))
        warnings += [f"{line['id']}: {msg}" for msg in w]
        if s < 0:
            continue
        path = path[s:e + 1]
        coords = coords[s:e + 1]
        length = _cum_lengths(coords)[-1]
        if length < MIN_LINE_M:
            warnings.append(f"{line['id']}: only {length:.0f} m left after cutting, dropped")
            continue
        out.append({**line, "nodes": path, "coords_itm": coords})
        prior.append(LineString(coords))
    return out, warnings
