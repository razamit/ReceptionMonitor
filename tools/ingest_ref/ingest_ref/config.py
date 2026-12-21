"""The model's configuration. Keys and values are those of `app.config` (W05 migrations),
so a harness can write the same rows into its database. A few client values come from
`schema/params.json` (`upload`). Tests change a copy with `with_values`."""

from __future__ import annotations

import copy
import json
import re

from .paths import MIGRATIONS, SCHEMA

_INSERT = re.compile(r"\('([a-z0-9_]+)',\s*\$rm_json\$(.*?)\$rm_json\$::jsonb", re.S)
_GEOM = re.compile(r"union all select '([0-9]{4}-[0-9]{2}-[0-9]{2}\.[0-9]{1,3})'\)")


def load_config() -> dict:
    """app.config as the migrations leave it, plus the client values from params.json."""
    cfg = {}
    geoms = []
    for path in sorted(MIGRATIONS.glob("*.sql")):
        text = path.read_text(encoding="utf-8")
        if "app.config" not in text:
            continue
        for key, value in _INSERT.findall(text):
            cfg[key] = json.loads(value)
        geoms += _GEOM.findall(text)
    cfg["accepted_geom_versions"] = sorted(set(cfg.get("accepted_geom_versions", [])) | set(geoms))
    params = json.loads((SCHEMA / "params.json").read_text())
    cfg["client"] = {k: params["upload"][k] for k in (
        "retry_backoff_s", "keep_if_only_429_503_network_days", "give_up_after_other_5xx_days")}
    return cfg


def with_values(cfg: dict, **changes) -> dict:
    """A copy with top level keys replaced. Nested dicts are merged one level deep."""
    out = copy.deepcopy(cfg)
    for k, v in changes.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k].update(v)
        else:
            out[k] = v
    return out
