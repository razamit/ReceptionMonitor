"""Log rule probe for the CI job "Export jobs and reference model": every way a failing
test could put a value into the log. The marker stands for a ride ID. Run with the flags
of ci.yml and grep the output for the marker:

  python -m pytest -v --tb=no -rN probe_leak.py 2>&1 | grep 3f2b8c1e
  python -m pytest -v --tb=no -rN probe_collect_error.py 2>&1 | grep 3f2b8c1e

The files are not named test_*.py, so no suite collects them by accident. Every line that
grep prints is a way past the log rule. out.txt is the run of the re-check."""
import logging
import sys
import warnings

import pytest

RID = "3f2b8c1e-aaaa-4bbb-8ccc-0123456789ab"


def test_assert_value():
    assert RID == "x"


def test_exception_message():
    raise RuntimeError(f"ride {RID} failed")


def test_print_then_fail(capsys):
    print("stdout", RID)
    print("stderr", RID, file=sys.stderr)
    logging.getLogger().error("log %s", RID)
    assert False


def test_warning():
    warnings.warn(f"ride {RID}")


@pytest.fixture
def broken():
    raise RuntimeError(f"fixture {RID}")


def test_fixture_error(broken):
    pass


@pytest.fixture
def broken_teardown():
    yield
    raise RuntimeError(f"teardown {RID}")


def test_teardown_error(broken_teardown):
    pass


def test_skip():
    pytest.skip(f"skip {RID}")


@pytest.mark.xfail(reason=f"xfail {RID}")
def test_xfail():
    assert False


def test_subprocess_stderr():
    import subprocess
    subprocess.run([sys.executable, "-c", f"import sys; print('{RID}', file=sys.stderr)"], check=True)
    assert False


@pytest.mark.parametrize("rid", [RID])
def test_param_id(rid):
    assert True
