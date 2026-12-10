"""Metadata taken out of a file that leaves a private window (the copy only; the original is never touched). Pure Python: JPEG, PNG and WebP pictures, Word, Excel and PowerPoint files (docx, xlsx, pptx), PDF where pypdf is installed, MP3 and FLAC sound. A format not known is left as it is, and the result says so."""

from __future__ import annotations

import logging
import os
import random
import time
from datetime import datetime, timedelta
import struct
import zipfile
from pathlib import Path

log = logging.getLogger("rill.scrub")

UNKNOWN = "unknown format"


def _write_atomic(path: Path, data: bytes) -> None:
    tmp = path.with_name(path.name + ".scrub")
    tmp.write_bytes(data)
    os.replace(tmp, path)


def _jpeg(data: bytes) -> tuple[bytes, list[str]]:
    """Segments APP1 (Exif, XMP), APP13 (IPTC, Photoshop), other APPn but APP0 and APP2 (the color profile), and comments are left out."""
    if data[:2] != b"\xff\xd8":
        return data, []
    out = [b"\xff\xd8"]
    removed: list[str] = []
    i = 2
    while i + 4 <= len(data):
        if data[i] != 0xFF:
            break
        marker = data[i + 1]
        if marker == 0xDA:  # start of scan: the rest is the picture
            out.append(data[i:])
            return b"".join(out), removed
        if marker in (0x01,) or 0xD0 <= marker <= 0xD9:
            out.append(data[i:i + 2])
            i += 2
            continue
        size = struct.unpack(">H", data[i + 2:i + 4])[0]
        seg = data[i:i + 2 + size]
        name = None
        if marker == 0xE1:
            name = "XMP" if seg[4:33].startswith(b"http://ns.adobe.com/xap") else "Exif"
        elif marker == 0xED:
            name = "IPTC"
        elif marker == 0xFE:
            name = "comment"
        elif 0xE3 <= marker <= 0xEF:
            name = f"APP{marker - 0xE0}"
        if name:
            removed.append(name)
        else:
            out.append(seg)
        i += 2 + size
    out.append(data[i:])
    return b"".join(out), removed


_PNG_DROP = {b"tEXt": "text", b"zTXt": "text", b"iTXt": "text (XMP)", b"eXIf": "Exif", b"tIME": "time"}


def _png(data: bytes) -> tuple[bytes, list[str]]:
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        return data, []
    out = [data[:8]]
    removed: list[str] = []
    i = 8
    while i + 8 <= len(data):
        size = struct.unpack(">I", data[i:i + 4])[0]
        kind = data[i + 4:i + 8]
        chunk = data[i:i + 12 + size]
        if kind in _PNG_DROP:
            removed.append(_PNG_DROP[kind])
        else:
            out.append(chunk)
        i += 12 + size
    return b"".join(out), removed


def _webp(data: bytes) -> tuple[bytes, list[str]]:
    if data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return data, []
    body = [data[8:12]]
    removed: list[str] = []
    i = 12
    while i + 8 <= len(data):
        kind = data[i:i + 4]
        size = struct.unpack("<I", data[i + 4:i + 8])[0]
        chunk = data[i:i + 8 + size + (size & 1)]
        if kind in (b"EXIF", b"XMP "):
            removed.append("Exif" if kind == b"EXIF" else "XMP")
        else:
            if kind == b"VP8X" and removed is not None:
                chunk = chunk[:8] + bytes([chunk[8] & ~0x2C]) + chunk[9:]  # the flags for Exif, XMP and animation metadata cleared
            body.append(chunk)
        i += 8 + size + (size & 1)
    payload = b"".join(body)
    return b"RIFF" + struct.pack("<I", len(payload)) + payload, removed


_CORE = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
         b'<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
         b'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
         b'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance"/>')
_APP = (b'<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        b'<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties"/>')


def _office(path: Path) -> list[str]:
    """docProps/core.xml and app.xml emptied, custom.xml and the thumbnail dropped (the other parts as they were)."""
    removed: list[str] = []
    tmp = path.with_name(path.name + ".scrub")
    with zipfile.ZipFile(path) as zin, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = zin.read(item.filename)
            name = item.filename
            if name == "docProps/core.xml":
                removed.append("core properties")
                data = _CORE
            elif name == "docProps/app.xml":
                removed.append("application properties")
                data = _APP
            elif name == "docProps/custom.xml" or name.startswith("docProps/thumbnail"):
                removed.append(name.split("/")[-1])
                continue
            elif name == "[Content_Types].xml" and b"docProps/custom.xml" in data:
                import re

                data = re.sub(rb"<Override[^>]*docProps/custom\.xml[^>]*/>", b"", data)
            elif name == "_rels/.rels":
                import re

                data = re.sub(rb"<Relationship [^>]*(custom-properties|thumbnail)[^>]*/>", b"", data)
            info = zipfile.ZipInfo(name, date_time=(1980, 1, 1, 0, 0, 0))
            info.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(info, data)
    os.replace(tmp, path)
    return removed


def _pdf(path: Path) -> list[str]:
    try:
        from pypdf import PdfReader, PdfWriter
    except ImportError:
        return []
    reader = PdfReader(str(path))
    writer = PdfWriter()
    for page in reader.pages:
        writer.add_page(page)
    removed = []
    if reader.metadata:
        removed.append("Info")
    if reader.trailer["/Root"].get("/Metadata") is not None:
        removed.append("XMP")
    writer.add_metadata({"/Producer": "", "/Creator": "", "/Author": "", "/Title": "", "/Subject": "", "/Keywords": ""})
    tmp = path.with_name(path.name + ".scrub")
    with open(tmp, "wb") as fh:
        writer.write(fh)
    os.replace(tmp, path)
    return removed or ["Info"]


def _mp3(data: bytes) -> tuple[bytes, list[str]]:
    removed: list[str] = []
    if data[:3] == b"ID3" and len(data) >= 10:
        size = (data[6] << 21) | (data[7] << 14) | (data[8] << 7) | data[9]
        data = data[10 + size:]
        removed.append("ID3v2")
    if len(data) >= 128 and data[-128:-125] == b"TAG":
        data = data[:-128]
        removed.append("ID3v1")
    return data, removed


def _flac(data: bytes) -> tuple[bytes, list[str]]:
    if data[:4] != b"fLaC":
        return data, []
    out = [data[:4]]
    removed: list[str] = []
    i = 4
    while i + 4 <= len(data):
        head = data[i]
        last, kind = head & 0x80, head & 0x7F
        size = int.from_bytes(data[i + 1:i + 4], "big")
        block = data[i:i + 4 + size]
        if kind in (4, 6):  # Vorbis comment, picture
            removed.append("tags" if kind == 4 else "picture")
        elif kind in (0, 1, 3):  # stream info, padding, seek table
            out.append(block)
        else:
            out.append(block)
        i += 4 + size
        if last:
            break
    if out and len(out) > 1:
        out[-1] = bytes([out[-1][0] | 0x80]) + out[-1][1:]
    return b"".join(out) + data[i:], removed


_BYTES = {".jpg": _jpeg, ".jpeg": _jpeg, ".png": _png, ".webp": _webp, ".mp3": _mp3, ".flac": _flac}
_OFFICE = {".docx", ".xlsx", ".pptx"}


def scrub_file(path: str | Path) -> tuple[str, list[str]]:
    """Metadata out of the file `path` in place (call it on the copy). Returns (note, what was removed); the note is "metadata removed", "no metadata found" or "unknown format"."""
    p = Path(path)
    ext = p.suffix.lower()
    try:
        if ext in _BYTES:
            data = p.read_bytes()
            new, removed = _BYTES[ext](data)
            if removed:
                _write_atomic(p, new)
        elif ext in _OFFICE:
            removed = _office(p)
        elif ext == ".pdf":
            removed = _pdf(p)
        else:
            return UNKNOWN, []
    except (OSError, ValueError, zipfile.BadZipFile, struct.error) as exc:
        log.warning("%s: metadata not removed (%s)", p.name, exc)
        return "metadata not removed", []
    _drop_streams(p)
    note = "metadata removed" if removed else "no metadata found"
    log.info("%s: %s %s", p.name, note, ", ".join(removed))
    return note, removed


def _drop_streams(p: Path) -> None:
    """Nothing of the source in alternate data streams (Zone.Identifier and others, on Windows)."""
    if os.name != "nt":
        return
    for name in ("Zone.Identifier", "SmartScreen"):
        try:
            os.remove(f"{p}:{name}")
        except OSError:
            pass


def scrub_tree(path: str | Path) -> list[tuple[str, str, list[str]]]:
    """`scrub_file` on `path`, or on every file inside it when it is a folder: a list of (name, note, what was removed)."""
    p = Path(path)
    files = [f for f in p.rglob("*") if f.is_file()] if p.is_dir() else [p]
    return [(f.name, *scrub_file(f)) for f in files]


def summary(notes: list[tuple[str, str, list[str]]]) -> str:
    """The words for the end of a finished copy or move: what was done to the files, in the status line."""
    done = [n for n in notes if n[1] == "metadata removed"]
    if not notes:
        return ""
    if not done:
        return notes[0][1] if len({n[1] for n in notes}) == 1 else "no metadata removed"
    kinds = sorted({k for n in done for k in n[2]})
    text = "metadata removed" + (f" from {len(done)} files" if len(done) > 1 else "") + f": {', '.join(kinds)}"
    other = len(notes) - len(done)
    return text + (f"; {other} left as they are (format not known or nothing found)" if other else "")


# The dates a copy from a private window carries: one choice (Settings), the theme's own where none is chosen.
UNSPECIFIED = 315532800  # 1 January 1980, the date shown as (Unspecified)
RETRO_DATE = "1985-06-15 12:00"  # what the Retro themes use
THEME_DATES = {"Retro Light": ("fixed", RETRO_DATE), "Retro Dark": ("fixed", RETRO_DATE)}
RANGES = {"1980s": ("1980-01-01", "1989-12-31"), "1990s": ("1990-01-01", "1999-12-31"), "2000s": ("2000-01-01", "2009-12-31")}  # and "year": the past 365 days


def _stamp(text: str) -> float:
    """A date or a date and time written as 2001-02-03 or 2001-02-03 04:05 (local time) as a time stamp."""
    text = text.strip()
    for form in ("%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%Y-%m-%d"):
        try:
            return datetime.strptime(text, form).timestamp()
        except ValueError:
            continue
    raise ValueError(f"not a date: {text!r}")


def date_choice(setting, theme_name: str) -> tuple:
    """What a private window gives to the dates of a copy: (mode, value). `setting(key, default)` reads a setting. Modes: "unspecified" (1 January 1980),
    "fixed" (a date and time: private_date_fixed), "random" (a date and time within a range for each file: private_date_range, a name of RANGES, "year" or "from..to"),
    "copy" (the time of the copy), "keep" (the original time of each file). The setting private_dates is None for the theme's own."""
    mode = setting("private_dates", None)
    if mode is None:
        mode, value = THEME_DATES.get(theme_name, ("unspecified", ""))
        return mode, value
    if mode == "fixed":
        return mode, setting("private_date_fixed", None) or RETRO_DATE
    if mode == "random":
        return mode, setting("private_date_range", None) or "1980s"
    return mode, ""


def date_for(choice: tuple, rng=random) -> float:
    """The time stamp one file gets under `choice` (from date_choice); a value that is not a date falls back to the unspecified date."""
    mode, value = choice
    try:
        if mode == "copy":
            return time.time()
        if mode == "fixed":
            return _stamp(value)
        if mode == "random":
            if value == "year":
                end = time.time()
                start = (datetime.now() - timedelta(days=365)).timestamp()
            elif ".." in value:
                a, b = value.split("..", 1)
                start, end = _stamp(a), _stamp(b)
            else:
                a, b = RANGES[value]
                start, end = _stamp(a), _stamp(b) + 86399
            return rng.uniform(min(start, end), max(start, end))
    except (ValueError, KeyError):
        pass
    return float(UNSPECIFIED)
