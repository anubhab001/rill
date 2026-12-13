"""Split a large file into parts and merge them again (shared_archive.split and merge): the parts are NAME.001, NAME.002 ... of at most Settings > Archive > Part size (19 MB by default, under the 20 MB that a repository takes), with NAME.parts.json beside them holding the SHA-256 of the whole and of each part. Merging checks every part and the whole first, and never overwrites: the joined file takes a free name."""

from __future__ import annotations

import re
from pathlib import Path

from . import shared_archive
from .operations import Step, free_name

PART = re.compile(r"\.\d{3}$")


def is_part(path: str) -> bool:
    n = Path(path).name
    return bool(PART.search(n)) or n.endswith(".parts.json")


def manifest_of(path: str) -> Path:
    p = Path(path)
    return p if p.name.endswith(".parts.json") else p.with_name(PART.sub("", p.name) + ".parts.json")


def split(path: str, part_mb: float) -> Step:
    """Cuts the file; the Step lets Undo remove the parts and Redo cut again."""
    src = Path(path)
    if not src.is_file():
        raise OSError(f"{src.name} is not a file")
    parts = shared_archive.split(src, part_mb)
    pairs = [(str(src), str(p)) for p in parts] + [(str(src), str(manifest_of(str(parts[0]))))]
    return Step("split", pairs, f"{part_mb:g}")


def merge(path: str) -> Step:
    """Joins the parts named by the manifest (or by any part) beside it, into a name that is free."""
    m = manifest_of(path)
    if not m.is_file():
        raise OSError(f"no manifest beside {Path(path).name}")
    import json

    try:
        name = json.loads(m.read_text(encoding="utf-8"))["name"]
    except (OSError, ValueError, KeyError) as exc:
        raise OSError(f"{m.name} is not usable") from exc
    out = free_name(m.with_name(shared_archive.safe_name(name)))
    shared_archive.merge(m, out)
    return Step("merge", [(str(m), str(out))])
