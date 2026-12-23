"""Run a review script against another geometry version, without switching LATEST.

    tools/privacy_ref/.venv/bin/python docs/reports/W02-tests/with_geometry.py \
        [--version V] [--underground STATION] SCRIPT [arguments of the script]

The trace kit of the W04 round 3 review (rt.py) loads the version named in
schema/geometry/LATEST. This wrapper answers that one read with V. --underground sets the
flag of a station in the loaded bundle, to try a flag no geometry version has.
"""
from __future__ import annotations

import argparse
import pathlib
import runpy
import sys

REPO = pathlib.Path(__file__).resolve().parents[3]
LATEST = REPO / "schema" / "geometry" / "LATEST"
sys.path.insert(0, str(REPO / "tools" / "privacy_ref"))

from privacy_ref.geo import Bundle  # noqa: E402


def use(version=None, underground=()):
    """Patch the two loads of this process. Call it before rt is imported."""
    if version:
        read_text = pathlib.Path.read_text
        pathlib.Path.read_text = lambda self, *a, **kw: (
            version + "\n" if self == LATEST else read_text(self, *a, **kw))
    if underground:
        from_json = Bundle.from_json

        def flagged(b):
            ids = {st["id"] for st in b["stations"]}
            assert ids >= set(underground), underground
            b = dict(b, stations=[dict(st, underground=st["underground"] or st["id"] in underground)
                                  for st in b["stations"]])
            return from_json(b)

        Bundle.from_json = staticmethod(flagged)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--version")
    ap.add_argument("--underground", action="append", default=[])
    ap.add_argument("script")
    ap.add_argument("args", nargs=argparse.REMAINDER)
    a = ap.parse_args()
    use(a.version, a.underground)
    script = pathlib.Path(a.script).resolve()
    sys.path.insert(0, str(script.parent))
    sys.argv = [str(script)] + a.args
    print(f"geometry {a.version or LATEST.read_text().strip()}, extra underground flags: "
          f"{', '.join(a.underground) or 'none'}", flush=True)
    runpy.run_path(str(script), run_name="__main__")


if __name__ == "__main__":
    main()
