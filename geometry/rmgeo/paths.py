"""File locations used by the pipeline."""

from pathlib import Path

GEOMETRY_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = GEOMETRY_DIR.parent
RAW_PBF = GEOMETRY_DIR / "data" / "raw" / "israel-and-palestine-latest.osm.pbf"
RAIL_JSON = GEOMETRY_DIR / "data" / "work" / "rail.json"
LINES_YAML = GEOMETRY_DIR / "lines.yaml"
ROUTES_YAML = GEOMETRY_DIR / "routes.yaml"
OUTPUT_ROOT = REPO_DIR / "schema" / "geometry"
PBF_URL = ("https://download.geofabrik.de/asia/israel-and-palestine/"
           "israel-and-palestine-latest.osm.pbf")
