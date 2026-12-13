"""Tools on the right-click menu: archives in several formats, checksums (compare with an expected one).
"""

from __future__ import annotations

from pathlib import Path

from . import shared_archive
from .operations import free_name

FORMATS = (("zip", ".zip"), ("tar", ".tar"), ("tar.gz", ".tar.gz"), ("tar.xz", ".tar.xz"), ("tar.bz2", ".tar.bz2"), ("tar.zst", ".tar.zst"), ("7z", ".7z"))
DIGESTS = ("sha256", "sha512", "sha1", "md5")
DIGEST_NAMES = {"sha256": "SHA-256", "sha512": "SHA-512", "sha1": "SHA-1", "md5": "MD5"}


def formats() -> tuple:
    """The formats offered: zip and the tar family always, 7z and tar.zst when their packages are installed."""
    have = shared_archive.supported()
    return tuple((label, ext) for label, ext in FORMATS if label in ("zip", "tar", "tar.gz", "tar.xz", "tar.bz2") or have.get(label, False))


def compress(paths: list[str], fmt: str = "zip") -> Path:
    """An archive of `paths` beside the first, named after it; links are skipped (shared_archive.compress)."""
    first = Path(paths[0])
    ext = dict(FORMATS)[fmt]
    base = first.name if first.is_dir() else first.stem
    dest = free_name(first.parent / (base + ext))
    try:
        shared_archive.compress(list(paths), dest, fmt)
    except shared_archive.ArchiveError as exc:
        raise OSError(str(exc)) from exc
    return dest


def digest(path: str, algo: str = "sha256", chunk: int = 1 << 20) -> str:
    return shared_archive.digest(path, algo)


def algo_for(expected: str) -> str | None:
    """The kind of digest a hexadecimal string is, from its length."""
    e = expected.strip().lower()
    if not e or any(c not in "0123456789abcdef" for c in e):
        return None
    return {64: "sha256", 128: "sha512", 40: "sha1", 32: "md5"}.get(len(e))


_known: dict[tuple, str] = {}


def matches(path: str, expected: str) -> bool:
    """Whether the file's digest is `expected` (its kind told by its length);
    digests are kept until the file changes."""
    algo = algo_for(expected)
    p = Path(path)
    if algo is None or not p.is_file():
        return False
    st = p.stat()
    if st.st_size > 2 << 30:
        return False
    key = (str(p), st.st_mtime, st.st_size, algo)
    if key not in _known:
        try:
            _known[key] = digest(str(p), algo)
        except OSError:
            return False
    return _known[key] == expected.strip().lower()
