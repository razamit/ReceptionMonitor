"""Write the versioned outputs: server import files, the phone bundle, attribution,
checksums and a manifest (plan section 6)."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path

from shapely.geometry import LineString

from .chainage import LineRef
from .features import JUNCTION_MAX_M
from .projection import coords_to_wgs, to_wgs

PHONE_TOLERANCE_M = 3.0
BUNDLE_FORMAT = 1
ATTRIBUTION = "© OpenStreetMap contributors"
ODBL_URL = "https://opendatacommons.org/licenses/odbl/1-0/"
OSM_COPYRIGHT_URL = "https://www.openstreetmap.org/copyright"


def _ll(coords_itm, digits: int) -> list[list[float]]:
    return [[round(lon, digits), round(lat, digits)] for lon, lat in coords_to_wgs(coords_itm)]


def _km(m: float) -> float:
    return round(m / 1000, 3)


def chainage_km(ref: LineRef, m: float) -> float:
    """Kilometres of a chainage as the station records state it: whole metres, and at the
    end of the line exactly the line's length as the bundle states it (0.1 m).

    Rounding a zone's end to 1 m left it up to 0.5 m short of the line, and a fix past
    the end of a line is placed at the line's length, so it was in no station (finding 7
    of the third W04 review). No value lies past the line either."""
    end = round(ref.length_m, 1)
    if m >= end - 0.05:
        return round(end / 1000, 4)
    return min(_km(m), round(end / 1000, 4))


def simplify_indices(ref: LineRef, tolerance: float = PHONE_TOLERANCE_M) -> list[int]:
    """Indices of the vertices Douglas-Peucker keeps. The kept vertices are original
    vertices, so their chainage is exact."""
    simple = LineString(ref.coords).simplify(tolerance, preserve_topology=False)
    kept, j = [], 0
    for x, y in simple.coords:
        while j < len(ref.coords) and ref.coords[j] != (x, y):
            j += 1
        if j == len(ref.coords):
            raise RuntimeError(f"{ref.line_id}: simplified vertex not found")
        kept.append(j)
        j += 1
    return kept


def _ranges(ranges) -> list[list[float]]:
    return [[_km(a), _km(b)] for a, b in ranges]


def station_records(s1, s2) -> list[dict]:
    out = {}
    for rec in s2.stations_on_lines:
        sid = rec["station_id"]
        feature = s2.placed[sid]["feature"]
        tags = feature["tags"]
        cfg = s1.cfg["stations"][sid]
        item = out.setdefault(sid, {
            "station_id": sid,
            "name_he": tags.get("name:he") or tags.get("name"),
            "name_en": tags.get("name:en"),
            "name_ar": tags.get("name:ar"),
            "osm": f"{feature['type']}/{feature['id']}",
            "underground": cfg["underground"],
            "lonlat": [round(v, 6) for v in to_wgs(s2.placed[sid]["x"], s2.placed[sid]["y"])],
            "lines": [],
        })
        tunnels = s2.tunnels[rec["line_id"]]
        ref = s2.refs[rec["line_id"]]
        item["lines"].append({
            "line_id": rec["line_id"],
            "km": chainage_km(ref, rec["km"]),
            "offset_m": round(rec["offset_m"], 1),
            "platform_km": [chainage_km(ref, v) for v in rec["platform_m"]],
            "platform_source": rec["platform_source"],
            "zone_km": [chainage_km(ref, v) for v in rec["zone_m"]],
            "zone_clipped": rec["zone_clipped"],
            "osm_tunnel_at_station": any(a <= rec["km"] <= b for a, b in tunnels),
            # Set when the zone was carried over a junction from this line (or widened).
            "carried_from": rec.get("carried_from"),
        })
    return sorted(out.values(), key=lambda s: s["station_id"])


def underground_records(s2) -> list[dict]:
    return [{"station_id": sid, "line_id": lid, "directions": dirs}
            for (sid, lid), dirs in sorted(s2.underground.items())]


def line_meta(ln: dict, ref: LineRef, s2) -> dict:
    return {
        "line_id": ln["id"],
        "name_en": ln["name_en"],
        "name_he": ln["name_he"],
        "length_km": _km(ref.length_m),
        "tunnels": _range_objs(s2, ln["id"], "tunnel"),
        "bridges_km": _ranges(s2.bridges[ln["id"]]),
    }


def _range_objs(s2, lid, kind) -> list[dict]:
    from .features import range_records

    return range_records(s2.refs[lid], s2.tunnels[lid], kind)


def server_files(s1, s2) -> dict[str, object]:
    lines_fc, seg_fc, st_fc = [], [], []
    for ln in s2.lines:
        ref = s2.refs[ln["id"]]
        props = line_meta(ln, ref, s2)
        props["chainage_m"] = [round(c, 1) for c in ref.cum]
        lines_fc.append({"type": "Feature", "properties": props,
                         "geometry": {"type": "LineString", "coordinates": _ll(ref.coords, 7)}})
    for seg in s2.segments:
        props = {k: v for k, v in seg.items() if k != "geom_itm"}
        seg_fc.append({"type": "Feature", "properties": props,
                       "geometry": {"type": "LineString",
                                    "coordinates": _ll(seg["geom_itm"], 7)}})
    for st in station_records(s1, s2):
        props = {k: v for k, v in st.items() if k != "lonlat"}
        st_fc.append({"type": "Feature", "properties": props,
                      "geometry": {"type": "Point", "coordinates": st["lonlat"]}})
    fc = lambda feats: {"type": "FeatureCollection", "features": feats}  # noqa: E731
    return {
        "lines.geojson": fc(lines_fc),
        "segments.geojson": fc(seg_fc),
        "stations.geojson": fc(st_fc),
        "junctions.json": s2.junctions,
        "routes.json": s2.routes,
        "underground.json": underground_records(s2),
    }


def phone_bundle(s1, s2, version: str) -> dict:
    """Compact geometry for the on-phone filter: simplified centrelines with exact
    chainage at each kept vertex, tunnel ranges, stations with zones, junctions."""
    lines = []
    for ln in s2.lines:
        ref = s2.refs[ln["id"]]
        idx = simplify_indices(ref)
        pts = _ll([ref.coords[i] for i in idx], 6)
        lines.append({
            "id": ln["id"],
            # [lon, lat, chainage metres] per vertex
            "v": [[p[0], p[1], round(ref.cum[i], 1)] for p, i in zip(pts, idx)],
            "length_m": round(ref.length_m, 1),
            "tunnels_m": [[round(a, 1), round(b, 1)] for a, b in s2.tunnels[ln["id"]]],
        })
    stations = []
    for st in station_records(s1, s2):
        stations.append({
            "id": st["station_id"],
            "he": st["name_he"],
            "en": st["name_en"],
            "underground": st["underground"],
            "on": [{"line": r["line_id"], "m": round(r["km"] * 1000, 1),
                    "zone_m": [round(r["zone_km"][0] * 1000, 1), round(r["zone_km"][1] * 1000, 1)],
                    **({"carried": True} if r["platform_source"] == "carried" else {})}
                   for r in st["lines"]],
        })
    return {
        "format": BUNDLE_FORMAT,
        "geom_version": version,
        "crs": "EPSG:4326, chainage in metres measured in EPSG:2039",
        "tolerance_m": PHONE_TOLERANCE_M,
        "attribution": ATTRIBUTION,
        "license": "ODbL-1.0",
        "lines": lines,
        "stations": stations,
        "junctions": [{"a": j["line_id"], "a_m": round(j["km"] * 1000, 1),
                       "b": j["other_line_id"], "b_m": round(j["other_km"] * 1000, 1)}
                      for j in s2.junctions],
    }


def _dump(obj) -> bytes:
    return json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=False).encode()


def attribution_text(source: dict) -> str:
    return f"""# Rail geometry: attribution and license

This folder holds data derived from OpenStreetMap.

{ATTRIBUTION}. The data is available under the Open Database License (ODbL) 1.0:
{ODBL_URL}. See {OSM_COPYRIGHT_URL}.

These files are a Derivative Database of OpenStreetMap and are published under the
same license, ODbL 1.0. Any public use must credit "{ATTRIBUTION}" and keep the
derived geometry under the ODbL.

Source: Geofabrik extract {source['url']}
OSM data as of {source['replication_timestamp']} (replication timestamp in the file).

The pipeline that made these files is in `geometry/` of the ReceptionMonitor repository
(code under Apache-2.0). Measurement data that only refers to `line_id`, `track_km` and
`segment_id` is a separate dataset with its own license.
"""


class VersionExists(RuntimeError):
    """A geometry version is published once. New content needs a new version id."""


def _existing_sums(out_dir: Path) -> dict[str, str] | None:
    sums_file = out_dir / "SHA256SUMS"
    if not sums_file.exists():
        return None
    out = {}
    for line in sums_file.read_text().splitlines():
        h, name = line.split(None, 1)
        out[name.strip()] = h
    return out


def write_version(s1, s2, out_dir: Path, version: str, inputs: dict | None = None) -> dict:
    files: dict[str, bytes] = {}
    for name, obj in server_files(s1, s2).items():
        files[name] = _dump(obj)
    bundle = _dump(phone_bundle(s1, s2, version))
    files["phone_bundle.json"] = bundle
    files["phone_bundle.json.gz"] = gzip.compress(bundle, mtime=0)
    files["ATTRIBUTION.md"] = attribution_text(s1.osm["source"]).encode()
    sums = {name: hashlib.sha256(data).hexdigest() for name, data in sorted(files.items())}
    existing = _existing_sums(out_dir)
    if existing is not None and existing != sums:
        raise VersionExists(f"{out_dir} exists with other content; build a new version "
                            f"(for example --version {version.rsplit('.', 1)[0]}."
                            f"{int(version.rsplit('.', 1)[1]) + 1})")
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, data in files.items():
        (out_dir / name).write_bytes(data)
    manifest = {
        "geom_version": version,
        "source": s1.osm["source"],
        "inputs_sha256": inputs or {},
        "license": "ODbL-1.0",
        "attribution": ATTRIBUTION,
        "counts": {
            "lines": len(s2.lines),
            "segments": len(s2.segments),
            "stations": len({r["station_id"] for r in s2.stations_on_lines}),
            "tunnels": sum(len(v) for v in s2.tunnels.values()),
            "routes": len(s2.routes),
        },
        "line_length_km": {ln["id"]: _km(s2.refs[ln["id"]].length_m) for ln in s2.lines},
        "params": {"segment_m": 1000, "zone_margin_m": 300, "no_platform_half_m": 150,
                   "phone_tolerance_m": PHONE_TOLERANCE_M,
                   "junction_max_m": JUNCTION_MAX_M},
        "notes": s2.zone_notes + s2.warnings,
        "sha256": sums,
        "bytes": {name: len(data) for name, data in sorted(files.items())},
    }
    (out_dir / "manifest.json").write_text(json.dumps(manifest, ensure_ascii=False, indent=2))
    lines = [f"{h}  {n}" for n, h in sums.items()]
    (out_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n")
    return manifest
