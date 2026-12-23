"""Object stores of the export jobs.

- LocalStore: a directory. Keys are relative paths with "/" separators. Writes go to a
  temporary file and are renamed into place, so a reader never sees half a file.
- The private store holds archive/<random>.json.gz and staged/<random>.json.gz. In
  production it is the private Supabase Storage bucket; here it is a local directory.
- The public store holds the files of schema/public/v1. In production it is the R2
  bucket. R2Store is a stub: no account exists (W24 brief), so --r2 stops with an error.
"""

from __future__ import annotations

import gzip
import json
import os
import re
import secrets
from pathlib import Path

OBJECT_KEY = re.compile(r"^(archive|staged)/[0-9a-f]{32}\.json\.gz$")


class LocalStore:
    def __init__(self, root):
        self.root = Path(root)
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, key: str) -> Path:
        if not key or key.startswith("/") or ".." in key.split("/"):
            raise ValueError("bad key")
        return self.root / key

    def put(self, key: str, data: bytes):
        p = self._path(key)
        p.parent.mkdir(parents=True, exist_ok=True)
        tmp = p.with_name(f".{p.name}.tmp")
        tmp.write_bytes(data)
        os.replace(tmp, p)

    def get(self, key: str) -> bytes | None:
        p = self._path(key)
        return p.read_bytes() if p.is_file() else None

    def exists(self, key: str) -> bool:
        return self._path(key).is_file()

    def delete(self, key: str):
        p = self._path(key)
        if p.is_file():
            p.unlink()
        d = p.parent
        while d != self.root and d.is_dir() and not any(d.iterdir()):
            d.rmdir()
            d = d.parent

    def keys(self, prefix: str = "") -> list[str]:
        out = []
        for p in self.root.rglob("*"):
            if p.is_file() and not p.name.startswith("."):
                k = p.relative_to(self.root).as_posix()
                if k.startswith(prefix):
                    out.append(k)
        return sorted(out)

    def purge(self, key: str):
        """CDN cache purge: nothing to do for a local directory."""


class R2Store(LocalStore):
    """Stub for the public R2 bucket and its cache purge. No account exists."""

    def __init__(self, *_args, **_kwargs):  # noqa: D107
        raise NotImplementedError("R2 upload is a stub: no account exists yet")


def new_key(kind: str) -> str:
    return f"{kind}/{secrets.token_hex(16)}.json.gz"


def pack(obj) -> bytes:
    """Private objects: compact JSON, gzip with mtime 0 and no file name."""
    raw = json.dumps(obj, ensure_ascii=False, separators=(",", ":"), sort_keys=True).encode()
    return gzip.compress(raw, mtime=0)


def unpack(data: bytes):
    return json.loads(gzip.decompress(data))
