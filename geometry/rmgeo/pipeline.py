"""Pipeline stages. Each stage takes plain data and returns plain data so tests can
run any part on the real extract."""

from __future__ import annotations

import json
from dataclasses import dataclass, field

import networkx as nx

from . import paths
from .config import load_lines
from .download import download
from .osm_extract import extract
from .track_graph import build_graph, graph_summary


@dataclass
class Stage1:
    osm: dict
    graph_all: nx.Graph
    graph: nx.Graph
    summary: dict
    cfg: dict
    warnings: list[str] = field(default_factory=list)


def load_osm(refresh: bool = False) -> dict:
    pbf = download(force=refresh)
    rail = paths.RAIL_JSON
    if refresh or not rail.exists() or rail.stat().st_mtime < pbf.stat().st_mtime:
        return extract(pbf, rail)
    return json.loads(rail.read_text())


def stage1(refresh: bool = False) -> Stage1:
    from .line_router import main_component

    osm = load_osm(refresh)
    g_all = build_graph(osm["ways"])
    g = main_component(g_all)
    cfg = load_lines(paths.LINES_YAML)
    return Stage1(osm=osm, graph_all=g_all, graph=g, summary=graph_summary(g_all), cfg=cfg)


@dataclass
class Stage2:
    lines: list[dict]
    refs: dict
    placed: dict
    tunnels: dict
    bridges: dict
    segments: list[dict]
    stations_on_lines: list[dict]
    junctions: list[dict]
    routes: list[dict]
    underground: dict
    warnings: list[str] = field(default_factory=list)
    zone_notes: list[str] = field(default_factory=list)


def stage2(s1: Stage1) -> Stage2:
    from .chainage import LineRef
    from .config import load_routes
    from .features import edge_flags, flag_ranges, junctions, segments
    from .line_router import build_lines, place_stations
    from .routes import route_parts
    from .stations import assign_zones, place_on_lines, underground_reach
    from .zone_carry import carry_zones

    g = s1.graph
    placed = place_stations(s1.cfg["stations"], s1.osm)
    lines, warnings = build_lines(g, s1.cfg, placed)
    refs = {ln["id"]: LineRef(ln["id"], ln["coords_itm"]) for ln in lines}
    tunnels, bridges, segs = {}, {}, []
    for ln in lines:
        ref = refs[ln["id"]]
        tunnels[ln["id"]] = flag_ranges(ref, edge_flags(g, ln["nodes"], "tunnel"))
        bridges[ln["id"]] = flag_ranges(ref, edge_flags(g, ln["nodes"], "bridge"))
        segs += segments(ref, tunnels[ln["id"]])
    stops = {ln["id"]: set(ln["stops"]) for ln in s1.cfg["lines"]}
    on_lines = place_on_lines(placed, refs, s1.osm["platforms"], stops)
    zone_notes = assign_zones(on_lines, refs)
    juncs = junctions(refs)
    zone_notes += carry_zones(on_lines, refs, juncs, placed, s1.osm["platforms"])
    missing = set(placed) - {r["station_id"] for r in on_lines}
    warnings += [f"station {sid} is on no line" for sid in sorted(missing)]
    underground = {}
    for rec in on_lines:
        if rec["platform_source"] == "carried":
            continue
        if s1.cfg["stations"][rec["station_id"]]["underground"]:
            ref = refs[rec["line_id"]]
            underground[(rec["station_id"], rec["line_id"])] = underground_reach(
                ref, rec["km"], tunnels[rec["line_id"]])
    routes = route_parts(g, load_routes(paths.ROUTES_YAML, placed), placed, refs, juncs)
    return Stage2(lines=lines, refs=refs, placed=placed, tunnels=tunnels, bridges=bridges,
                  segments=segs, stations_on_lines=on_lines, junctions=juncs,
                  routes=routes, underground=underground, warnings=warnings,
                  zone_notes=zone_notes)


def default_version(s1: Stage1, root=None) -> str:
    """The newest existing <extract date>.N, or .1. Writing it again only succeeds when
    the content is identical; otherwise the writer asks for the next N."""
    ts = s1.osm["source"].get("replication_timestamp") or ""
    if len(ts) < 10:
        raise ValueError("extract has no replication timestamp; pass --version")
    date = ts[:10]
    root = root or paths.OUTPUT_ROOT
    ns = [int(p.name.rsplit(".", 1)[1]) for p in root.glob(f"{date}.*")
          if p.name.rsplit(".", 1)[1].isdigit()]
    return f"{date}.{max(ns, default=1)}"


def input_hashes() -> dict:
    """SHA-256 of the hand-written inputs and the pinned extract, plus the code commit."""
    import hashlib
    import subprocess

    out = {"extract_pbf": paths.EXTRACT_SHA256}
    for p in (paths.LINES_YAML, paths.ROUTES_YAML):
        out[p.name] = hashlib.sha256(p.read_bytes()).hexdigest()
    try:
        out["code_commit"] = subprocess.run(
            ["git", "rev-parse", "HEAD"], cwd=paths.GEOMETRY_DIR, capture_output=True,
            text=True, check=True).stdout.strip()
        dirty = subprocess.run(["git", "status", "--porcelain", "--", "."],
                               cwd=paths.GEOMETRY_DIR, capture_output=True, text=True).stdout
        out["code_dirty"] = bool(dirty.strip())
    except (OSError, subprocess.CalledProcessError):
        out["code_commit"] = None
    return out


def stage3(s1: Stage1, s2: Stage2, version: str | None = None, out_root=None):
    from .preview import write_preview
    from .writers import attribution_text, write_version

    root = out_root or paths.OUTPUT_ROOT
    version = version or default_version(s1, root)
    out_dir = root / version
    manifest = write_version(s1, s2, out_dir, version, input_hashes())
    manifest["preview_bytes"] = write_preview(s1, s2, out_dir / "preview.html", version)
    (root / "ATTRIBUTION.md").write_text(attribution_text(s1.osm["source"]))
    (root / "LATEST").write_text(version + "\n")
    return out_dir
