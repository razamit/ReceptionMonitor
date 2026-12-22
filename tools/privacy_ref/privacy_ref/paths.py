"""Where the shared files live. The geometry version is a parameter everywhere."""

import json
import os
import pathlib

REPO = pathlib.Path(__file__).resolve().parents[3]
SCHEMA = REPO / "schema"


def latest_geom_version():
    return os.environ.get("RM_GEOM_VERSION") or (SCHEMA / "geometry" / "LATEST").read_text().strip()


def bundle_path(geom_version=None):
    return SCHEMA / "geometry" / (geom_version or latest_geom_version()) / "phone_bundle.json"


def load_params():
    return json.loads((SCHEMA / "params.json").read_text())


WORKERS = min(4, os.cpu_count() or 1)  # processes of the trace grids; the build machine is shared
