"""Every value that differs between two geometry versions, in every file.

    python3 docs/reports/W02-tests/diff_versions.py 2026-12-20.2 2026-12-20.3

JSON files are walked value by value and each difference is printed with its path (a list
entry is named by its station, line or segment id). Other files are compared as bytes.
"""
import gzip
import json
import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parents[3] / "schema" / "geometry"


def name(x, i):
    if isinstance(x, dict):
        x = x.get("properties", x)
        for key in ("station_id", "segment_id", "line_id", "line", "id", "route_id"):
            if key in x:
                return str(x[key])
    return str(i)


def walk(a, b, path, out):
    if type(a) is not type(b):
        out.append((path, a, b))
    elif isinstance(a, dict):
        for k in sorted(set(a) | set(b)):
            walk(a.get(k, "(absent)"), b.get(k, "(absent)"), f"{path}/{k}", out)
    elif isinstance(a, list):
        if len(a) != len(b):
            out.append((path, f"{len(a)} entries", f"{len(b)} entries"))
        for i, (x, y) in enumerate(zip(a, b)):
            walk(x, y, f"{path}/{name(x, i)}", out)
    elif a != b:
        out.append((path, a, b))


def main(old, new):
    names = {p.name for v in (old, new) for p in (ROOT / v).iterdir()}
    for f in sorted(names):
        x, y = (ROOT / old / f), (ROOT / new / f)
        if x.read_bytes() == y.read_bytes():
            print(f"{f}: identical bytes")
            continue
        if f.endswith((".json", ".geojson", ".json.gz")):
            read = (lambda p: json.loads(gzip.decompress(p.read_bytes()))) if f.endswith(".gz") \
                else (lambda p: json.loads(p.read_text()))
            out = []
            walk(read(x), read(y), "", out)
            print(f"{f}: {len(out)} values differ")
            for path, a, b in out:
                print(f"    {path}: {str(a)[:70]} -> {str(b)[:70]}")
        else:
            print(f"{f}: other bytes, {len(x.read_bytes())} -> {len(y.read_bytes())}")


main(*sys.argv[1:3])
