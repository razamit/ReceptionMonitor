"""Build the rail geometry. Usage: .venv/bin/python build.py [--refresh] [--version V]"""

from __future__ import annotations

import argparse
import json
import sys

from rmgeo import pipeline


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--refresh", action="store_true", help="download the extract again")
    ap.add_argument("--version", help="geometry version, default the newest <extract date>.N")
    ap.add_argument("--stage", type=int, default=3, choices=(1, 2, 3))
    args = ap.parse_args(argv)
    s1 = pipeline.stage1(refresh=args.refresh)
    print(json.dumps({"source": s1.osm["source"], "graph": s1.summary}, indent=2))
    if args.stage == 1:
        return 0
    s2 = pipeline.stage2(s1)
    for w in s2.warnings:
        print("warning:", w)
    if args.stage == 2:
        return 0
    out = pipeline.stage3(s1, s2, version=args.version)
    print("wrote", out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
