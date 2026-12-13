"""A look at a download before it starts, one source for every tool: the type and the size, and a small picture when there is one, from a few bytes and not from the whole file.

peek(url, opener) asks for the first 64 KiB with a Range request (a server that ignores the range answers the whole file, and only the first 64 KiB are read):
- the size comes from Content-Range or Content-Length, the type from Content-Type (and from the first bytes when the server says nothing useful);
- an image header gives the width and the height without the rest of the file; a whole small image is its own thumbnail;
- a web page gives the picture it names for sharing (og:image, twitter:image, link rel image_src) and its title; that picture is fetched with a limit (256 KiB) and kept only when its first bytes are an image header;
- a video or an audio file gives its type and size (a frame is not cut without a decoder; the page's picture serves where the address is a page).

The network is reached through an injected opener, opener(url, headers) giving an object with status, headers (lower-case names), read(n) and close(); the standard library only. A tool decides whether the address may be asked at all (the post-quantum rule) before it calls peek. One copy of this file lives in each tool's package (a test keeps them alike); no tool is named in it.
"""

from __future__ import annotations

import re
import struct
from dataclasses import dataclass
from html import unescape
from urllib.parse import urljoin, urlparse

FIRST = 64 * 1024  # Bytes read of the file itself
THUMB_MAX = 256 * 1024  # The largest picture kept as a thumbnail
KINDS = {"image": "image", "video": "video", "audio": "audio", "text/html": "page", "application/xhtml+xml": "page"}


@dataclass
class Peek:
    url: str
    mime: str = ""
    kind: str = "file"  # image, video, audio, page or file
    size: int = 0  # 0: not told
    width: int = 0
    height: int = 0
    title: str = ""
    thumb: bytes = b""  # The bytes of a small picture, or empty
    thumb_url: str = ""
    ranged: bool = False  # The server answered the range (206)
    error: str = ""


def kind_of(mime: str) -> str:
    m = mime.split(";")[0].strip().lower()
    return KINDS.get(m) or KINDS.get(m.split("/")[0], "file")


def sniff(head: bytes) -> tuple[str, int, int]:
    """(mime, width, height) of an image from its first bytes; ("", 0, 0) when they are no image header that is known."""
    try:
        if head[:8] == b"\x89PNG\r\n\x1a\n" and head[12:16] == b"IHDR":
            w, h = struct.unpack(">II", head[16:24])
            return "image/png", w, h
        if head[:6] in (b"GIF87a", b"GIF89a"):
            w, h = struct.unpack("<HH", head[6:10])
            return "image/gif", w, h
        if head[:2] == b"BM" and len(head) >= 26:
            w, h = struct.unpack("<ii", head[18:26])
            return "image/bmp", abs(w), abs(h)
        if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
            if head[12:16] == b"VP8X":
                return "image/webp", 1 + int.from_bytes(head[24:27], "little"), 1 + int.from_bytes(head[27:30], "little")
            if head[12:16] == b"VP8 ":
                w, h = struct.unpack("<HH", head[26:30])
                return "image/webp", w & 0x3FFF, h & 0x3FFF
            if head[12:16] == b"VP8L":
                bits = int.from_bytes(head[21:25], "little")
                return "image/webp", (bits & 0x3FFF) + 1, ((bits >> 14) & 0x3FFF) + 1
        if head[:2] == b"\xff\xd8":
            i = 2
            while i + 9 < len(head):
                if head[i] != 0xFF:
                    i += 1
                    continue
                marker = head[i + 1]
                if marker in (0xD8, 0x01) or 0xD0 <= marker <= 0xD7:
                    i += 2
                    continue
                (n,) = struct.unpack(">H", head[i + 2:i + 4])
                if marker in (0xC0, 0xC1, 0xC2, 0xC3, 0xC5, 0xC6, 0xC7, 0xC9, 0xCA, 0xCB, 0xCD, 0xCE, 0xCF):
                    h, w = struct.unpack(">HH", head[i + 5:i + 9])
                    return "image/jpeg", w, h
                i += 2 + n
            return "image/jpeg", 0, 0
    except struct.error:
        pass
    return "", 0, 0


_META = re.compile(r"<meta\b[^>]*>", re.I)
_ATTR = re.compile(r"""([a-zA-Z:_-]+)\s*=\s*(?:"([^"]*)"|'([^']*)'|([^\s>]+))""")


def page_info(html: str, base_url: str = "") -> tuple[str, str]:
    """(picture address, title) of a page: og:image, then twitter:image, then link rel image_src; title from og:title or <title>."""
    found: dict[str, str] = {}
    for tag in _META.findall(html[:200_000]):
        a = {k.lower(): unescape(next(x for x in (v1, v2, v3) if x)) if any((v1, v2, v3)) else "" for k, v1, v2, v3 in _ATTR.findall(tag)}
        key = (a.get("property") or a.get("name") or "").lower()
        if key in ("og:image", "og:image:url", "og:image:secure_url", "twitter:image", "twitter:image:src", "og:title") and a.get("content"):
            found.setdefault(key, a["content"])
    pic = next((found[k] for k in ("og:image", "og:image:secure_url", "og:image:url", "twitter:image", "twitter:image:src") if k in found), "")
    if not pic:
        m = re.search(r"""<link\b[^>]*rel\s*=\s*["']image_src["'][^>]*>""", html[:200_000], re.I)
        if m:
            h = re.search(r"""href\s*=\s*["']([^"']+)""", m.group(0), re.I)
            pic = unescape(h.group(1)) if h else ""
    title = found.get("og:title") or ""
    if not title:
        t = re.search(r"<title[^>]*>(.*?)</title>", html[:200_000], re.I | re.S)
        title = unescape(re.sub(r"\s+", " ", t.group(1))).strip() if t else ""
    if pic and base_url:
        pic = urljoin(base_url, pic)
    return (pic if urlparse(pic).scheme in ("http", "https") else ""), title[:200]


def _get(opener, url: str, limit: int, start: int = 0) -> tuple[object, bytes]:
    r = opener(url, {"Range": f"bytes={start}-{start + limit - 1}"})
    try:
        body = b""
        while len(body) < limit:
            b = r.read(min(16384, limit - len(body)))
            if not b:
                break
            body += b
    finally:
        r.close()
    return r, body


def _size(r) -> int:
    cr = r.headers.get("content-range", "")
    m = re.search(r"/(\d+)\s*$", cr)
    if m:
        return int(m.group(1))
    try:
        return int(r.headers.get("content-length", 0) or 0) if r.status != 206 else 0
    except ValueError:
        return 0


def peek(url: str, opener) -> Peek:
    """What the address is, without fetching all of it. Never raises for a network or format problem: the error is in the result."""
    out = Peek(url)
    try:
        r, head = _get(opener, url, FIRST)
    except Exception as e:  # noqa: BLE001  (a refused address or a broken link is an answer)
        out.error = str(e) or e.__class__.__name__
        return out
    if r.status >= 400:
        out.error = f"server answered {r.status}"
        return out
    out.ranged = r.status == 206
    out.size = _size(r)
    mime = r.headers.get("content-type", "").split(";")[0].strip().lower()
    smime, w, h = sniff(head)
    out.mime = smime or mime
    out.kind = kind_of(out.mime)
    if smime:
        out.kind, out.width, out.height = "image", w, h
        if out.size and out.size <= THUMB_MAX and len(head) >= out.size or (not out.size and len(head) < FIRST and len(head) <= THUMB_MAX):
            out.thumb = head
    elif out.kind == "page":
        pic, out.title = page_info(head.decode("utf-8", "replace"), url)
        if pic:
            try:
                r2, body = _get(opener, pic, THUMB_MAX)
                m2, w2, h2 = sniff(body)
                if r2.status < 400 and m2:
                    out.thumb, out.thumb_url, out.width, out.height = body, pic, w2, h2
            except Exception:  # noqa: BLE001  (a page without a usable picture is still a page)
                pass
    return out


def describe(p: Peek) -> str:
    """One line for a list or a message: type, size, dimensions."""
    parts = [p.mime or p.kind]
    if p.width and p.height:
        parts.append(f"{p.width} x {p.height}")
    if p.size:
        parts.append(human(p.size))
    return ", ".join(parts)


def human(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1000 or unit == "GB":
            return f"{n} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1000
    return str(n)
