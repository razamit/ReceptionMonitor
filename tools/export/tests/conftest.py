import os
import sys
from pathlib import Path

import pytest

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
for p in (HERE, HERE.parent, REPO / "tools" / "ingest_ref", REPO / "supabase" / "harness"):
    sys.path.insert(0, str(p))


@pytest.fixture(scope="session")
def database():
    """The local Supabase database; tests that need it are skipped when it is down."""
    import psycopg
    from export.db import LOCAL_DSN
    try:
        psycopg.connect(LOCAL_DSN, connect_timeout=3).close()
    except psycopg.OperationalError:
        if os.environ.get("CI"):  # a skipped suite must not look like a passed one
            raise
        pytest.skip("local Supabase database not running")
    return LOCAL_DSN


@pytest.fixture(scope="session")
def g():
    from ingest_ref import checks
    from ingest_ref.paths import latest_geom_version
    return checks.bundle(latest_geom_version())


@pytest.fixture(scope="session")
def cfg(g):
    from ingest_ref.config import load_config, with_values
    return with_values(load_config(), accepted_geom_versions=[g.geom_version])
