"""Links dropped from a browser: A file (a name with an extension, as .pdf or .jpg) is downloaded into the folder; a page becomes an internet shortcut (.url) there."""

from __future__ import annotations

import urllib.parse
import urllib.request
from pathlib import Path

from PySide6.QtCore import QThread, Signal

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


class WebSave(QThread):
    """Downloads links one after another; `done` carries a short message."""

    done = Signal(str)

    def __init__(self, urls: list[str], folder: str) -> None:
        super().__init__()
        self.urls, self.folder = urls, folder

    def run(self) -> None:
        saved, failed = [], 0
        for url in self.urls:
            try:
                if not is_file_link(url):
                    saved.append(save_shortcut(url, self.folder).name)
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
        self.done.emit(text)
