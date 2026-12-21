"""Read the Geofabrik extract and keep only what the rail pipeline needs.

Output is a plain JSON file (data/work/rail.json) with:
- rail ways (railway=rail, in use) with node ids, coordinates and tags we use
- stations (railway=station or railway=halt) for heavy rail
- platforms (railway=platform or public_transport=platform with train=yes)
"""

from __future__ import annotations

import json
from pathlib import Path

import osmium

# Track kinds we never route over.
EXCLUDED_SERVICE = {"yard", "spur", "siding"}
KEEP_WAY_TAGS = (
    "name", "name:en", "usage", "service", "tunnel", "bridge", "layer",
    "operator", "electrified", "gauge", "maxspeed", "ref", "cutting", "level",
    "covered",
)
KEEP_STATION_TAGS = (
    "name", "name:he", "name:en", "name:ar", "operator", "station", "train",
    "railway", "public_transport", "uic_ref", "ref", "level", "location",
)
LIGHT_RAIL_VALUES = {"light_rail", "subway", "tram", "monorail", "funicular"}


def is_heavy_rail_station(tags) -> bool:
    railway = tags.get("railway")
    if railway not in ("station", "halt"):
        if not (tags.get("public_transport") == "station" and tags.get("train") == "yes"
                and railway is None):
            return False
    if tags.get("station") in LIGHT_RAIL_VALUES:
        return False
    if tags.get("light_rail") == "yes" or tags.get("subway") == "yes" or tags.get("tram") == "yes":
        return False
    if tags.get("disused") == "yes" or tags.get("abandoned") == "yes":
        return False
    return True


def is_train_platform(tags) -> bool:
    if tags.get("railway") == "platform":
        return tags.get("light_rail") != "yes" and tags.get("tram") != "yes"
    if tags.get("public_transport") == "platform" and tags.get("train") == "yes":
        return True
    return False


def _feature(kind, osm_id, tags, keep, coords) -> dict:
    return {
        "type": kind,
        "id": osm_id,
        "tags": {k: tags.get(k) for k in keep if tags.get(k) is not None},
        "coords": coords,
    }


def collect(pbf: Path) -> dict:
    """One pass over the file. Only objects with a railway or public_transport key
    reach Python; the key filter runs in C++."""
    ways, stations, platforms = [], [], []
    fp = (osmium.FileProcessor(str(pbf))
          .with_locations()
          .with_filter(osmium.filter.KeyFilter("railway", "public_transport")))
    for obj in fp:
        tags = obj.tags
        if obj.is_node():
            coords = [[obj.location.lon, obj.location.lat]]
            if is_heavy_rail_station(tags):
                stations.append(_feature("node", obj.id, tags, KEEP_STATION_TAGS, coords))
            elif is_train_platform(tags):
                platforms.append(_feature("node", obj.id, tags, KEEP_STATION_TAGS, coords))
        elif obj.is_way():
            try:
                coords = [[nd.lon, nd.lat] for nd in obj.nodes]
            except osmium.InvalidLocationError:
                continue
            if tags.get("railway") == "rail":
                if tags.get("service") in EXCLUDED_SERVICE:
                    continue
                item = _feature("way", obj.id, tags, KEEP_WAY_TAGS, coords)
                item["nodes"] = [nd.ref for nd in obj.nodes]
                ways.append(item)
            elif is_heavy_rail_station(tags):
                stations.append(_feature("way", obj.id, tags, KEEP_STATION_TAGS, coords))
            elif is_train_platform(tags):
                platforms.append(_feature("way", obj.id, tags, KEEP_STATION_TAGS, coords))
    return {"ways": ways, "stations": stations, "platforms": platforms}


from .paths import EXTRACT_DATE, EXTRACT_SHA256, PBF_URL


def read_header_timestamp(pbf: Path) -> str | None:
    reader = osmium.io.Reader(str(pbf), osmium.osm.osm_entity_bits.NOTHING)
    try:
        header = reader.header()
        return header.get("osmosis_replication_timestamp") or None
    finally:
        reader.close()


def extract(pbf: Path, out: Path) -> dict:
    found = collect(pbf)
    result = {
        "source": {
            "url": PBF_URL,
            "replication_timestamp": read_header_timestamp(pbf),
            "extract_date": EXTRACT_DATE,
            "pbf_sha256": EXTRACT_SHA256,
            "license": "ODbL 1.0, (c) OpenStreetMap contributors",
        },
        **found,
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(result, ensure_ascii=False))
    return result
