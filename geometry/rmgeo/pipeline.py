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
