import copy
import pathlib
import random
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from ingest_ref import checks, clock  # noqa: E402
from ingest_ref.config import load_config, with_values  # noqa: E402
from ingest_ref.paths import latest_geom_version  # noqa: E402
from ingest_gen import rides as R  # noqa: E402

NOW = clock.from_local(2027, 1, 5, 12)  # a Tuesday, ISO week 2027-W01


@pytest.fixture(scope="session")
def g():
    return checks.bundle(latest_geom_version())


@pytest.fixture(scope="session")
def cfg(g):
    return with_values(load_config(), accepted_geom_versions=[g.geom_version])


@pytest.fixture
def rng():
    return random.Random(7)


@pytest.fixture(scope="session")
def ride_pool(g):
    """A few valid rides, made once (deep-copy before changing one)."""
    rng = random.Random(11)
    out = {}
    for name, kw in [("android", {"platform": "android"}), ("ios", {"platform": "ios"}),
                     ("attested", {"platform": "android", "attest": True}),
                     ("other", {"platform": "android"})]:
        out[name] = R.make_ride(rng, g, start_epoch=NOW - 3 * 3600, **kw)
    return out


@pytest.fixture
def ride(ride_pool):
    return copy.deepcopy(ride_pool["android"])


def upload(server, ride, sizes=None, ctx=None):
    """Send all chunks then finish. Returns (chunk responses, finish response)."""
    sizes = sizes or [len(ride["samples"])]
    bodies = R.chunks_of(ride, sizes)
    out = [server.chunk(b, ctx) for b in bodies]
    return out, server.finish(R.finish_of(ride, len(sizes)), ctx)


def status(r):
    return r["body"]["status"]
