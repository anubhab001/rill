"""Icon packs: Folder and file pictures other than the system's.

A pack is a folder of pictures (PNG, SVG or ICO): `folder`, `drive`, `file` (any file without a picture of its own) and one per extension (`pdf.png`, `txt.svg`). An optional `aliases.yaml` maps extensions to a picture (`jpg: image`, `docx: doc`). Packs live in the program (`assets/icons`) or in `icon-packs` beside the settings file; any other folder can be chosen.
"""

from __future__ import annotations

import hashlib
import queue
import threading
from pathlib import Path

import yaml
from PySide6.QtCore import QFileInfo, QObject, QStandardPaths, Qt, Signal
from PySide6.QtGui import QIcon, QImage
from PySide6.QtWidgets import QFileIconProvider

_EXTS = (".png", ".svg", ".ico")


def shipped() -> Path:
    return Path(__file__).parent / "assets" / "icons"


def user_packs(config_dir: Path) -> Path:
    return config_dir / "icon-packs"


def packs(config_dir: Path) -> dict[str, Path]:
    """Every pack found: {name: folder}."""
    found = {}
    # Shipped sets only when no folder is given (one's own folder could hold anything and break the look).
    for base in (shipped(),) + ((user_packs(config_dir),) if config_dir else ()):
        if base.is_dir():
            for d in sorted(base.iterdir()):
                if d.is_dir() and any(d.glob("folder.*")):
                    found[d.name.replace("-", " ").title()] = d
    return found


# How much a theme's pack pictures are lightened or darkened (percent; 100 as drawn), the same for every kind of file and for folders. Settings > Look > Icon strength overrides it. Peacock's teal on teal was dull.
THEME_BOOST = {"Peacock": 150, "Ruby": 125, "Iceberg": 115, "Panda": 125, "Temple": 115}


def boost_for(theme_name: str) -> int:
    return THEME_BOOST.get(theme_name, 100)


def boosted(pix, boost: int):
    """The picture lighter (above 100: white laid over it) or darker (below: black), its shape and transparency kept."""
    from PySide6.QtGui import QColor, QPainter

    if boost == 100 or pix.isNull():
        return pix
    p = QPainter(pix)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    c = QColor(255, 255, 255) if boost > 100 else QColor(0, 0, 0)
    c.setAlphaF(min(0.85, (boost - 100) / 100 * 0.8) if boost > 100 else min(0.85, (100 - boost) / 100))
    p.fillRect(pix.rect(), c)
    p.end()
    return pix


def tinted(path: Path, color: str, strength: float = 0.5, boost: int = 100) -> QIcon:
    """A picture drawn over in `color` (half way), its shading and transparency kept: a pack in a theme's colours."""
    from PySide6.QtGui import QColor, QPainter, QPixmap

    pix = QPixmap(str(path))
    if pix.isNull():
        return QIcon(str(path))
    p = QPainter(pix)
    p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    c = QColor(color)
    c.setAlphaF(strength)
    p.fillRect(pix.rect(), c)
    p.end()
    return QIcon(boosted(pix, boost))


def resolve(setting: str | None, theme_name: str) -> tuple[str | None, str | None]:
    """The pack folder and tint in use: one's own choice ("system": none), else the theme's."""
    from . import theme as _theme

    if setting == "system":
        return None, None
    if setting:
        return setting, None
    own = _theme.THEME_ICONS.get(theme_name)
    if not own:
        return None, None
    return str(shipped() / own[0]), own[1]


class _Done(QObject):
    """Carries a finished picture from the worker thread to the main thread (a queued signal)."""

    ready = Signal(tuple, QImage)


def _cache_dir() -> Path | None:
    base = QStandardPaths.writableLocation(QStandardPaths.CacheLocation)
    return Path(base) / "thumbs" if base else None


def _scaled_image(path: str, step: int) -> QImage:
    """A picture decoded at the step's size (the file's header is read first, so a large photograph costs little); null when it cannot be read."""
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImageReader

    reader = QImageReader(path)
    reader.setAutoTransform(True)
    size = reader.size()
    if not size.isValid() or size.width() <= 0:
        return QImage()
    reader.setScaledSize(size.scaled(QSize(step, step), Qt.KeepAspectRatio))
    return reader.read()


def _text_image(head: str, step: int) -> QImage:
    """A small page with the first lines of a text."""
    from PySide6.QtGui import QColor, QFont, QPainter

    k = step / 96
    img = QImage(int(72 * k), int(96 * k), QImage.Format_ARGB32_Premultiplied)
    img.fill(QColor("#fdfdfb"))
    p = QPainter(img)
    p.setPen(QColor("#b8b8b8"))
    p.drawRect(0, 0, img.width() - 1, img.height() - 1)
    f = QFont("Consolas")
    f.setPixelSize(int(7 * k))
    p.setFont(f)
    p.setPen(QColor("#33363b"))
    y = 9 * k
    for line in head.splitlines()[:11]:
        p.drawText(int(4 * k), int(y), line[:22])
        y += 8 * k
    p.end()
    return img


class PackIcons(QFileIconProvider):
    """The system's icons, or a pack's where it has one."""

    def __init__(self) -> None:
        super().__init__()
        self._pack: Path | None = None
        self._cache: dict[str, QIcon | None] = {}
        self._aliases: dict[str, str] = {}
        self.thumbnails = True
        self._thumbs: dict[tuple, QIcon] = {}
        # Thumbnails are made in the background: a request is queued (the latest first, as the rows in view are asked for last), a worker thread decodes it, and the main thread turns the image into an icon and tells whoever asked (`on_thumbs`, called with the paths).
        self._pending: set[tuple] = set()
        self._pdf_wait: set[tuple] = set()
        self._queue: queue.LifoQueue = queue.LifoQueue()
        self._generation = 0
        self._worker: threading.Thread | None = None
        self._done = _Done()
        self._done.ready.connect(self._arrived)
        self._arrived_paths: list[str] = []
        self.on_thumbs = None
        self.disk_cache = True

    def set_pack(self, folder: str | Path | None, tint: str | None = None) -> None:
        """A folder of pictures (None: the system's), each tinted toward `tint` (a theme's colour) when given."""
        self._pack = Path(folder) if folder and Path(folder).is_dir() else None
        self._tint = tint
        self._cache.clear()
        self._aliases = {}
        if self._pack and (self._pack / "aliases.yaml").is_file():
            try:
                self._aliases = {str(k).lower(): str(v) for k, v in (yaml.safe_load((self._pack / "aliases.yaml").read_text(encoding="utf-8")) or {}).items()}
            except (yaml.YAMLError, OSError, AttributeError):
                self._aliases = {}

    def pack(self) -> Path | None:
        return self._pack

    def _picture(self, name: str) -> QIcon | None:
        if name not in self._cache:
            path = next((self._pack / (name + e) for e in _EXTS if (self._pack / (name + e)).is_file()), None)
            boost = int(getattr(self, "boost", 100))
            if path is None:
                self._cache[name] = None
            elif getattr(self, "_tint", None):
                self._cache[name] = tinted(path, self._tint, boost=boost)
            elif boost != 100:
                from PySide6.QtGui import QPixmap

                self._cache[name] = QIcon(boosted(QPixmap(str(path)), boost))
            else:
                self._cache[name] = QIcon(str(path))
        return self._cache[name]

    PICTURES = ("png", "jpg", "jpeg", "gif", "bmp", "webp")

    # The size thumbnails are made at: 96 px, and in steps above it as the icons grow (192, 384), so a large icon is not a small picture stretched.
    STEP = 96

    @staticmethod
    def step_for(px: int) -> int:
        return 96 if px <= 96 else (192 if px <= 192 else 384)

    @staticmethod
    def _kind(info: QFileInfo) -> str | None:
        """What kind of thumbnail a file gets (None: none)."""
        ext = info.suffix().lower()
        if ext in PackIcons.TEXT_THUMBS and info.size() < 50 * 1024 * 1024:
            return "text"
        if ext == "pdf" and info.size() <= 80 * 1024 * 1024:
            return "pdf"
        if ext in PackIcons.PICTURES and info.size() <= 40 * 1024 * 1024:
            return "picture"
        return None

    @staticmethod
    def _key(info: QFileInfo, kind: str, step: int) -> tuple:
        return (kind, info.absoluteFilePath(), info.lastModified().toSecsSinceEpoch(), info.size(), step)

    TEXT_THUMBS = ("txt", "md", "log", "csv", "py", "json", "yaml", "yml", "tex", "ini", "cfg", "xml", "html", "css", "js", "c", "h", "cpp")

    def cached_thumb(self, info: QFileInfo, px: int = 96):
        """The thumbnail if it is made already (never makes one)."""
        if not self.thumbnails or not info.isFile():
            return None
        kind = self._kind(info)
        return self._thumbs.get(self._key(info, kind, self.step_for(px))) if kind else None

    def thumb_for(self, info: QFileInfo, px: int):
        """The thumbnail at the step for `px` when it is ready; else None, and it is asked for (the list shows the file's plain icon until it arrives)."""
        if not self.thumbnails or not info.isFile():
            return None
        kind = self._kind(info)
        if kind is None:
            return None
        step = self.step_for(px)
        key = self._key(info, kind, step)
        if key in self._thumbs:
            return self._thumbs[key]  # (None: this file has none)
        self._ask(key)
        return None

    def cancel_pending(self) -> None:
        """The folder changed: What was asked for and not begun is dropped (the rows still in view ask again as they are drawn)."""
        self._generation += 1
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass
        self._pending = {k for k in self._pending if k in self._pdf_wait}

    def _ask(self, key: tuple) -> None:
        if key in self._pending:
            return
        self._pending.add(key)
        if key[0] == "pdf":  # PDF pages are drawn by QtPdf, which stays on the main thread: one per turn of the event loop
            from PySide6.QtCore import QTimer

            self._pdf_wait.add(key)
            QTimer.singleShot(0, lambda k=key, g=self._generation: self._pdf_now(k, g))
            return
        self._queue.put((self._generation, key))
        if self._worker is None or not self._worker.is_alive():
            self._worker = threading.Thread(target=self._work, name="rill-thumbs", daemon=True)
            self._worker.start()

    def _work(self) -> None:
        while True:
            try:
                gen, key = self._queue.get(timeout=5)
            except queue.Empty:
                return
            if gen != self._generation:
                self._pending.discard(key)
                continue
            kind, path, mtime, size, step = key
            img = QImage()
            try:
                if kind == "picture":
                    img = self._disk_load(key)
                    if img.isNull():
                        img = _scaled_image(path, step)
                        if not img.isNull():
                            self._disk_save(key, img)
                elif kind == "text":
                    with open(path, "rb") as f:
                        img = _text_image(f.read(2048).decode("utf-8", "replace"), step)
            except Exception:  # noqa: BLE001 - a file that cannot be read has no thumbnail
                img = QImage()
            self._done.ready.emit(key, img)

    def _disk_name(self, key: tuple) -> Path | None:
        base = _cache_dir() if self.disk_cache else None
        if base is None:
            return None
        return base / (hashlib.sha1(repr(key).encode("utf-8", "replace")).hexdigest() + ".png")

    def _disk_load(self, key: tuple) -> QImage:
        f = self._disk_name(key)
        return QImage(str(f)) if f is not None and f.is_file() else QImage()

    def _disk_save(self, key: tuple, img: QImage) -> None:
        f = self._disk_name(key)
        if f is None:
            return
        try:
            f.parent.mkdir(parents=True, exist_ok=True)
            img.save(str(f), "PNG")
            if not getattr(self, "_pruned", False):  # once a run: Keep the newest 4000
                self._pruned = True
                files = sorted(f.parent.glob("*.png"), key=lambda p: p.stat().st_mtime, reverse=True)
                for old in files[4000:]:
                    old.unlink(missing_ok=True)
        except OSError:
            pass

    def _pdf_now(self, key: tuple, gen: int) -> None:
        self._pdf_wait.discard(key)
        if gen != self._generation:
            self._pending.discard(key)
            return
        _kind, path, _m, _s, step = key
        from PySide6.QtCore import QSize

        from .preview import pdf_page_image

        img = None
        try:
            img = pdf_page_image(path, 0, QSize(step * 3 // 4, step))
        except Exception:  # noqa: BLE001
            img = None
        if img is None or img.isNull():
            self._arrived(key, QImage())
            return
        from PySide6.QtGui import QPainter

        out = QImage(img.width() + 2, img.height() + 2, QImage.Format_ARGB32_Premultiplied)
        out.fill(Qt.gray)
        p = QPainter(out)
        p.drawImage(1, 1, img)
        p.end()
        self._arrived(key, out)

    def _arrived(self, key: tuple, img: QImage) -> None:
        """Main thread: an image came back; make the icon and tell the list."""
        from PySide6.QtCore import QTimer
        from PySide6.QtGui import QPixmap

        self._pending.discard(key)
        if img.isNull():
            self._thumbs[key] = None  # no thumbnail for this file (kept, so it is not tried again)
            return
        if len(self._thumbs) > 2000:
            self._thumbs.clear()
        self._thumbs[key] = QIcon(QPixmap.fromImage(img))
        self._arrived_paths.append(key[1])
        if len(self._arrived_paths) == 1:
            QTimer.singleShot(60, self._announce)  # (a batch: the list redraws once for many)

    def _announce(self) -> None:
        paths, self._arrived_paths = self._arrived_paths, []
        if self.on_thumbs is not None and paths:
            self.on_thumbs(paths)

    def icon(self, what):
        # Qt asks for the icon of every file of a folder it lists: Only a thumbnail already made is given here; the list asks for the rest for the rows it draws (FileModel.data).
        if self.thumbnails and isinstance(what, QFileInfo) and what.isFile():
            from .filemodel import FileModel

            thumb = self.cached_thumb(what, FileModel.THUMB_PX)
            if thumb is not None:
                return thumb
        if self._pack is not None:
            if isinstance(what, QFileInfo):
                if what.isRoot():
                    found = self._picture("drive") or self._picture("folder")
                elif what.isDir():
                    found = self._picture("folder")
                else:
                    ext = what.suffix().lower()
                    found = (self._picture(ext) if ext else None) or (self._picture(self._aliases[ext]) if ext in self._aliases else None) \
                        or self._picture("file")
                if found is not None:
                    return found
            elif what == QFileIconProvider.Folder and self._picture("folder"):
                return self._picture("folder")
            elif what == QFileIconProvider.File and self._picture("file"):
                return self._picture("file")
        return super().icon(what)


_PROVIDER: list = []


def provider() -> PackIcons:
    """The provider of the window handled or painted (each window has its own, as its theme may differ from another's); a default one before any window."""
    from . import theme as _theme

    win = _theme.ACTIVE_WINDOW[0]
    if win is not None:
        try:
            own = win.icon_provider
        except (AttributeError, RuntimeError):
            own = None
        if own is not None:
            return own
    if not _PROVIDER:
        _PROVIDER.append(PackIcons())
    return _PROVIDER[0]
