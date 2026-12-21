"""Load and check lines.yaml and routes.yaml."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ID_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")


def _osm_ref(value: str) -> tuple[str, int]:
    kinds = {"n": "node", "w": "way"}
    if not value or value[0] not in kinds or not value[1:].isdigit():
        raise ValueError(f"bad OSM reference {value!r}, use n123 or w123")
    return kinds[value[0]], int(value[1:])


def load_lines(path: Path) -> dict:
    data = yaml.safe_load(path.read_text())
    stations = {}
    for sid, item in data["stations"].items():
        if not ID_RE.match(sid):
            raise ValueError(f"bad station id {sid!r}")
        kind, osm_id = _osm_ref(item["osm"])
        stations[sid] = {
            "osm_type": kind,
            "osm_id": osm_id,
            "underground": bool(item.get("underground", False)),
        }
    osm_refs = [(s["osm_type"], s["osm_id"]) for s in stations.values()]
    if len(set(osm_refs)) != len(osm_refs):
        raise ValueError("two station ids point at the same OSM object")
    lines = []
    seen = set()
    for item in data["lines"]:
        lid = item["id"]
        if not ID_RE.match(lid) or lid in seen:
            raise ValueError(f"bad or duplicate line id {lid!r}")
        seen.add(lid)
        for stop in item["stops"]:
            if stop not in stations:
                raise ValueError(f"line {lid}: unknown station {stop!r}")
        if len(item["stops"]) < 2:
            raise ValueError(f"line {lid}: needs at least 2 stops")
        lines.append({
            "id": lid,
            "name_en": item["name_en"],
            "name_he": item["name_he"],
            "stops": list(item["stops"]),
            "published_km": item.get("published_km"),
            "published_source": item.get("published_source"),
        })
    checks = list(data.get("published_checks") or [])
    for c in checks:
        if c["line"] not in seen or c["kind"] not in ("tunnel", "bridge"):
            raise ValueError(f"bad published check {c!r}")
    return {"stations": stations, "lines": lines, "published_checks": checks}


def load_routes(path: Path, station_ids) -> list[dict]:
    data = yaml.safe_load(path.read_text())
    routes = []
    for item in data["routes"]:
        if not ID_RE.match(item["id"]):
            raise ValueError(f"bad route id {item['id']!r}")
        for stop in item["stops"]:
            if stop not in station_ids:
                raise ValueError(f"route {item['id']}: unknown station {stop!r}")
        routes.append({"id": item["id"], "name_en": item["name_en"],
                       "name_he": item["name_he"], "stops": list(item["stops"])})
    return routes
