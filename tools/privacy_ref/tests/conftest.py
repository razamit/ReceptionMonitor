import json
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT))


@pytest.fixture(scope="session")
def params():
    return json.loads((REPO / "schema" / "params.json").read_text())
