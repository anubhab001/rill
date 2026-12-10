"""The files the lists show: QFileSystemModel behind a sorting layer, so an order of Rill's own (by bookmark, or by a pattern in the names) is possible as well as Qt's (name, size, type, date).

FileModel answers the QFileSystemModel calls the rest of Rill makes (filePath, isDir, index(path), ...) in its own rows."""

from __future__ import annotations

import re
import weakref

from PySide6.QtCore import QModelIndex, QSortFilterProxyModel, Qt, Signal
from PySide6.QtWidgets import QFileSystemModel

# The pattern (a regular expression) Sorting and Grouping by Pattern use.
PATTERN = [""]
# Hiding by name: wildcard patterns (*.log, temp*, Report) matched against the whole name and the name without its extension; shown again with hidden items (View > Showing > Hidden item).
HIDE = {"patterns": [], "show": False}


def hidden_by_name(name: str) -> bool:
    import fnmatch

    if HIDE["show"] or not HIDE["patterns"]:
        return False
    low = name.lower()
    stem = low.rsplit(".", 1)[0] if "." in low[1:] else low
    return any(fnmatch.fnmatch(low, p) or fnmatch.fnmatch(stem, p) for p in HIDE["patterns"])


def natural(text: str) -> tuple:
    """Numbers in number order: file2 before file10."""
    return tuple((0, int(t), "") if t.isdigit() else (1, 0, t.casefold()) for t in re.split(r"(\d+)", text) if t)


def pattern_part(name: str) -> str | None:
    """The part of a name the pattern picks: its first bracketed group, or the whole match; None when it does not match (or no pattern)."""
    if not PATTERN[0]:
        return None
    try:
        m = re.search(PATTERN[0], name)
    except re.error:
        return None
    if not m:
        return None
    return next((g for g in m.groups() if g is not None), m.group(0))


def bookmark_part(path: str) -> str | None:
    from .file_view import badge_of

    names = badge_of(path)
    return names[0] if names else None


class FileModel(QSortFilterProxyModel):
    directoryLoaded = Signal(str)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.src = QFileSystemModel(self)
        self.setSourceModel(self.src)
        self.src.directoryLoaded.connect(self.directoryLoaded)
        if FileModel._live is None:
            FileModel._live = weakref.WeakSet()
        FileModel._live.add(self)
        from .iconpack import provider as _provider

        _provider().on_thumbs = FileModel._thumbs_arrived
        self._key = None  # None: Qt's own order (the source's); else "bookmark" or "regex"

    # --- the QFileSystemModel calls, in this model's rows ---
    def index(self, *args):
        if len(args) == 1 and isinstance(args[0], str):
            return self.mapFromSource(self.src.index(args[0]))
        return super().index(*args)

    def _s(self, index):
        if not index.isValid():
            return self.mapToSource(QModelIndex())
        if index.model() is not self:
            return index
        return self.mapToSource(self.index(index.row(), index.column(), index.parent()))

    def filePath(self, index) -> str:
        return self.src.filePath(self._s(index))

    def fileName(self, index) -> str:
        return self.src.fileName(self._s(index))

    def isDir(self, index) -> bool:
        return self.src.isDir(self._s(index))

    def size(self, index) -> int:
        return self.src.size(self._s(index))

    def lastModified(self, index):
        return self.src.lastModified(self._s(index))

    def fileInfo(self, index):
        return self.src.fileInfo(self._s(index))

    def fileIcon(self, index):
        return self.src.fileIcon(self._s(index))

    def setRootPath(self, path: str):
        return self.mapFromSource(self.src.setRootPath(path))

    def rootPath(self) -> str:
        return self.src.rootPath()

    def setFilter(self, f) -> None:
        self.src.setFilter(f)

    def filter(self):
        return self.src.filter()

    # The largest icon shown now (set as one zooms): Above 96 px a picture's thumbnail is made larger (the file model keeps the first, small one).
    THUMB_PX = 96
    AHEAD = 8  # rows below the one drawn whose thumbnails are asked for early
    _live: "weakref.WeakSet" = None

    @staticmethod
    def _thumbs_arrived(paths) -> None:
        """Thumbnails came in: the rows they belong to are drawn again."""
        for m in list(FileModel._live or ()):
            for path in paths:
                idx = m.index(path)
                if idx.isValid():
                    m.dataChanged.emit(idx, idx, [Qt.DecorationRole])

    def data(self, index, role=0):
        from PySide6.QtCore import Qt as _Qt

        if role == _Qt.DecorationRole and index.isValid():
            # A picture, PDF or text file: its thumbnail when it is made; else the plain icon now and the thumbnail asked for (in the background), for this row and a few below it.
            provider = self.src.iconProvider()
            if hasattr(provider, "thumb_for") and getattr(provider, "thumbnails", False):
                info = self.src.fileInfo(self.mapToSource(index))
                if info.isFile():
                    icon = provider.thumb_for(info, FileModel.THUMB_PX)
                    if icon is not None:
                        return icon
                    if provider._kind(info) is not None and not getattr(self, "_ahead", False):
                        self._ahead = True  # (the neighbours ask without asking further)
                        try:
                            for k in range(1, FileModel.AHEAD + 1):
                                nxt = index.siblingAtRow(index.row() + k)
                                if nxt.isValid():
                                    ni = self.src.fileInfo(self.mapToSource(nxt))
                                    if ni.isFile():
                                        provider.thumb_for(ni, FileModel.THUMB_PX)
                        finally:
                            self._ahead = False
        if role == _Qt.DecorationRole and index.isValid():
            # With a pack (one's own or the theme's), its picture now: the file model keeps the first icon it was given, from before a switch.
            provider = self.src.iconProvider()
            if getattr(provider, "pack", None) and provider.pack() is not None:
                return provider.icon(self.src.fileInfo(self.mapToSource(index)))
        return super().data(index, role)

    def mimeData(self, indexes):
        """A drag carries whether it left a private window: dropped in the other kind of window, it is asked about first."""
        mime = super().mimeData(indexes)
        from PySide6.QtWidgets import QApplication

        win = QApplication.activeWindow()
        mime.setData("application/x-rill-private", b"1" if getattr(win, "private", False) else b"0")
        return mime

    def setIconProvider(self, p) -> None:
        self.src.setIconProvider(p)

    def iconProvider(self):
        return self.src.iconProvider()

    # --- order ---
    def sort_by(self, key: str | None, column: int = 0, descending: bool = False) -> None:
        """Qt's own order by `column` (key None), or by "bookmark" or "regex" (the pattern's part; matching names first)."""
        order = Qt.DescendingOrder if descending else Qt.AscendingOrder
        self._key = key
        if key is None:
            super().sort(-1)  # as the source has them
            self.src.sort(column, order)
        else:
            self.invalidate()
            super().sort(0, order)

    def filterAcceptsRow(self, row, parent) -> bool:
        if not HIDE["patterns"] or HIDE["show"]:
            return True
        idx = self.src.index(row, 0, parent)
        if self.src.isDir(idx):
            return True  # files only (a rule must never hide the way to a folder)
        return not hidden_by_name(self.src.fileName(idx))

    def set_hiding(self, patterns: list, show: bool) -> None:
        HIDE["patterns"] = [p.strip().lower() for p in patterns if p.strip()]
        HIDE["show"] = show
        # Qt 6.9 and later: the change framed by begin and end (invalidateFilter is deprecated there).
        if hasattr(self, "beginFilterChange"):
            self.beginFilterChange()
            self.endFilterChange()
        else:
            self.invalidateFilter()

    def lessThan(self, left, right) -> bool:
        if self._key is None:
            return left.row() < right.row()
        part = bookmark_part if self._key == "bookmark" else (lambda p: pattern_part(p.rsplit("/", 1)[-1]))
        a, b = part(self.src.filePath(left)), part(self.src.filePath(right))
        # Those with a part first (in both directions), then by it.
        if (a is None) != (b is None):
            return (a is not None) == (self.sortOrder() == Qt.AscendingOrder)
        if a != b and a is not None:
            return natural(a) < natural(b)
        da, db = self.src.isDir(left), self.src.isDir(right)
        if da != db:
            return da == (self.sortOrder() == Qt.AscendingOrder)
        return natural(self.src.fileName(left)) < natural(self.src.fileName(right))
