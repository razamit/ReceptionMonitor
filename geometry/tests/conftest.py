import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from rmgeo import pipeline  # noqa: E402


@pytest.fixture(scope="session")
def s1():
    return pipeline.stage1()


@pytest.fixture(scope="session")
def s2(s1):
    return pipeline.stage2(s1)
