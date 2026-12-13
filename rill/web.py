"""Links dropped from a browser: A file (a name with an extension, as .pdf or .jpg) is downloaded into the folder; a page becomes an internet shortcut (.url) there."""

from __future__ import annotations

import urllib.parse
import urllib.request
from pathlib import Path

from PySide6.QtCore import QThread, Signal

from . import shared_peek, shared_pq
from .operations import free_name


def name_for(url: str) -> str:
    """A safe file name from a link: Decoded first, then only the last part, without characters Windows does not allow; never . or ..."""
    path = urllib.parse.unquote(urllib.parse.urlparse(url).path).replace("\\", "/")
    name = path.rsplit("/", 1)[-1]
    name = "".join(c for c in name if c not in '<>:"/\\|?*' and ord(c) >= 32).strip(" .")
    return name or "download"


def is_file_link(url: str) -> bool:
    return "." in name_for(url)


def save_shortcut(url: str, folder: str) -> Path:
    host = urllib.parse.urlparse(url).netloc or "link"
    dest = free_name(Path(folder) / (host + ".url"))
    dest.write_text(f"[InternetShortcut]\nURL={url}\n", encoding="utf-8")
    return dest


class _Response:
    def __init__(self, r) -> None:
        self.r, self.status = r, r.status
        self.headers = {k.lower(): v for k, v in r.headers.items()}

    def read(self, n: int) -> bytes:
        return self.r.read(n)

    def close(self) -> None:
        self.r.close()


def opener(url: str, headers: dict) -> _Response:
    """http and https only; the opener that shared_peek asks through."""
    if urllib.parse.urlparse(url).scheme not in ("http", "https"):
        raise OSError("only http and https")
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0", **headers})
    return _Response(urllib.request.urlopen(req, timeout=30))


def peek_limit_mb() -> int:
    try:
        from . import theme

        s = theme.load_settings()
        return int(s.get("web_max_mb", 200)) if s.get("web_peek", True) else 0
    except Exception:  # noqa: BLE001
        return 0


def _require_pq() -> bool:
    try:
        from . import theme

        return bool(theme.load_settings().get("require_pq", False))
    except Exception:  # noqa: BLE001
        return False


def _opener():
    return opener


def _peek_on() -> bool:
    return peek_limit_mb() > 0


def _too_big(size: int) -> bool:
    return size > peek_limit_mb() << 20


class WebSave(QThread):
    """Downloads links one after another; `done` carries a short message."""

    done = Signal(str)

    def __init__(self, urls: list[str], folder: str) -> None:
        super().__init__()
        self.urls, self.folder = urls, folder

    def run(self) -> None:
        saved, failed, refused, warned, skipped = [], 0, 0, set(), []
        require = _require_pq()
        for url in self.urls:
            try:
                shared_pq.gate(url, require, warn=lambda w: warned.add(w), seen=set())  # one warning, or a refusal when Settings > Security says so
            except shared_pq.PQRequired:
                refused += 1
                continue
            try:
                if not is_file_link(url):
                    saved.append(save_shortcut(url, self.folder).name)
                    continue
                look = shared_peek.peek(url, _opener()) if _peek_on() else None  # type and size from the first bytes, before the whole file
                if look is not None and not look.error and look.size and _too_big(look.size):
                    skipped.append(f"{name_for(url)} ({shared_peek.describe(look)})")
                    continue
                req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
                with urllib.request.urlopen(req, timeout=60) as r:
                    dest = free_name(Path(self.folder) / name_for(url))
                    with open(dest, "wb") as f:
                        while chunk := r.read(1 << 16):
                            f.write(chunk)
                saved.append(dest.name)
            except Exception:
                failed += 1
        text = ("Saved " + ", ".join(saved[:3]) + (f" and {len(saved) - 3} more" if len(saved) > 3 else "")) if saved else ""
        if failed:
            text = (text + "; " if text else "") + f"{failed} could not be downloaded"
        if skipped:
            text = (text + "; " if text else "") + "too large: " + ", ".join(skipped[:3])
        if refused:
            text = (text + "; " if text else "") + f"{refused} refused: not post-quantum"
        if warned:
            text = (text + " " if text else "") + " ".join(sorted(warned))
        self.done.emit(text)
