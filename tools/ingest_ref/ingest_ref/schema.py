"""JSON Schema checks with the contract files in schema/v1 (draft 2020-12)."""

from __future__ import annotations

import functools
import json
import re

from jsonschema import Draft202012Validator, FormatChecker, ValidationError, validators
from referencing import Registry, Resource

from .paths import SCHEMA

NAMES = ("common", "ride", "sample", "chunk", "finish", "delete", "response")


def _ecma(pattern: str) -> str:
    """Python's `$` also matches before a final newline; ECMA's (Ajv) and Postgres's do
    not. An unescaped `$` becomes `\\Z` so "SM-S921B\\n" is refused as in Ajv."""
    return re.sub(r"(?<!\\)\$", r"\\Z", pattern)


def _pattern(validator, pattern, instance, schema):
    if validator.is_type(instance, "string") and not re.search(_ecma(pattern), instance):
        yield ValidationError(f"does not match {pattern!r}")


_Validator = validators.extend(Draft202012Validator, {"pattern": _pattern})


@functools.lru_cache(maxsize=None)
def _validators():
    docs = {n: json.loads((SCHEMA / "v1" / f"{n}.schema.json").read_text()) for n in NAMES}
    registry = Registry().with_resources(
        (d["$id"], Resource.from_contents(d)) for d in docs.values())
    return {n: _Validator(d, registry=registry, format_checker=FormatChecker())
            for n, d in docs.items()}


def valid(name: str, instance) -> bool:
    return _validators()[name].is_valid(instance)


def errors(name: str, instance):
    return list(_validators()[name].iter_errors(instance))


@functools.lru_cache(maxsize=None)
def android_only_sample_fields() -> frozenset:
    """Sample fields an iOS ride must not carry: the list in chunk.schema.json."""
    chunk = json.loads((SCHEMA / "v1" / "chunk.schema.json").read_text())
    any_of = chunk["allOf"][0]["then"]["properties"]["samples"]["items"]["not"]["anyOf"]
    return frozenset(a["required"][0] for a in any_of)
