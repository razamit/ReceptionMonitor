"""Validate public files against schema/public/v1 (draft 2020-12)."""

import json
import re

from jsonschema import Draft202012Validator
from referencing import Registry, Resource

from export.publicfiles import SCHEMA_DIR


def _load():
    schemas = {p.name.split(".")[0]: json.loads(p.read_text()) for p in SCHEMA_DIR.glob("*.schema.json")}
    reg = Registry().with_resources((s["$id"], Resource.from_contents(s)) for s in schemas.values())
    return {k: Draft202012Validator(s, registry=reg) for k, s in schemas.items()}


VALIDATORS = _load()


def schema_of(key: str):
    if key == "index.json":
        return "index"
    if key == "rides/index.json":
        return "rides_index"
    if re.match(r"^rides/[0-9a-f-]{36}\.json$", key):
        return "ride"
    if key.startswith("segment_stats/"):
        return "segment_stats"
    if key in ("route_stats.json", "tombstones.json", "field_stats.json"):
        return key.split(".")[0]
    return None


def errors(key: str, data: bytes) -> list[str]:
    name = schema_of(key)
    if name is None:
        return []
    return [f"{key}: {e.message[:200]}" for e in VALIDATORS[name].iter_errors(json.loads(data))]
