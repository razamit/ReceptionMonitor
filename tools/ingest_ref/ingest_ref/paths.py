"""Where the shared files live, and access to the privacy reference model's geometry."""

import os
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
SCHEMA = REPO / "schema"
MIGRATIONS = REPO / "supabase" / "migrations"
FIXTURES = SCHEMA / "fixtures" / "ingest"

# The geometry, the distance formula and the track graph come from the privacy reference
# model (tools/privacy_ref), so phones, both models and the fixtures share one formula.
_PRIVACY_REF = REPO / "tools" / "privacy_ref"
if str(_PRIVACY_REF) not in sys.path:
    sys.path.append(str(_PRIVACY_REF))


def latest_geom_version():
    return os.environ.get("RM_GEOM_VERSION") or (SCHEMA / "geometry" / "LATEST").read_text().strip()


def bundle_path(geom_version):
    return SCHEMA / "geometry" / geom_version / "phone_bundle.json"
