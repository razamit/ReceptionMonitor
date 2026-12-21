"""File locations used by the pipeline, and the pinned OSM extract."""

from pathlib import Path

GEOMETRY_DIR = Path(__file__).resolve().parent.parent
REPO_DIR = GEOMETRY_DIR.parent
LINES_YAML = GEOMETRY_DIR / "lines.yaml"
ROUTES_YAML = GEOMETRY_DIR / "routes.yaml"
OUTPUT_ROOT = REPO_DIR / "schema" / "geometry"

# The extract is pinned to a dated Geofabrik file so a version can be rebuilt after
# "latest" rolls over. To move to a newer extract, change these three values and
# build a new geometry version. The SHA-256 is checked after the download.
EXTRACT_DATE = "261220"
EXTRACT_SHA256 = "9b0fcbbf44850fc4844047eb6457dc95cdc97145b42bdf9fa5010afa6715faeb"
PBF_NAME = f"israel-and-palestine-{EXTRACT_DATE}.osm.pbf"
PBF_URL = f"https://download.geofabrik.de/asia/israel-and-palestine/{PBF_NAME}"
RAW_PBF = GEOMETRY_DIR / "data" / "raw" / PBF_NAME
RAIL_JSON = GEOMETRY_DIR / "data" / "work" / f"rail-{EXTRACT_DATE}.json"
