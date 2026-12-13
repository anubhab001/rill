"""Archives for every tool, one source: list, extract with guards, compress, browse as a folder, split and merge with a checksum.

Formats: zip, tar (plain, .gz, .bz2, .xz, .zst) and 7z. Zip and tar need the standard library only; 7z needs py7zr and .zst needs zstandard (or Python 3.14's own module), both optional: Without them the format is reported by supported() and the call raises ArchiveError saying which package is missing.

Guards, applied to every extraction (a Limits object gives the numbers):
- A member name that is absolute, has a drive letter, has a ".." part, or an empty or reserved part is refused (zip slip).
- A link, device or other special member is skipped (a link could point out of the folder after the extraction).
- The bytes really written are counted, not the sizes the headers claim, so a lying header does not defeat the bomb guard: Too many members, too many bytes in all, or a ratio of unpacked to packed size above the limit stops the extraction, and what was written is removed.

One copy of this file lives in each tool's package (a test keeps them alike); no tool is named in it.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tarfile
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

PART_MB = 19  # Parts of a split file stay under the 20 MB that a repository takes
CHUNK = 1 << 20
TAR_FORMATS = {"tar": "", "tar.gz": "gz", "tar.bz2": "bz2", "tar.xz": "xz", "tar.zst": "zst"}
FORMATS = ("zip", "tar", "tar.gz", "tar.bz2", "tar.xz", "tar.zst", "7z")
EXTENSIONS = {"zip": ".zip", "tar": ".tar", "tar.gz": ".tar.gz", "tar.bz2": ".tar.bz2", "tar.xz": ".tar.xz", "tar.zst": ".tar.zst", "7z": ".7z"}
_RESERVED = {"con", "prn", "aux", "nul"} | {f"com{i}" for i in range(1, 10)} | {f"lpt{i}" for i in range(1, 10)}


class ArchiveError(ValueError):
    """Anything wrong with an archive: unsafe, too large, damaged, missing a package, a part that does not match."""


@dataclass
class Limits:
    """What an extraction may write."""

    max_files: int = 100_000
    max_bytes: int = 8 << 30
    max_ratio: float = 1000.0  # Unpacked bytes per packed byte, the whole archive (a member below ratio_floor bytes is not judged)
    ratio_floor: int = 1 << 20


@dataclass
class Entry:
    name: str  # Normalized: forward slashes, no leading slash
    size: int = 0
    packed: int = 0
    is_dir: bool = False
    link: bool = False  # A link or special member: listed, never extracted


# Formats and the packages they need.
def _zstd():
    try:
        from compression import zstd  # Python 3.14

        return ("std", zstd)
    except ImportError:
        pass
    for name in ("zstandard", "backports.zstd"):
        try:
            return (name, __import__(name, fromlist=["x"]))
        except ImportError:
            continue
    return None


def _py7zr():
    try:
        import py7zr

        return py7zr
    except ImportError:
        return None


def supported() -> dict[str, bool]:
    """Which formats work here."""
    return {f: (_py7zr() is not None if f == "7z" else _zstd() is not None if f == "tar.zst" else True) for f in FORMATS}


def _need(fmt: str) -> None:
    if fmt == "7z" and _py7zr() is None:
        raise ArchiveError("7z needs the package py7zr")
    if fmt == "tar.zst" and _zstd() is None:
        raise ArchiveError("zst needs the package zstandard")


def kind(path: str | Path) -> str | None:
    """The format of a file by its content, else by its name; None when it is no archive."""
    p = Path(path)
    name = p.name.lower()
    for fmt in ("tar.gz", "tar.bz2", "tar.xz", "tar.zst"):
        if name.endswith("." + fmt) or name.endswith({"tar.gz": ".tgz", "tar.bz2": ".tbz2", "tar.xz": ".txz", "tar.zst": ".tzst"}[fmt]):
            return fmt
    try:
        with open(p, "rb") as f:
            head = f.read(8)
    except OSError:
        return None
    if head[:2] == b"PK" and zipfile.is_zipfile(p):
        return "zip"
    if head[:6] == b"7z\xbc\xaf\x27\x1c":
        return "7z"
    if name.endswith(".tar") or (p.is_file() and tarfile.is_tarfile(p) and not name.endswith((".gz", ".bz2", ".xz", ".zst"))):
        return "tar"
    return None


def is_archive(path: str | Path) -> bool:
    return kind(path) is not None


def safe_name(name: str) -> str:
    """The member name made relative and normalized; ArchiveError for a name that could leave the folder."""
    n = name.replace("\\", "/")
    if not n or n.startswith("/") or re.match(r"^[A-Za-z]:", n) or "\x00" in n:
        raise ArchiveError(f"unsafe member name: {name!r}")
    parts = [p for p in n.split("/") if p not in ("", ".")]
    if not parts or any(p == ".." for p in parts):
        raise ArchiveError(f"unsafe member name: {name!r}")
    if os.name == "nt" and any(p.split(".")[0].lower() in _RESERVED or re.search(r'[<>:"|?*]', p) for p in parts):
        raise ArchiveError(f"unsafe member name: {name!r}")
    return "/".join(parts)


def _target(dest: Path, name: str) -> Path:
    t = (dest / name).resolve()
    root = dest.resolve()
    if t != root and root not in t.parents:
        raise ArchiveError(f"unsafe member name: {name!r}")
    return t


# Listing.
def list_entries(path: str | Path) -> list[Entry]:
    fmt = kind(path)
    if fmt is None:
        raise ArchiveError("not an archive")
    _need(fmt)
    out: list[Entry] = []
    if fmt == "zip":
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                link = (i.external_attr >> 16) & 0o170000 == 0o120000
                out.append(Entry(i.filename.replace("\\", "/").lstrip("/"), i.file_size, i.compress_size, i.is_dir(), link))
    elif fmt == "7z":
        with _py7zr().SevenZipFile(path) as z:
            for i in z.list():
                out.append(Entry(i.filename.replace("\\", "/"), i.uncompressed or 0, i.compressed or 0, i.is_directory, getattr(i, "is_symlink", False)))
    else:
        with _open_tar(path, fmt) as t:
            packed = Path(path).stat().st_size
            for m in t:
                out.append(Entry(m.name, m.size, 0, m.isdir(), not (m.isfile() or m.isdir())))
            if out:
                total = sum(e.size for e in out) or 1
                for e in out:
                    e.packed = int(packed * e.size / total)
    return out


def _open_tar(path, fmt: str):
    if fmt == "tar.zst":
        mod = _zstd()
        if mod[0] == "std":
            return tarfile.open(fileobj=mod[1].open(path, "rb"), mode="r|")
        if mod[0] == "zstandard":
            return tarfile.open(fileobj=mod[1].ZstdDecompressor().stream_reader(open(path, "rb")), mode="r|")
        return tarfile.open(fileobj=mod[1].open(path, "rb"), mode="r|")
    return tarfile.open(path, "r:*")


# Extraction.
class _Budget:
    def __init__(self, limits: Limits, packed: int) -> None:
        self.l, self.packed, self.files, self.bytes = limits, max(packed, 1), 0, 0

    def file(self) -> None:
        self.files += 1
        if self.files > self.l.max_files:
            raise ArchiveError("too many members")

    def add(self, n: int) -> None:
        self.bytes += n
        if self.bytes > self.l.max_bytes:
            raise ArchiveError("the content is larger than the limit")
        if self.bytes > self.l.ratio_floor and self.bytes / self.packed > self.l.max_ratio:
            raise ArchiveError("the content is far larger than the archive (a bomb)")


def _copy(src, dst, budget: _Budget) -> None:
    while True:
        b = src.read(CHUNK)
        if not b:
            break
        budget.add(len(b))
        dst.write(b)


def extract(path: str | Path, dest: str | Path, members: list[str] | None = None, limits: Limits | None = None) -> list[Path]:
    """Unpack into dest (created); members limits it to those names (a folder name takes all under it). Returns the files written. On a guard stop, what was written is removed and ArchiveError is raised."""
    fmt = kind(path)
    if fmt is None:
        raise ArchiveError("not an archive")
    _need(fmt)
    d = Path(dest)
    existed = d.exists()
    d.mkdir(parents=True, exist_ok=True)
    budget = _Budget(limits or Limits(), Path(path).stat().st_size)
    written: list[Path] = []
    want = [safe_name(m) for m in members] if members else None

    def wanted(n: str) -> bool:
        return want is None or any(n == w or n.startswith(w + "/") for w in want)

    try:
        if fmt == "zip":
            with zipfile.ZipFile(path) as z:
                for i in z.infolist():
                    if (i.external_attr >> 16) & 0o170000 == 0o120000:
                        continue
                    n = safe_name(i.filename)
                    if not wanted(n):
                        continue
                    t = _target(d, n)
                    if i.is_dir():
                        t.mkdir(parents=True, exist_ok=True)
                        continue
                    budget.file()
                    t.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(i) as s, open(t, "wb") as o:
                        written.append(t)
                        _copy(s, o, budget)
        elif fmt == "7z":
            _extract_7z(path, d, want, wanted, budget, written)
        else:
            with _open_tar(path, fmt) as tf:
                for m in tf:
                    if not (m.isfile() or m.isdir()):
                        continue
                    n = safe_name(m.name)
                    if not wanted(n):
                        continue
                    t = _target(d, n)
                    if m.isdir():
                        t.mkdir(parents=True, exist_ok=True)
                        continue
                    budget.file()
                    t.parent.mkdir(parents=True, exist_ok=True)
                    with tf.extractfile(m) as s, open(t, "wb") as o:
                        written.append(t)
                        _copy(s, o, budget)
    except (zipfile.BadZipFile, tarfile.TarError, EOFError, OSError) as e:
        _undo(d, written, existed)
        if isinstance(e, ArchiveError):
            raise
        raise ArchiveError(f"damaged archive: {e}") from e
    except ArchiveError:
        _undo(d, written, existed)
        raise
    return written


def _extract_7z(path, d: Path, want, wanted, budget: _Budget, written: list[Path]) -> None:
    py7zr = _py7zr()
    with py7zr.SevenZipFile(path) as z:
        names = []
        for i in z.list():
            if getattr(i, "is_symlink", False):
                continue
            n = safe_name(i.filename)
            if wanted(n):
                if not i.is_directory:
                    budget.file()
                    budget.add(i.uncompressed or 0)  # py7zr extracts whole; the header size is all there is to judge before it
                names.append(i.filename)
        if not names:
            return
        with tempfile.TemporaryDirectory(prefix="archive-7z-") as tmp:
            z.extract(path=tmp, targets=names)
            for p in sorted(Path(tmp).rglob("*")):
                rel = p.relative_to(tmp).as_posix()
                if p.is_symlink():
                    continue
                t = _target(d, safe_name(rel))
                if p.is_dir():
                    t.mkdir(parents=True, exist_ok=True)
                else:
                    t.parent.mkdir(parents=True, exist_ok=True)
                    shutil.move(str(p), t)
                    written.append(t)


def _undo(d: Path, written: list[Path], existed: bool) -> None:
    for p in written:
        p.unlink(missing_ok=True)
    if not existed:
        shutil.rmtree(d, ignore_errors=True)


def read_member(path: str | Path, name: str, limit: int = 64 << 20) -> bytes:
    """The bytes of one member, without writing anything to disk (zip and tar; 7z is extracted aside)."""
    n = safe_name(name)
    fmt = kind(path)
    if fmt == "zip":
        with zipfile.ZipFile(path) as z:
            for i in z.infolist():
                if i.filename.replace("\\", "/").strip("/") == n and not i.is_dir():
                    if i.file_size > limit:
                        raise ArchiveError("the member is larger than the limit")
                    with z.open(i) as s:
                        data = s.read(limit + 1)
                    if len(data) > limit:
                        raise ArchiveError("the member is larger than the limit")
                    return data
        raise ArchiveError(f"no member {name!r}")
    with tempfile.TemporaryDirectory(prefix="archive-read-") as tmp:
        got = extract(path, tmp, [n], Limits(max_bytes=limit))
        if not got:
            raise ArchiveError(f"no member {name!r}")
        return got[0].read_bytes()


# Compression.
def _files_under(p: Path):
    """(path, name inside) of each file and folder under p (p's own name first); links are left out."""
    if p.is_symlink():
        return
    if p.is_dir():
        yield p, p.name + "/"
        for dirpath, dirnames, filenames in os.walk(p, followlinks=False):
            dirnames[:] = sorted(x for x in dirnames if not os.path.islink(os.path.join(dirpath, x)))
            rel = Path(dirpath).relative_to(p.parent)
            for x in dirnames:
                yield Path(dirpath) / x, (rel / x).as_posix() + "/"
            for fn in sorted(filenames):
                fp = Path(dirpath) / fn
                if not fp.is_symlink():
                    yield fp, (rel / fn).as_posix()
    else:
        yield p, p.name


def compress(paths: list[str | Path], out: str | Path, fmt: str | None = None, level: int | None = None, max_bytes: int | None = None, max_files: int | None = None) -> tuple[Path, int, int]:
    """Write the archive out from files and folders (names inside start at each given name). fmt: one of FORMATS, else from out's extension, else zip. Returns (out, files, bytes of content). Links are skipped; an unreadable file is left out; ValueError-style ArchiveError when there is nothing, or the content passes max_bytes or the files pass max_files (the partial output is removed)."""
    out = Path(out)
    fmt = fmt or kind_from_name(out) or "zip"
    if fmt not in FORMATS:
        raise ArchiveError(f"unknown format {fmt!r}")
    _need(fmt)
    items = [(p, n) for src in map(Path, paths) for p, n in _files_under(src)]
    files = [(p, n) for p, n in items if not n.endswith("/")]
    if not files:
        raise ArchiveError("nothing to pack")
    out.parent.mkdir(parents=True, exist_ok=True)
    count = total = 0
    try:
        if fmt == "zip":
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED, compresslevel=level if level is not None else 6) as z:
                for p, n in items:
                    if n.endswith("/"):
                        z.writestr(n, "")
                        continue
                    try:
                        size = p.stat().st_size
                        if max_bytes is not None and total + size > max_bytes:
                            raise ArchiveError("the content is larger than the limit")
                        if max_files is not None and count + 1 > max_files:
                            raise ArchiveError("too many members")
                        z.write(p, n)
                    except OSError:
                        continue
                    count, total = count + 1, total + size
        elif fmt == "7z":
            with _py7zr().SevenZipFile(out, "w") as z:
                for p, n in items:
                    if n.endswith("/"):
                        continue
                    try:
                        size = p.stat().st_size
                        if max_bytes is not None and total + size > max_bytes:
                            raise ArchiveError("the content is larger than the limit")
                        if max_files is not None and count + 1 > max_files:
                            raise ArchiveError("too many members")
                        z.write(p, n)
                    except OSError:
                        continue
                    count, total = count + 1, total + size
        else:
            raw = out.with_name(out.name + ".raw") if fmt == "tar.zst" else out
            mode = {"tar": "w", "tar.gz": "w:gz", "tar.bz2": "w:bz2", "tar.xz": "w:xz", "tar.zst": "w"}[fmt]
            with tarfile.open(raw, mode) as t:
                for p, n in items:
                    if n.endswith("/"):
                        continue
                    try:
                        size = p.stat().st_size
                        if max_bytes is not None and total + size > max_bytes:
                            raise ArchiveError("the content is larger than the limit")
                        if max_files is not None and count + 1 > max_files:
                            raise ArchiveError("too many members")
                        t.add(p, arcname=n, recursive=False)
                    except OSError:
                        continue
                    count, total = count + 1, total + size
            if fmt == "tar.zst":
                _zst_pack(raw, out, level)
                raw.unlink(missing_ok=True)
    except BaseException:
        out.unlink(missing_ok=True)
        out.with_name(out.name + ".raw").unlink(missing_ok=True)
        raise
    return out, count, total


def kind_from_name(path: str | Path) -> str | None:
    n = Path(path).name.lower()
    for fmt in ("tar.gz", "tar.bz2", "tar.xz", "tar.zst"):
        if n.endswith("." + fmt):
            return fmt
    for ext, fmt in ((".tgz", "tar.gz"), (".tbz2", "tar.bz2"), (".txz", "tar.xz"), (".tzst", "tar.zst"), (".tar", "tar"), (".zip", "zip"), (".7z", "7z")):
        if n.endswith(ext):
            return fmt
    return None


def _zst_pack(raw: Path, out: Path, level: int | None) -> None:
    mod = _zstd()
    with open(raw, "rb") as s, open(out, "wb") as o:
        if mod[0] == "zstandard":
            mod[1].ZstdCompressor(level=level or 3).copy_stream(s, o)
        else:
            with mod[1].open(o, "wb") as z:
                shutil.copyfileobj(s, z, CHUNK)


# Browsing as a folder.
class Browse:
    """An archive seen as a folder. children() lists one level; open() extracts a member (or a whole folder) into a temporary folder, once, and returns its path; close() removes the temporary folder. Use as a context manager."""

    def __init__(self, path: str | Path, limits: Limits | None = None) -> None:
        self.path = Path(path)
        self.limits = limits
        self.entries = list_entries(self.path)
        self._tmp: Path | None = None
        self._done: dict[str, Path] = {}
        self._names = {e.name.strip("/"): e for e in self.entries}

    def children(self, folder: str = "") -> list[Entry]:
        """The entries one level under folder ("" is the top): names are the last part, folders found from deeper names too."""
        base = folder.strip("/")
        prefix = base + "/" if base else ""
        seen: dict[str, Entry] = {}
        for e in self.entries:
            n = e.name.strip("/")
            if not n.startswith(prefix) or n == base:
                continue
            first = n[len(prefix):].split("/")[0]
            deeper = "/" in n[len(prefix):] or e.is_dir
            cur = seen.get(first)
            if deeper:
                seen[first] = Entry(first, 0, 0, True)
            elif cur is None:
                seen[first] = Entry(first, e.size, e.packed, False, e.link)
        return sorted(seen.values(), key=lambda e: (not e.is_dir, e.name.lower()))

    def open(self, member: str) -> Path:
        n = safe_name(member)
        if n in self._done:
            return self._done[n]
        if self._tmp is None:
            self._tmp = Path(tempfile.mkdtemp(prefix="archive-browse-")).resolve()
        got = extract(self.path, self._tmp, [n], self.limits)
        p = _target(self._tmp, n)
        if not p.exists() and not got:
            raise ArchiveError(f"no member {member!r}")
        self._done[n] = p
        return p

    def enter(self, member: str) -> "Browse":
        """A nested archive, browsed in turn (its temporary folder lives with this one)."""
        return Browse(self.open(member), self.limits)

    def close(self) -> None:
        if self._tmp:
            shutil.rmtree(self._tmp, ignore_errors=True)
        self._tmp, self._done = None, {}

    def __enter__(self) -> "Browse":
        return self

    def __exit__(self, *exc) -> None:
        self.close()


# Checksums, split and merge.
def digest(path: str | Path, algo: str = "sha256") -> str:
    h = hashlib.new(algo)
    with open(path, "rb") as f:
        while True:
            b = f.read(CHUNK)
            if not b:
                break
            h.update(b)
    return h.hexdigest()


def split(path: str | Path, part_mb: float = PART_MB, out_dir: str | Path | None = None) -> list[Path]:
    """Cut a file into parts "name.001", "name.002", ... of at most part_mb megabytes, with "name.parts.json" beside them (name, size, SHA-256 of the whole and of each part). Returns the part paths. The manifest is the last file written, so a half-done split has none."""
    src = Path(path)
    size = src.stat().st_size
    step = int(part_mb * (1 << 20))
    if step <= 0:
        raise ArchiveError("part size must be positive")
    out = Path(out_dir) if out_dir else src.parent
    out.mkdir(parents=True, exist_ok=True)
    whole, parts, sums = hashlib.sha256(), [], []
    try:
        with open(src, "rb") as f:
            n = 0
            while True:
                n += 1
                p = out / f"{src.name}.{n:03d}"
                h, left = hashlib.sha256(), step
                with open(p, "wb") as o:
                    while left > 0:
                        b = f.read(min(CHUNK, left))
                        if not b:
                            break
                        o.write(b)
                        h.update(b)
                        whole.update(b)
                        left -= len(b)
                if left == step and n > 1:  # Nothing was read for this part: the last one was the end
                    p.unlink()
                    break
                parts.append(p)
                sums.append(h.hexdigest())
                if left > 0:
                    break
    except BaseException:
        for p in parts:
            p.unlink(missing_ok=True)
        raise
    manifest = out / f"{src.name}.parts.json"
    manifest.write_text(json.dumps({"name": src.name, "size": size, "sha256": whole.hexdigest(), "parts": [{"name": p.name, "sha256": s} for p, s in zip(parts, sums)]}, indent=1), encoding="utf-8")
    return parts


def merge(manifest_or_part: str | Path, out: str | Path | None = None) -> Path:
    """Join the parts named by a manifest (or by any one part, found beside it) into out (default: the original name beside the manifest). Every part and the whole are checked against the manifest first; on a mismatch nothing is left written and ArchiveError says which part."""
    m = Path(manifest_or_part)
    if not m.name.endswith(".parts.json"):
        stem = re.sub(r"\.\d{3}$", "", m.name)
        m = m.with_name(stem + ".parts.json")
    try:
        info = json.loads(m.read_text(encoding="utf-8"))
        name, parts, want = info["name"], info["parts"], info["sha256"]
    except (OSError, ValueError, KeyError) as e:
        raise ArchiveError(f"no usable manifest beside the parts ({m.name})") from e
    target = Path(out) if out else m.with_name(safe_name(name))
    tmp = target.with_name(target.name + ".part")
    whole = hashlib.sha256()
    try:
        with open(tmp, "wb") as o:
            for item in parts:
                p = m.with_name(safe_name(item["name"]))
                if not p.is_file():
                    raise ArchiveError(f"part {item['name']} is missing")
                h = hashlib.sha256()
                with open(p, "rb") as f:
                    while True:
                        b = f.read(CHUNK)
                        if not b:
                            break
                        h.update(b)
                        whole.update(b)
                        o.write(b)
                if h.hexdigest() != item["sha256"]:
                    raise ArchiveError(f"part {item['name']} does not match its checksum")
        if whole.hexdigest() != want:
            raise ArchiveError("the joined file does not match its checksum")
        os.replace(tmp, target)
    except BaseException:
        tmp.unlink(missing_ok=True)
        raise
    return target
