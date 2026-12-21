"""Fetch the Geofabrik extract and check its MD5 sum."""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

from .paths import PBF_URL, RAW_PBF

USER_AGENT = "ReceptionMonitor-geometry/1 (open source rail geometry pipeline)"


def _get(url: str, dest: Path) -> None:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=600) as resp, open(dest, "wb") as fh:
        while chunk := resp.read(1 << 20):
            fh.write(chunk)


def md5_of(path: Path) -> str:
    h = hashlib.md5()
    with open(path, "rb") as fh:
        while chunk := fh.read(1 << 20):
            h.update(chunk)
    return h.hexdigest()


def download(dest: Path = RAW_PBF, force: bool = False) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    md5_file = dest.with_name(dest.name + ".md5")
    if dest.exists() and not force:
        return dest
    tmp = dest.with_suffix(".part")
    _get(PBF_URL, tmp)
    _get(PBF_URL + ".md5", md5_file)
    expected = md5_file.read_text().split()[0]
    if md5_of(tmp) != expected:
        tmp.unlink()
        raise RuntimeError("MD5 mismatch on the downloaded extract")
    tmp.replace(dest)
    return dest
