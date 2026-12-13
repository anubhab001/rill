"""The Place pane: Sections Favorite (fixed places), Bookmark, Recent and Disk Drive, each with its own heading; the dividers between sections can be dragged to resize them. A click opens a place in the active tab; a middle click, or a click with Ctrl held, opens it in a new tab.

Every folder (a bookmark, a drive) has an arrow that lists the folders in it: Unfolded in place, or in a small list beside the pane (Options). Bookmark groups have an icon each (a shape and a color, chosen in the right-click
menu). Recent starts empty and keeps the folders opened, newest first;
drives and the home folder are left out (they have their own places).
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

from PySide6.QtCore import (
    QDir,
    QObject,
    QPointF,
    QRectF,
    QSize,
    QStorageInfo,
    Qt,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QIcon,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPixmap,
    QPolygonF,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QMenu,
    QSplitter,
    QStyledItemDelegate,
    QToolButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
    QWidget,
)

from . import bookmarks
from .names import native, place_name
from .places import mounted_volumes, standard_places

_PLACE_ROLE = Qt.UserRole
_LOADED_ROLE = Qt.UserRole + 1
RECENT_MAX = 10
SUBFOLDERS_MAX = 300

# A bookmark's color label: name -> swatch.
BOOKMARK_COLORS: dict[str, str] = {
    "Red": "#e0453c",
    "Orange": "#e08a3c",
    "Yellow": "#e0cf3c",
    "Green": "#4caf50",
    "Blue": "#2f5fb3",
    "Indigo": "#5b8fd8",  # light blue (আকাশী), apart from Blue
    "Violet": "#8a4ce0",
    "Pink": "#e05c9a",
    "Brown": "#8b5a34",
    "Teal": "#1f9a92",
    "Gold": "#c9a227",
    "Lime": "#9ccc3c",
    "Grey": "#8a8f96",
}
# A rainbow's order (whatever other colours there are).
RAINBOW_NAMES = ("Red", "Orange", "Yellow", "Green", "Blue", "Indigo", "Violet")
SHAPES = ("Circle", "Ring", "Square", "Triangle", "Trapezium", "Diamond", "Chevron", "Star", "Heart", "Club", "Spade", "Tag", "Bookmark")

# Emoji not taken as a badge: Filled circles (they read as a solid circle badge), and flags other than countries' and the chequered one.
_CIRCLES = set("\U0001F534\U0001F7E0\U0001F7E1\U0001F7E2\U0001F535\U0001F7E3\U0001F7E4\u26AB\u26AA")
_FLAG_PARTS = set("\U0001F3F3\U0001F3F4\U0001F6A9\U0001F38C")  # white, black, red triangle, crossed flags


def emoji_refused(text: str) -> str:
    """Why an emoji is not taken as a badge ("" when it is)."""
    if any(ch in _CIRCLES for ch in text):
        return "A filled circle reads as a solid badge: The Circle shape with a color does that"
    if any(ch in _FLAG_PARTS for ch in text):
        return "Flags: A country's flag, or the chequered one"
    return ""
FILLS = (("Solid", "solid"), ("Gradient", "gradient"))
RAINBOW = ("#e0453c", "#e08a3c", "#e0cf3c", "#4caf50", "#2f8fd8", "#8a4ce0")


def look_icon(look: dict, size: int = 32) -> QIcon:
    """A bookmark group's icon from its look: {"shape", "color", "fill" (solid, gradient or rainbow), "color2" (the gradient's end), "image" (a picture file, used instead when it exists), "emoji" (a character, used before either)}."""
    emoji = look.get("emoji")
    if emoji:
        from PySide6.QtGui import QFont

        pix = QPixmap(size * 2, size * 2)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        f = QFont("Segoe UI Emoji")
        f.setPixelSize(int(size * 1.6))
        p.setFont(f)
        p.drawText(pix.rect(), Qt.AlignCenter, emoji)
        p.end()
        return QIcon(pix)
    image = look.get("image")
    if image and Path(image).is_file():
        return QIcon(image)
    # A gradient through any number of colours (an older one-end look and a rainbow are read as such).
    stops = [BOOKMARK_COLORS.get(c, c) for c in (look.get("colors") or ([look["color2"]] if look.get("color2") else []))]
    fill = look.get("fill", "solid")
    if fill == "rainbow":
        fill, stops = "gradient", list(RAINBOW)[1:]
    elif fill == "gradient" and len(stops) <= 1:
        fill = "halves_v"  # badges are flat: an older two-color gradient is drawn as two flat halves (only a rainbow blends)
    return shape_icon(look.get("shape", "Circle"), BOOKMARK_COLORS.get(look.get("color", "Blue"), look.get("color", "#2f5fb3")), size,
                      fill, stops[0] if stops else None, stops)


def look_name(look: dict) -> str:
    """A badge's name, for choosing and searching: its emoji, or colour and shape ("Red star")."""
    return look.get("emoji") or f"{look.get('color', 'Blue')} {look.get('shape', 'Circle').lower()}"


def shape_icon(shape: str, hex_color: str, size: int = 32, fill: str = "solid", color2: str | None = None,
               stops: list | None = None) -> QIcon:
    """A small shape in its fill: Solid is one flat colour; a gradient runs from the first colour chosen through the others."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    s = float(size)
    path = QPainterPath()
    if shape == "Square":
        path.addRoundedRect(1, 1, s - 2, s - 2, 3, 3)
    elif shape == "Triangle":
        path.addPolygon(QPolygonF([QPointF(s / 2, 1), QPointF(s - 1, s - 1.5), QPointF(1, s - 1.5)]))
    elif shape == "Trapezium":
        path.addPolygon(QPolygonF([QPointF(s * 0.28, 2), QPointF(s * 0.72, 2), QPointF(s - 1, s - 2), QPointF(1, s - 2)]))
    elif shape == "Chevron":
        # Pointing up, as a rank stripe: A shallow angle above, a deeper one below, the band between them filled.
        path.addPolygon(QPolygonF([QPointF(1, s * 0.62), QPointF(s / 2, s * 0.14), QPointF(s - 1, s * 0.62),
                                   QPointF(s - 1, s * 0.95), QPointF(s / 2, s * 0.5), QPointF(1, s * 0.95)]))
    elif shape == "Diamond":
        path.addPolygon(QPolygonF([QPointF(s / 2, 0.5), QPointF(s - 0.5, s / 2), QPointF(s / 2, s - 0.5), QPointF(0.5, s / 2)]))
    elif shape == "Star":
        import math

        pts = []
        for k in range(10):
            r = s / 2 - 0.5 if k % 2 == 0 else s / 4.6
            a = -math.pi / 2 + k * math.pi / 5
            pts.append(QPointF(s / 2 + r * math.cos(a), s / 2 + r * math.sin(a)))
        path.addPolygon(QPolygonF(pts))
    elif shape == "Heart":
        path.moveTo(s / 2, s - 1)
        path.cubicTo(-s * 0.15, s * 0.45, s * 0.15, -s * 0.1, s / 2, s * 0.3)
        path.cubicTo(s * 0.85, -s * 0.1, s * 1.15, s * 0.45, s / 2, s - 1)
    elif shape == "Club":
        # Three round leaves and a stem, as the card suit.
        r = s * 0.2
        for cx, cy in ((s / 2, s * 0.28), (s * 0.28, s * 0.55), (s * 0.72, s * 0.55)):
            path.addEllipse(QPointF(cx, cy), r, r)
        path.addPolygon(QPolygonF([QPointF(s * 0.44, s * 0.5), QPointF(s * 0.56, s * 0.5), QPointF(s * 0.68, s - 1), QPointF(s * 0.32, s - 1)]))
    elif shape == "Spade":
        # A heart turned upside down, with a stem.
        path.moveTo(s / 2, 1)
        path.cubicTo(s * 1.15, s * 0.55, s * 0.85, s * 0.98, s / 2, s * 0.7)
        path.cubicTo(s * 0.15, s * 0.98, -s * 0.15, s * 0.55, s / 2, 1)
        path.addPolygon(QPolygonF([QPointF(s * 0.45, s * 0.62), QPointF(s * 0.55, s * 0.62), QPointF(s * 0.66, s - 1), QPointF(s * 0.34, s - 1)]))
    elif shape == "Bookmark":
        path.addPolygon(QPolygonF([QPointF(s * 0.22, 0.5), QPointF(s * 0.78, 0.5), QPointF(s * 0.78, s - 0.5),
                                   QPointF(s / 2, s * 0.68), QPointF(s * 0.22, s - 0.5)]))
    elif shape == "Ring":
        # A circle with its middle open (the path's even-odd fill leaves the inner disc empty).
        path.addEllipse(1, 1, s - 2, s - 2)
        w = max(2.0, s * 0.24)
        path.addEllipse(1 + w, 1 + w, s - 2 - 2 * w, s - 2 - 2 * w)
    elif shape == "Tag":
        path.addPolygon(QPolygonF([QPointF(1, 1), QPointF(s * 0.6, 1), QPointF(s - 1, s / 2), QPointF(s * 0.6, s - 1), QPointF(1, s - 1)]))
    else:
        path.addEllipse(1, 1, s - 2, s - 2)
    base = QColor(hex_color)
    if fill == "rainbow":
        g = QLinearGradient(0, 0, s, s)
        for k, c in enumerate(RAINBOW):
            g.setColorAt(k / (len(RAINBOW) - 1), QColor(c))
        base = QColor("#6a5acd")
    elif fill == "gradient":
        g = QLinearGradient(0, 0, s, s)
        g.setColorAt(0, base)
        rest = stops or [color2 or base.darker(160).name()]
        for k, c in enumerate(rest, 1):
            g.setColorAt(k / len(rest), QColor(c))
    else:
        g = base  # solid: one colour, flat (no shading)
    p.setPen(Qt.NoPen)  # no outline: the fill alone
    if fill in ("halves_v", "halves_h"):
        # Two colors, each flat: The top and the bottom half, or the left and the right.
        second = QColor((stops or [color2 or base.darker(160).name()])[0])
        whole = path.simplified()
        p.save()
        p.setClipRect(QRectF(0, 0, s, s / 2) if fill == "halves_v" else QRectF(0, 0, s / 2, s))
        p.setBrush(base)
        p.drawPath(whole)
        p.restore()
        p.setClipRect(QRectF(0, s / 2, s, s / 2) if fill == "halves_v" else QRectF(s / 2, 0, s / 2, s))
        p.setBrush(second)
        p.drawPath(whole)
        p.end()
        return QIcon(pix)
    p.setBrush(g)
    p.drawPath(path.simplified())
    p.end()
    return QIcon(pix)


def _size(n: float) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit in ("B", "KB") else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n} B"


def _is_removable(root: str) -> bool:
    if sys.platform != "win32":
        return root.startswith(("/media/", "/run/media/", "/Volumes/"))
    import ctypes

    return ctypes.windll.kernel32.GetDriveTypeW(root) == 2


def _top_windows() -> list[tuple[int, str]]:
    """Other programs' visible windows with a title (Windows only)."""
    if sys.platform != "win32":
        return []
    import ctypes
    import os
    from ctypes import wintypes

    u = ctypes.windll.user32
    me = os.getpid()
    found: list[tuple[int, str]] = []

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def each(hwnd, _l):
        if not u.IsWindowVisible(hwnd) or u.GetWindow(hwnd, 4):  # skip owned windows
            return True
        n = u.GetWindowTextLengthW(hwnd)
        if n == 0:
            return True
        pid = wintypes.DWORD()
        u.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value == me:
            return True
        buf = ctypes.create_unicode_buffer(n + 1)
        u.GetWindowTextW(hwnd, buf, n + 1)
        if buf.value not in ("Program Manager", "Settings"):
            found.append((int(hwnd), buf.value))
        return True

    u.EnumWindows(each, 0)
    return found[:40]


def _subfolders(path: str) -> list[Path]:
    try:
        return sorted((d for d in Path(path).iterdir() if d.is_dir() and not d.name.startswith("$")), key=lambda d: d.name.lower())[:SUBFOLDERS_MAX]
    except OSError:
        return []




def folder_icon(path: str) -> QIcon:
    """The system's icon for a folder or drive (Desktop, Downloads, a disk...)."""
    from PySide6.QtCore import QFileInfo

    from .iconpack import provider

    return provider().icon(QFileInfo(path))


def pin_icon(pinned: bool, size: int = 14) -> QIcon:
    """A drawing pin: Upright when pinned (click to unpin), tilted when not."""
    pix = QPixmap(size, size)
    pix.fill(Qt.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.translate(size / 2, size / 2)
    if not pinned:
        p.rotate(45)
    s = size / 14
    p.setPen(Qt.NoPen)
    p.setBrush(QColor("#2f6fc4") if pinned else QColor("#8a8a8a"))
    p.drawRoundedRect(int(-3 * s), int(-6 * s), int(6 * s), int(5 * s), 1, 1)
    p.drawRect(int(-4.5 * s), int(-1.5 * s), int(9 * s), int(2 * s))
    p.setPen(QColor("#555555"))
    p.drawLine(0, int(0.5 * s), 0, int(6 * s))
    p.end()
    return QIcon(pix)




def _t(text: str) -> str:
    """In the language shown (for menus made as they open)."""
    from .i18n import t

    return t(text)

def _bookmark_delegate(parent):
    """Bookmark: Each item's badge and the outlined ribbon where Settings puts them, as the cascade shows them."""
    from .file_view import _Marks

    class _BookmarkDelegate(_Marks, QStyledItemDelegate):
        def initStyleOption(self, option, index) -> None:
            super().initStyleOption(option, index)
            self._widen(option)

        def paint(self, painter, option, index) -> None:
            import os

            from .file_view import _DirectoryArrowDelegate

            path = index.data(_PLACE_ROLE)
            if not path or index.data(Qt.UserRole + 2):
                super().paint(painter, option, index)  # a group's heading
                return
            key = os.path.normcase(os.path.normpath(path))
            shown = list(_DirectoryArrowDelegate.badges.get(key, []))
            self.paint_marks(painter, option, index, shown, "", True, super().paint, None, _DirectoryArrowDelegate.badge_effects.get(key))

    return _BookmarkDelegate(parent)


_PARENT_ROLE = Qt.UserRole + 11  # a Recent item's parent name, drawn in grey after the folder's name


class _RecentDelegate(QStyledItemDelegate):
    """Recent: the folder's name as usual, and where two folders have the same name, the name of the parent after it in grey (the item's text is the name alone)."""

    def paint(self, painter, option, index) -> None:
        super().paint(painter, option, index)
        parent = index.data(_PARENT_ROLE)
        if not parent:
            return
        from PySide6.QtGui import QColor
        from PySide6.QtWidgets import QStyle, QStyleOptionViewItem

        opt = QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        from PySide6.QtWidgets import QApplication

        style = opt.widget.style() if opt.widget is not None else QApplication.style()
        rect = style.subElementRect(QStyle.SE_ItemViewItemText, opt, opt.widget)
        name_w = opt.fontMetrics.horizontalAdvance(opt.text)
        x = rect.left() + name_w + 4 + opt.fontMetrics.horizontalAdvance(" ")
        room = rect.right() - x
        if room < opt.fontMetrics.horizontalAdvance("(...)"):
            return
        text = opt.fontMetrics.elidedText(f"({parent})", Qt.ElideMiddle, room)
        painter.save()
        grey = QColor(opt.palette.color(opt.palette.ColorRole.Text))
        grey.setAlpha(140)
        painter.setPen(grey)
        painter.drawText(x, rect.top(), room, rect.height(), Qt.AlignLeft | Qt.AlignVCenter, text)
        painter.restore()


class _DriveDelegate(QStyledItemDelegate):
    """A drive's row with how full it is drawn under its name (the style chosen in Layout; red when nine-tenths full)."""

    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        if index.data(Qt.UserRole + 5) is not None:
            size.setHeight(size.height() + 9)
        return size

    def paint(self, painter, option, index) -> None:
        frac = index.data(Qt.UserRole + 5)
        if frac is None:
            super().paint(painter, option, index)
            return
        from PySide6.QtCore import QRectF
        from PySide6.QtWidgets import QStyleOptionViewItem

        from . import progress

        top = QStyleOptionViewItem(option)
        top.rect = option.rect.adjusted(0, 0, 0, -9)
        super().paint(painter, top, index)
        r = option.rect
        bar = QRectF(r.x() + 22, r.bottom() - 8, r.width() - 30, 6)
        progress.paint(painter, bar, float(frac), option.palette, warn=float(frac) > 0.9)


class _PlaceTree(QTreeWidget):
    """A section's tree: Folders can be dragged in (Bookmark pins them) and dragged out of the pane (Bookmark unpins them). Hovering a bookmark or a recent folder shows a pin at the right: Click it to unpin or pin."""

    def __init__(self, owner: Sidebar) -> None:
        super().__init__()
        self._owner = owner
        self.setAcceptDrops(True)
        self.setDragEnabled(True)
        self.setMouseTracking(True)
        self._hover = None

    def event(self, event) -> bool:
        """The tooltip names the item whole (a long name is shortened in the list), then what the item says of itself."""
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.ToolTip:
            item = self.itemAt(event.pos())
            if item is not None:
                from PySide6.QtWidgets import QToolTip

                name, tip = item.text(0), item.toolTip(0)
                QToolTip.showText(event.globalPos(), tip if tip and name in tip else (name + chr(10) + tip if tip else name), self)
                return True
            from PySide6.QtWidgets import QToolTip

            QToolTip.hideText()
            return True
        return super().event(event)

    def apply_name_fit(self) -> None:
        """Long entries end in an ellipsis (at the end or in the middle) or wrap, as Settings > Cascade > Names too long for a column says; the tooltip has the whole name."""
        from .file_view import _DirectoryArrowDelegate

        fit = _DirectoryArrowDelegate.name_fit
        self.setTextElideMode(Qt.ElideRight if fit in ("end", "wrap") else Qt.ElideMiddle)
        self.setWordWrap(fit == "wrap")
        self.setUniformRowHeights(fit != "wrap")

    def pin_mode(self) -> str | None:
        if self is self._owner.bookmark.list:
            return "unpin"
        if self is self._owner.recent.list:
            return "pin"
        return None

    def mouseMoveEvent(self, event) -> None:
        item = self.itemAt(event.position().toPoint())
        if item is not self._hover:
            self._hover = item
            self.viewport().update()
        super().mouseMoveEvent(event)

    def leaveEvent(self, event) -> None:
        self._hover = None
        self.viewport().update()
        super().leaveEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        # (No tint under the last row: In Place it read as a thick grey separator.)
        item = self._hover
        if self.pin_mode() and item is not None and item.parent() is None and item.data(0, _PLACE_ROLE):
            r = self.visualItemRect(item)
            p = QPainter(self.viewport())
            pin_icon(self.pin_mode() == "unpin").paint(p, r.right() - 20, r.top() + (r.height() - 14) // 2, 14, 14)
            p.end()

    def mousePressEvent(self, event) -> None:
        pos = event.position().toPoint()
        item = self.itemAt(pos)
        mode = self.pin_mode()
        if mode and item is not None and item.parent() is None and item.data(0, _PLACE_ROLE) and pos.x() > self.viewport().width() - 24:
            path = item.data(0, _PLACE_ROLE)
            if mode == "unpin":
                self._owner.remove_bookmark(path)
            else:
                self._owner.add_bookmark(path)
            return
        super().mousePressEvent(event)

    def mouseDoubleClickEvent(self, event) -> None:
        if self is self._owner.bookmark.list and self.itemAt(event.position().toPoint()) is None:
            self._owner.pin_current.emit()
            return
        super().mouseDoubleClickEvent(event)

    def mimeData(self, items):
        from PySide6.QtCore import QMimeData, QUrl

        m = QMimeData()
        m.setUrls([QUrl.fromLocalFile(i.data(0, _PLACE_ROLE)) for i in items if i.data(0, _PLACE_ROLE)])
        return m

    def startDrag(self, actions) -> None:
        from PySide6.QtGui import QCursor, QDrag

        item = self.currentItem()
        path = item.data(0, _PLACE_ROLE) if item else None
        if not path:
            return
        drag = QDrag(self)
        drag.setMimeData(self.mimeData([item]))
        drag.setPixmap(folder_icon(path).pixmap(24, 24))
        result = drag.exec(Qt.CopyAction | Qt.LinkAction)
        # Dropped nowhere, outside the pane: A bookmark comes off.
        outside = not self._owner.rect().contains(self._owner.mapFromGlobal(QCursor.pos()))
        if result == Qt.IgnoreAction and outside and self is self._owner.bookmark.list and item.parent() is None:
            self._owner.remove_bookmark(path)

    def dragEnterEvent(self, event) -> None:
        if self is self._owner.bookmark.list and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        if self is self._owner.bookmark.list and event.mimeData().hasUrls():
            event.acceptProposedAction()
        else:
            event.ignore()

    def dropEvent(self, event) -> None:
        self._owner.pin_dropped(event)


class _HeadingDrag(QObject):
    """A section's heading dragged up or down Place: The section moves to where it is let go (the order kept for next time)."""

    def __init__(self, sec) -> None:
        super().__init__(sec)
        self.sec = sec
        self.start = None

    def eventFilter(self, obj, event):
        from PySide6.QtCore import QEvent

        t = event.type()
        if t == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
            self.start = event.globalPosition().toPoint()
        elif t == QEvent.MouseMove and self.start is not None:
            owner = self.sec._owner
            if owner.indexOf(self.sec) < 0 or (event.globalPosition().toPoint() - self.start).manhattanLength() < 8:
                return False
            at = owner.mapFromGlobal(event.globalPosition().toPoint())
            for k in range(owner.count()):
                w = owner.widget(k)
                if w is not self.sec and w.isVisible() and w.geometry().contains(at):
                    owner.insertWidget(k, self.sec)
                    owner.save_order()
                    break
        elif t == QEvent.MouseButtonRelease and self.start is not None:
            start, self.start = self.start, None
            point = event.globalPosition().toPoint()
            owner = self.sec._owner
            inside = owner.rect().contains(owner.mapFromGlobal(point))
            if owner.indexOf(self.sec) >= 0 and not inside and (point - start).manhattanLength() >= 24:
                # Let go outside the pane: The section comes out as a panel, where it was let go.
                from PySide6.QtCore import QTimer

                owner.move_out.emit(self.sec)
                QTimer.singleShot(0, lambda p=point: self._place_panel(p))
        return False

    def _place_panel(self, point) -> None:
        panel = self.sec.parentWidget()
        win = self.sec.window()
        if panel is None or panel is self.sec._owner or win is None:
            return
        at = panel.parentWidget().mapFromGlobal(point) if panel.parentWidget() is not None else point
        panel.move(max(0, at.x() - 20), max(0, at.y() - 10))


class _Section(QWidget):
    """A heading and its tree of places. Right-click the heading to move the section out of Place, into a pane of its own (dock it anywhere, stack it as a tab with another, or let it float)."""

    def __init__(self, title: str, owner: Sidebar) -> None:
        super().__init__()
        self.name = title
        self._owner = owner
        self.title = QLabel(title)
        self.title.setContextMenuPolicy(Qt.CustomContextMenu)
        self.title.customContextMenuRequested.connect(self._heading_menu)
        self.title.setCursor(Qt.OpenHandCursor)
        self._drag = _HeadingDrag(self)
        self.title.installEventFilter(self._drag)
        f = self.title.font()
        f.setBold(True)
        self.title.setFont(f)
        self.title.setContentsMargins(6, 4, 0, 2)
        self.title.setObjectName("placeHeading")  # on the theme's backing (theme.backing_css)
        if getattr(owner, "heading_css", ""):
            self.title.setStyleSheet(owner.heading_css)  # the window's own band
        self.title.setCursor(Qt.PointingHandCursor)
        self.title.setToolTip("Click: Fold or unfold")
        self.title.setProperty("no_tr", True)  # its own words, set in the language
        self.title.mousePressEvent = lambda e: e.button() == Qt.LeftButton and self.set_folded(not self.folded, tell=True)
        self.folded = False
        self.list = _PlaceTree(owner)
        # One ground for the whole list, its empty part too (the grey band under the rows read as a separator).
        self.list.viewport().setAutoFillBackground(False)
        self.list.setStyleSheet("QTreeWidget { background: transparent; border: none; }")
        self.list.setHeaderHidden(True)
        self.list.apply_name_fit()
        self.list.setIndentation(12)
        self.list.setRootIsDecorated(True)
        self.list.setFrameShape(QTreeWidget.NoFrame)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection)
        self.list.setContextMenuPolicy(Qt.CustomContextMenu)
        self.list.customContextMenuRequested.connect(lambda pos, l=self.list: owner._show_context_menu(l, pos))
        self.list.itemClicked.connect(owner._on_activated)
        self.list.itemExpanded.connect(owner._on_expanded)
        # A section of a set number of items is only as tall as they need.
        self.list.itemExpanded.connect(lambda _i: owner.fit_sections())
        self.list.itemCollapsed.connect(lambda _i: owner.fit_sections())
        self.list.viewport().installEventFilter(owner)
        # The heading row: the name, then (under the pointer) Move out and Close, so each section can be taken out or put away on its own.
        head = QWidget()
        row = QHBoxLayout(head)
        row.setContentsMargins(0, 0, 4, 0)
        row.setSpacing(0)
        row.addWidget(self.title)
        row.addStretch(1)
        self.buttons = []
        for name, tip, act in (("detach", "Moving out as a panel", lambda: owner.move_out.emit(self)),
                               ("close", "Close (View > Pane brings it back)", lambda: owner.section_closed.emit(self))):
            b = QToolButton()
            b.setAutoRaise(True)
            b.setToolTip(tip)
            b.setFixedSize(18, 18)
            b.setIconSize(QSize(12, 12))
            b.setProperty("icon_name", name)
            b.clicked.connect(act)
            b.setVisible(False)
            row.addWidget(b)
            self.buttons.append(b)
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(head)
        layout.addWidget(self.list)

    def set_folded(self, on: bool, tell: bool = False) -> None:
        """Folded: the heading alone (with a small arrow), nothing under it."""
        from .i18n import t

        with self._owner.hold():  # the pane changes once, not in steps
            self.folded = on
            self.list.setVisible(not on)
            self.title.setText(("▸ " if on else "▾ ") + t(self.name))
            if on:
                self.setMaximumHeight(self.title.sizeHint().height() + 2)
            else:
                self.setMaximumHeight(16777215)
                self._owner.fit_sections()
        if tell:
            self._owner.folded_changed.emit(self._owner.folded_names())

    def enterEvent(self, event) -> None:
        for b in self.buttons:
            b.setVisible(True)
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        for b in self.buttons:
            b.setVisible(False)
        super().leaveEvent(event)

    def set_icons(self, make) -> None:
        for b in self.buttons:
            b.setIcon(make(b.property("icon_name")))

    def _heading_menu(self, pos) -> None:
        m = QMenu(self)
        m.addAction("Unfolding" if self.folded else "Folding", lambda: self.set_folded(not self.folded, tell=True))
        m.addAction("Folding all", lambda: self._owner.fold_all(True))
        m.addAction("Unfolding all", lambda: self._owner.fold_all(False))
        m.addSeparator()
        # Sections of one's own: Made from any heading; one's own can be named again, filled with folders, or removed.
        m.addAction("New section...", self._owner.new_section)
        if getattr(self, "own", False):
            m.addAction("Adding the folder shown", lambda: self._owner.add_to_section(self))
            m.addAction("Rename...", lambda: self._owner.rename_section(self))
            m.addAction("Section removal", lambda: self._owner.remove_section(self))
        m.addSeparator()
        owner = self._owner
        if owner.indexOf(self) >= 0:
            k = owner.indexOf(self)
            # A move keeps the menu open: it comes back at once, drawn again for the new order, so a section can be moved several places in a row.
            from PySide6.QtCore import QTimer

            again = lambda: QTimer.singleShot(0, lambda: self._heading_menu(pos))
            m.addAction("Moving up", lambda: (owner.move_section(self, -1), again())).setEnabled(k > 0)
            m.addAction("Moving down", lambda: (owner.move_section(self, 1), again())).setEnabled(k < owner.count() - 1)
            m.addAction("Moving out as a panel", lambda: owner.move_out.emit(self))
        else:
            m.addAction("Back into the pane", lambda: owner.take_back(self))
        if not getattr(self, "own", False):
            m.addAction("Hiding", lambda: self.setVisible(False))
        m.exec(self.title.mapToGlobal(pos))

    # QListWidget-like helpers the rest of the app and the tests use.
    def count(self) -> int:
        return self.list.topLevelItemCount()


class Sidebar(QSplitter):
    navigate_here = Signal(str)
    navigate_new_tab = Signal(str)
    # Double click on the empty part of Bookmark: Pin the folder shown.
    pin_current = Signal()
    # A section asks to leave Place for a pane of its own.
    move_out = Signal(object)
    # A section's own Close button.
    section_closed = Signal(object)
    # Bookmarks changed: the lists redraw their badges.
    badges_changed = Signal()
    navigate_new_window = Signal(str)
    # Sections folded to their headings (their names), to keep.
    folded_changed = Signal(list)
    # Properties of a place (the window shows them).
    properties = Signal(str)

    def __init__(self, bookmarks_path: Path, parent=None) -> None:
        super().__init__(Qt.Vertical, parent)
        self.setAcceptDrops(True)  # a drop anywhere on Place pins (pin_dropped)
        self._bookmarks_path = bookmarks_path
        self._recent_path = bookmarks_path.with_name("recent.json")
        self._group_look_path = bookmarks_path.with_name("bookmark_group_icons.json")
        self.private = False  # A private window keeps nothing in Recent
        # Recent: "window" (each window its own) or "shared" (one for all).
        self.recent_scope = "window"
        self._own_recent: list[str] | None = None
        # "in place" (unfold under the item) or "beside" (a list next to it).
        self.expand_mode = "in place"
        self.favorites = _Section("Library", self)
        self.bookmark = _Section("Bookmark", self)
        self.recent = _Section("Recent", self)
        self.drives = _Section("Disk Drive", self)
        self.drives.list.setItemDelegate(_DriveDelegate(self.drives.list))
        self.bookmark.list.setItemDelegate(_bookmark_delegate(self.bookmark.list))
        self.recent.list.setItemDelegate(_RecentDelegate(self.recent.list))
        self.windows = _Section("Window", self)
        self.windows.list.itemClicked.connect(self._switch_to)
        for sec, what in ((self.favorites, "Your own folders: Home, Desktop, Documents, Downloads"),
                          (self.bookmark, "Folders you pinned (drag folder here, or double click empty part)"),
                          (self.recent, "Folders opened lately, newest first (not drives or Home)"),
                          (self.drives, "Disks and pen drives; bar shows how full each is"),
                          (self.windows, "Other programs' windows: Click one to switch to it")):
            sec.title.setToolTip(what)
        for sec in self._sections():
            self.addWidget(sec)
        self.setChildrenCollapsible(False)
        self.splitterMoved.connect(lambda *_: setattr(self, "_weights", None))  # a handle dragged: the new shares count
        self.setHandleWidth(7)
        self._style_handles()
        self.reload()
        self.load_own_sections()
        self.apply_order()


    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if event.mimeData().hasUrls():
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        self.pin_dropped(event)

    def pin_dropped(self, event) -> None:
        """Items dropped anywhere on Place: Pinned to Bookmark, which shows itself if it was hidden (its tick in Pane > Place follows)."""
        paths = [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile() and Path(u.toLocalFile()).exists()]
        if not paths:
            event.ignore()
            return
        acts = getattr(self.window(), "_section_actions", {})
        if "Bookmark" in acts:
            acts["Bookmark"].setChecked(True)
        else:
            self.bookmark.setVisible(True)
        for path in paths:
            self.add_bookmark(path)
        event.acceptProposedAction()
    def save_order(self) -> None:
        """The sections' order in Place, kept beside the bookmarks (section_order.json)."""
        names = [self.widget(k).name for k in range(self.count()) if hasattr(self.widget(k), "name")]
        (Path(self._bookmarks_path).parent / "section_order.json").write_text(json.dumps(names, ensure_ascii=False), encoding="utf-8")

    def apply_order(self) -> None:
        try:
            names = json.loads((Path(self._bookmarks_path).parent / "section_order.json").read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        by_name = {sec.name: sec for sec in self._sections()}
        for k, name in enumerate(n for n in names if n in by_name):
            if self.indexOf(by_name[name]) >= 0:
                self.insertWidget(k, by_name[name])

    def _sections(self):
        return (self.favorites, self.bookmark, self.recent, self.drives, self.windows) + tuple(getattr(self, "own_sections", []))


    def _own_path(self):
        return Path(self._bookmarks_path).parent / "sections.json"

    def _save_own(self) -> None:
        data = [{"name": sec.name, "folders": list(sec.folders)} for sec in getattr(self, "own_sections", [])]
        self._own_path().write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")

    def _make_own(self, name: str, folders: list) -> _Section:
        sec = _Section(name, self)
        sec.own = True
        sec.folders = list(folders)
        sec.title.setToolTip("A section of one's own (right-click its heading to add folders, rename or remove it)")
        self.own_sections = getattr(self, "own_sections", []) + [sec]
        self.addWidget(sec)
        sec.set_folded(False)  # its heading with the fold arrow, as the others
        self._fill_own(sec)
        return sec

    def _fill_own(self, sec) -> None:
        sec.list.clear()
        for folder in sec.folders:
            self._add(sec.list, place_name(folder), folder)

    def load_own_sections(self) -> None:
        try:
            data = json.loads(self._own_path().read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return
        for entry in data if isinstance(data, list) else []:
            if isinstance(entry, dict) and entry.get("name"):
                self._make_own(str(entry["name"]), [f for f in entry.get("folders") or [] if isinstance(f, str)])

    def _folder_shown(self) -> str | None:
        win = self.window()
        view = win._active_view() if hasattr(win, "_active_view") else None
        return view.current_folder_path() if view is not None else None

    def new_section(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, "New section", "Name:")
        if not ok or not name.strip():
            return
        shown = self._folder_shown()
        self._make_own(name.strip(), [shown] if shown else [])
        self._save_own()

    def add_to_section(self, sec) -> None:
        shown = self._folder_shown()
        if shown and shown not in sec.folders:
            sec.folders.append(shown)
            self._fill_own(sec)
            self._save_own()

    def rename_section(self, sec) -> None:
        from PySide6.QtWidgets import QInputDialog

        name, ok = QInputDialog.getText(self, "Rename section", "Name:", text=sec.name)
        if ok and name.strip():
            sec.name = name.strip()
            sec.set_folded(sec.folded)
            self._save_own()

    def remove_section(self, sec) -> None:
        self.own_sections = [x for x in getattr(self, "own_sections", []) if x is not sec]
        sec.list.blockSignals(True)
        sec.list.clear()
        sec.hide()
        sec.deleteLater()  # not detached first: a detached widget is a stray window until deleted
        self._save_own()

    def sections(self):
        return self._sections()

    def move_section(self, sec, delta: int) -> None:
        """A section one place up (-1) or down (+1) in the pane (the order kept for next time)."""
        k = self.indexOf(sec)
        if k < 0:
            return
        to = max(0, min(self.count() - 1, k + delta))
        if to != k:
            self.insertWidget(to, sec)
            self.save_order()

    def take_back(self, sec, at=None) -> None:
        """A section that was moved out returns to the pane: where it was let go (`at`, a point on the screen), else in its order."""
        dock = sec.parentWidget()
        order = list(self._sections()).index(sec)
        if at is not None:
            here = self.mapFromGlobal(at)
            order = self.count()
            for k in range(self.count()):
                w = self.widget(k)
                if w.isVisible() and here.y() < w.geometry().center().y():
                    order = k
                    break
        self.insertWidget(min(order, self.count()), sec)
        if at is not None:
            self.save_order()
        sec.show()
        if dock is not None and dock is not self and hasattr(dock, "close"):
            dock.close()
            dock.deleteLater()


    def fill_windows(self) -> None:
        tree = self.windows.list
        tree.clear()
        for hwnd, title in _top_windows():
            it = QTreeWidgetItem([title])
            it.setData(0, Qt.UserRole + 4, hwnd)
            it.setToolTip(0, title)
            tree.addTopLevelItem(it)

    def _switch_to(self, item, _col=0) -> None:
        switch_to_window(item.data(0, Qt.UserRole + 4))



    def _style_handles(self) -> None:
        """A faint line between sections (drag it to give one more room)."""
        x2, y2 = ("1", "0") if self.orientation() == Qt.Horizontal else ("0", "1")
        line = "rgba(128,128,128,0.32)"
        self.setStyleSheet(
            f"Sidebar::handle {{ background: qlineargradient(x1:0, y1:0, x2:{x2}, y2:{y2}, stop:0 transparent, stop:0.42 transparent,"
            f" stop:0.43 {line}, stop:0.57 {line}, stop:0.58 transparent, stop:1 transparent); }}"
            "Sidebar::handle:hover { background: rgba(128,128,128,0.25); }")

    def set_across(self, across: bool) -> None:
        """Sections side by side (the pane at the top or bottom) or stacked."""
        self.setOrientation(Qt.Horizontal if across else Qt.Vertical)
        self._style_handles()
        self.setMaximumHeight(130 if across else 16777215)
        self.setMinimumHeight(0)


    # Sections whose items are a set few (not a growing list): only as tall as those items; Bookmark and Recent share what is left.
    FITTED = ("Library", "Disk Drive")

    def folded_names(self) -> list:
        return [s.name for s in self.sections() if s.folded]

    def fold_all(self, on: bool) -> None:
        for s in self.sections():
            s.set_folded(on)
        self.folded_changed.emit(self.folded_names())

    def set_folded(self, names) -> None:
        for s in self.sections():
            s.set_folded(s.name in (names or []))

    def fit_sections(self) -> None:
        try:
            self._fit_sections()
        except RuntimeError:
            pass  # a timer after its window closed (the trees are gone)

    def _fitted_height(self, sec) -> int | None:
        """The height a folded or fitted section needs (None: it shares what is left)."""
        if sec.folded:
            return sec.title.sizeHint().height() + 2
        if sec.name not in self.FITTED:
            return None
        tree = sec.list
        rows, item = 0, tree.topLevelItem(0)
        while item is not None:
            rows += 1
            item = tree.itemBelow(item)
        row_h = tree.sizeHintForRow(0) if tree.topLevelItemCount() else 20
        if sec.name == "Disk Drive":
            row_h = max(row_h, 34)  # the fill bar under each drive
        return sec.title.sizeHint().height() + max(rows, 1) * row_h + 2  # no slack under the last row

    def apply_name_fit(self) -> None:
        for sec in self._sections():
            sec.list.apply_name_fit()
            sec.list.doItemsLayout()
        self.fit_sections()

    def hold(self):
        """A change of the pane's layout (fold, unfold, expand) in one piece: nothing is drawn until the sizes are set, so the pane does not flicker or jump."""
        from contextlib import contextmanager

        @contextmanager
        def cm():
            first = getattr(self, "_held", 0) == 0
            if first:
                self._before = self.sizes()
                self.setUpdatesEnabled(False)
            self._held = getattr(self, "_held", 0) + 1
            try:
                yield
            finally:
                self._held -= 1
                if self._held == 0:
                    try:
                        self._relayout()
                    finally:
                        self.setUpdatesEnabled(True)
                        self._before = None

        return cm()

    def _relayout(self) -> None:
        """The sections that need a set height get it at once; the others share the rest as they did before (no pass through a wrong size)."""
        if self.orientation() != Qt.Vertical or not self.count():
            return
        before = getattr(self, "_before", None)
        if not before or len(before) != self.count():
            before = self.sizes()
        total = sum(before) or self.height()
        want: list[int | None] = []
        for k in range(self.count()):
            w = self.widget(k)
            if not isinstance(w, _Section) or w.isHidden():
                want.append(before[k])
                continue
            h = self._fitted_height(w)
            want.append(h)
        fixed = sum(h for h in want if h is not None)
        flex = [k for k, h in enumerate(want) if h is None]
        if not flex:
            return
        rest = max(total - fixed, 0)
        # The shares of the sharing sections are remembered (until one drags a handle), so folding and unfolding give back the same sizes to the pixel.
        names = [getattr(self.widget(k), "name", str(k)) for k in flex]
        kept = getattr(self, "_weights", None)
        if kept is None or set(kept) != set(names):
            kept = {n: max(before[k], 1) for n, k in zip(names, flex)}
            self._weights = kept
        weight = [kept[n] for n in names]
        new = [h if h is not None else 0 for h in want]
        used = 0
        for i, (k, wgt) in enumerate(zip(flex, weight)):
            new[k] = max(int(rest * wgt / sum(weight)), 24) if i < len(flex) - 1 else max(rest - used, 24)
            used += new[k]
        self.setSizes(new)

    def _fit_sections(self) -> None:
        with self.hold():
            for sec in self.sections():
                if sec.name not in self.FITTED or sec.folded:
                    continue
                sec.setMaximumHeight(self._fitted_height(sec))

    def _watch_files(self) -> None:
        """Bookmarks and Recent are files: when another window (or another Rill) changes them, this one shows the change too."""
        from PySide6.QtCore import QFileSystemWatcher, QTimer

        if getattr(self, "_watcher", None) is not None:
            return
        folder = self._bookmarks_path.parent
        self._watcher = QFileSystemWatcher(self)
        self._refill = QTimer(self, singleShot=True, interval=200)

        def refill():
            self._fill_bookmarks()
            if self.recent_scope == "shared":
                self._fill_recent()
            rewatch()

        def rewatch():
            # A file saved by replacing it drops out of the watch: watch again.
            have = set(self._watcher.files())
            for f in folder.glob("*"):
                if f.suffix in (".yaml", ".json") and str(f) not in have:
                    self._watcher.addPath(str(f))

        self._refill.timeout.connect(refill)
        if folder.is_dir():
            self._watcher.addPath(str(folder))
        rewatch()
        self._watcher.fileChanged.connect(lambda _p: self._refill.start())
        self._watcher.directoryChanged.connect(lambda _p: self._refill.start())

    def reload(self) -> None:
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, self.fit_sections)
        QTimer.singleShot(0, self._watch_files)

        for sec in self.sections():  # Headings in the language now in use (after a switch)
            sec.set_folded(sec.folded)
        self._fill_favorites()
        self._fill_bookmarks()
        self._fill_recent()
        # Drive sizes ask the disks; that waits until the window is up.
        QTimer.singleShot(0, self._fill_drives)
        QTimer.singleShot(0, self.fill_windows)
        # Programs come and go: The Window section is read again now and then.
        if not hasattr(self, "_window_clock"):
            self._window_clock = QTimer(self)
            self._window_clock.timeout.connect(lambda: self.windows.isVisible() and self.fill_windows())
            self._window_clock.start(4000)

    def _add(self, parent, label: str, path: str, *, icon: QIcon | None = None, tip: str = "", expandable: bool = True) -> QTreeWidgetItem:
        item = QTreeWidgetItem([label])
        item.setData(0, _PLACE_ROLE, path)
        if tip:
            item.setToolTip(0, tip)
        if icon is None and path:
            icon = folder_icon(path)
        if icon is not None:
            item.setIcon(0, icon)
        if expandable and path and not Path(path).is_file():
            # The arrow shows before the folder is read; reading waits until it is opened (a bookmarked file has nothing to unfold).
            item.setChildIndicatorPolicy(QTreeWidgetItem.ShowIndicator)
        if isinstance(parent, QTreeWidget):
            parent.addTopLevelItem(item)
        else:
            parent.addChild(item)
        return item

    def _on_expanded(self, item: QTreeWidgetItem) -> None:
        path = item.data(0, _PLACE_ROLE)
        if not path:
            return
        if self.expand_mode == "beside":
            item.setExpanded(False)
            self._list_beside(item)
            return
        if item.data(0, _LOADED_ROLE):
            return
        item.setData(0, _LOADED_ROLE, True)
        subs = _subfolders(path)
        for d in subs:
            self._add(item, d.name, str(d))
        if not subs:
            item.setChildIndicatorPolicy(QTreeWidgetItem.DontShowIndicator)

    def _list_beside(self, item: QTreeWidgetItem) -> None:
        """The folders inside, as a list attached to the right of the item."""
        tree = item.treeWidget()
        rect = tree.visualItemRect(item)
        m = QMenu(self)
        subs = _subfolders(item.data(0, _PLACE_ROLE))
        for d in subs:
            m.addAction(d.name.replace("&", "&&"), lambda d=d: self.navigate_here.emit(str(d)))
        if not subs:
            m.addAction("No folder").setEnabled(False)
        m.exec(tree.viewport().mapToGlobal(rect.topRight()))

    def _fill_favorites(self) -> None:
        self.favorites.list.clear()
        from .i18n import t

        for label, path in standard_places():
            self._add(self.favorites.list, t(label), path)
        self._fit(self.favorites)

    def _group_looks(self) -> dict:
        try:
            return json.loads(self._group_look_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}

    def _set_group_look(self, group: str, shape: str | None = None, color: str | None = None, reset: bool = False, **more) -> None:
        """Changes a group's look (shape, color, and fill, color2, image or emoji); `reset` drops it."""
        looks = self._group_looks()
        if reset:
            looks.pop(group, None)
            self._group_look_path.write_text(json.dumps(looks, indent=1), encoding="utf-8")
            self._fill_bookmarks()
            return
        look = looks.get(group, {"shape": "Circle", "color": "Blue"})
        if shape:
            look["shape"] = shape
        if color:
            look["color"] = color
        for k, v in more.items():
            if v is None:
                look.pop(k, None)
            else:
                look[k] = v
        looks[group] = look
        self._group_look_path.parent.mkdir(parents=True, exist_ok=True)
        self._group_look_path.write_text(json.dumps(looks, indent=1), encoding="utf-8")
        self._fill_bookmarks()

    def _fill_bookmarks(self) -> None:
        tree = self.bookmark.list
        tree.clear()
        colors = bookmarks.load_colors(self._bookmarks_path)
        groups = bookmarks.load_groups(self._bookmarks_path)
        paths = bookmarks.load(self._bookmarks_path)
        looks = self._group_looks()
        try:
            self._badges(paths, colors, groups, looks)
        except Exception as exc:  # a damaged file must not keep Rill from starting
            print("Rill: bookmark badges skipped:", exc, file=sys.stderr)

        def icon_for(path):
            return None  # its own icon; the badge (or the ribbon) after the name, as in the cascade

        # Ungrouped bookmarks first, then each group with its icon, unfolded.
        for path in [p for p in paths if p not in groups]:
            self._add(tree, place_name(path), path, icon=icon_for(path))
        for group in sorted(set(groups.values())):
            look = looks.get(group, {"shape": "Circle", "color": "Blue"})
            head = QTreeWidgetItem([group])
            head.setData(0, Qt.UserRole + 2, group)
            head.setIcon(0, look_icon(look))
            f = head.font(0)
            f.setBold(True)
            head.setFont(0, f)
            head.setFlags(Qt.ItemIsEnabled)
            tree.addTopLevelItem(head)
            for path in [p for p in paths if groups.get(p) == group]:
                self._add(head, place_name(path), path, icon=icon_for(path))
            head.setExpanded(True)

    def _badges(self, paths, colors, groups, looks) -> None:
        """Each bookmark's badges for the lists, side by side: its own (one or more), its colour label, its group's; a small ribbon if none."""
        import os

        from .file_view import _DirectoryArrowDelegate

        found, named, effects = {}, {}, {}
        for p in paths:
            icons, names = [], []
            # One badge at most, a shape (extra badges and emoji are parked).
            own = [looks["@" + p]] if looks.get("@" + p) and not looks["@" + p].get("emoji") else []
            for look in own:
                icons.append(look_icon(look))
                names.append(look_name(look))
            if p in colors and colors[p] in BOOKMARK_COLORS:
                icons.append(shape_icon("Circle", BOOKMARK_COLORS[colors[p]]))
                names.append(colors[p])
            if p in groups:
                icons.append(look_icon(looks.get(groups[p], {"shape": "Circle", "color": "Blue"})))
                names.append(groups[p])
            key = os.path.normcase(os.path.normpath(p))
            if icons:
                found[key], named[key] = icons, names
            if own and own[0].get("effect"):
                effects[key] = own[0]["effect"]
        # Any item may carry badges of its own, bookmarked or not.
        marked = {os.path.normcase(os.path.normpath(p)) for p in paths}
        for k in list(looks):
            if k[:1] != "@":
                continue
            p = k[1:]
            key = os.path.normcase(os.path.normpath(p))
            if key in marked or key in found:
                continue
            own = [looks["@" + p]] if looks.get("@" + p) and not looks["@" + p].get("emoji") else []
            if own:
                found[key] = [look_icon(look) for look in own]
                named[key] = [look_name(look) for look in own]
                if own[0].get("effect"):
                    effects[key] = own[0]["effect"]
        _DirectoryArrowDelegate.badges = found
        _DirectoryArrowDelegate.badge_names = named
        _DirectoryArrowDelegate.badge_effects = effects
        _DirectoryArrowDelegate.bookmarked = marked
        self.badges_changed.emit()

    def _load_recent(self) -> list[str]:
        """Recent: the window's own list (it starts as the list there was when it opened), or with recent_scope "shared", every window's."""
        if self.recent_scope != "shared" and self._own_recent is not None:
            return list(self._own_recent)
        try:
            return json.loads(self._recent_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    recent_max = RECENT_MAX

    def _fill_recent(self) -> None:
        """Folders that still exist (one on a drive taken out, or deleted, waits in the list until it is back)."""
        if getattr(self, "_machine_hidden", False):
            return  # pictures for the documents: nothing of this computer
        if self._own_recent is None:
            self._own_recent = self._file_recent()
        self.recent.list.clear()
        paths = [p for p in self._load_recent() if Path(p).is_dir()][: self.recent_max]
        for path, (name, parent) in zip(paths, self.recent_parts(paths)):
            item = self._add(self.recent.list, name, native(path))
            if parent:
                item.setData(0, _PARENT_ROLE, parent)  # drawn in grey by the delegate; the item's text stays the name

    @staticmethod
    def recent_labels(paths: list[str]) -> list[str]:
        """The name of each folder; two folders with the same name carry the name of their parent after it ("Documents (Projects)"), as many parents as it takes to tell them apart."""
        return [f"{name} ({parent})" if parent else name for name, parent in Sidebar.recent_parts(paths)]

    @staticmethod
    def recent_parts(paths: list[str]) -> list[tuple[str, str]]:
        """Each folder as (name, parent): the parent is empty unless another folder has the same name, and then it is as many parents as it takes to tell them apart (the window draws it in grey)."""
        names = [place_name(p) for p in paths]
        out = [(n, "") for n in names]
        for i, p in enumerate(paths):
            same = [j for j, n in enumerate(names) if n.casefold() == names[i].casefold()]
            if len(same) < 2:
                continue
            depth = 1
            while depth < 8:
                tails = {j: tuple(x.casefold() for x in Path(paths[j]).parts[-1 - depth : -1]) for j in same}
                if len({tails[j] for j in same}) == len(same) or all(len(Path(paths[j]).parts) <= depth + 1 for j in same):
                    break
                depth += 1
            parents = Path(p).parts[-1 - depth : -1]
            out[i] = (names[i], place_name(str(Path(*parents))) if len(parents) == 1 else "/".join(parents)) if parents else (names[i], "")
        return out

    def add_recent(self, path: str) -> None:
        """The folder goes to the top of Recent. Not drives or the home folder (they have places of their own)."""
        if self.private or not path or not Path(path).is_dir():
            return
        path = native(str(Path(path)))
        if Path(path).parent == Path(path) or Path(path) == Path(QDir.homePath()):
            return
        keep = max(self.recent_max, RECENT_MAX) * 2
        items = [p for p in self._load_recent() if native(p) != path]
        items.insert(0, path)
        if self.recent_scope != "shared":
            self._own_recent = items[:keep]
        # The file has every window's (a new window, and the next start, begin with it).
        everyone = [p for p in self._file_recent() if native(p) != path]
        everyone.insert(0, path)
        self._recent_path.parent.mkdir(parents=True, exist_ok=True)
        self._recent_path.write_text(json.dumps(everyone[:keep]), encoding="utf-8")
        self._fill_recent()

    def _file_recent(self) -> list[str]:
        try:
            return json.loads(self._recent_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return []

    def _remove_recent(self, path: str) -> None:
        if self.recent_scope != "shared" and self._own_recent is not None:
            self._own_recent = [p for p in self._own_recent if p != path]
        items = [p for p in self._file_recent() if p != path]
        self._recent_path.write_text(json.dumps(items), encoding="utf-8")
        self._fill_recent()

    def _fill_drives(self) -> None:
        if getattr(self, "_machine_hidden", False):
            return  # pictures for the documents: nothing of this computer
        from PySide6.QtCore import QTimer

        QTimer.singleShot(0, self.fit_sections)
        self.drives.list.clear()
        for label, root in mounted_volumes():
            info = QStorageInfo(root)
            free, total = info.bytesAvailable(), info.bytesTotal()
            fs = bytes(info.fileSystemType()).decode("ascii", "ignore")
            name = place_name(root)
            own = label if label and native(label) != native(root) and label != root else ""
            shown = f"{name} {own}".rstrip()  # one space between the drive and its label
            tip = f"{native(root)}{'  ' + own if own else ''}\n{fs}\nFree {_size(free)} of {_size(total)}"
            item = self._add(self.drives.list, shown, root, tip=tip)
            item.setData(0, Qt.UserRole + 3, own)
            item.setData(0, Qt.UserRole + 5, (total - free) / total if total else 0.0)
        self._fit(self.drives)

    def _fit(self, sec: _Section) -> None:
        """A fixed list (Favorite, Disk Drive) starts tall enough for all its rows."""
        n = max(sec.count(), 1)
        row = 22
        sec.list.setMinimumHeight(min(n, 6) * row + 6)

    def hide_machine_details(self) -> None:
        """For screenshots: No drives and no recent folders of this computer (not filled again later either)."""
        self._machine_hidden = True
        self.drives.list.clear()
        self.recent.list.clear()

    def add_bookmark(self, path: str) -> None:
        bookmarks.add(self._bookmarks_path, native(path))
        self._fill_bookmarks()
        # Shown where it went: Bookmark opened (unhidden, unfolded) if it was not in view.
        sec = self.bookmark
        if not sec.isVisible():
            sec.setVisible(True)
        if getattr(sec, "folded", False):
            sec.set_folded(False)

    def remove_bookmark(self, path: str) -> None:
        bookmarks.remove(self._bookmarks_path, path)
        self._fill_bookmarks()


    def eventFilter(self, obj, event) -> bool:
        from PySide6.QtCore import QEvent

        if event.type() == QEvent.ToolTip:
            tree = obj.parent()
            item = tree.itemAt(event.pos())
            path = item.data(0, _PLACE_ROLE) if item else None
            if path and tree is not self.drives.list:
                from PySide6.QtWidgets import QToolTip

                QToolTip.showText(event.globalPos(), self.place_tip(path, tree), tree)
                return True
            return False
        if event.type() == QEvent.MouseButtonPress:
            tree = obj.parent()
            item = tree.itemAt(event.position().toPoint())
            path = item.data(0, _PLACE_ROLE) if item else None
            if path and (event.button() == Qt.MiddleButton or event.modifiers() & Qt.ControlModifier):
                self.navigate_new_tab.emit(path)
                return True
        return False

    def place_tip(self, path: str, tree=None) -> str:
        """What hovering over a place tells (as Explorer does): where it is, when it was changed and made, what is in it (the first few names), a file's kind and size, and its badges and group if bookmarked."""
        import os

        from PySide6.QtCore import QDateTime

        from .file_view import badge_of
        from .i18n import date_text
        from .i18n import t as _t
        from .names import count, kind_of

        def when(secs):
            return date_text(QDateTime.fromSecsSinceEpoch(int(secs)))

        lines = [native(path)]
        try:
            st = os.stat(path)
        except OSError:
            return native(path) + "\n" + _t("Not found now (a drive taken out, or moved)")
        if Path(path).is_dir():
            folders, files, n = [], [], 0
            try:
                with os.scandir(path) as it:
                    for e in it:
                        n += 1
                        if n > 2000:
                            break
                        (folders if e.is_dir(follow_symlinks=False) else files).append(e.name)
            except OSError:
                lines.append(_t("Not readable (no permission)"))
            more = "+" if n > 2000 else ""
            if n == 0:
                lines.append(_t("Empty"))
            else:
                lines.append(", ".join(x for x in (count(len(folders), "folder") + more if folders else "",
                                                   count(len(files), "file") + more if files else "") if x))
            pick = getattr(self, "tip_files", "newest")
            if files and pick != "none":
                def stat(name):
                    try:
                        st_ = os.stat(os.path.join(path, name))
                        return st_.st_mtime if pick == "newest" else st_.st_size
                    except OSError:
                        return 0

                top = sorted(files[:500], key=stat, reverse=True)[:3]
                short = [x if len(x) <= 28 else x[:16] + "..." + x[-9:] for x in top]
                lines.append(_t("Newest" if pick == "newest" else "Largest") + ": " + ", ".join(short))
        else:
            kind = kind_of(Path(path).name)
            from .file_view import _human_size

            lines.append(f"{_t(kind + ' file') if kind else _t('File')}, {_human_size(st.st_size)}")
        lines.append(f"{_t('Modified')}: {when(st.st_mtime)}")
        if os.name == "nt":
            lines.append(f"{_t('Created')}: {when(st.st_ctime)}")
        if tree is self.bookmark.list or badge_of(path):
            names = badge_of(path)
            if names and names != ["Ribbon"]:
                lines.append(_t("Badge") + ": " + ", ".join(_t(n) for n in names))
            group = bookmarks.load_groups(self._bookmarks_path).get(path)
            if group:
                lines.append(f"{_t('Group')}: {group}")
        if tree is self.recent.list:
            items = [native(p) for p in self._load_recent()]
            if native(path) in items:
                lines.append(_t(f"Opened {('last' if items.index(native(path)) == 0 else 'earlier')}"
                                + (" in this window" if self.recent_scope != "shared" else "")))
        return "\n".join(lines)

    def _on_activated(self, item: QTreeWidgetItem, _column: int = 0) -> None:
        path = item.data(0, _PLACE_ROLE)
        if path:
            self.navigate_here.emit(path)

    def _show_context_menu(self, tree: QTreeWidget, pos) -> None:
        item = tree.itemAt(pos)
        if item is None:
            # The empty part of a section: the section itself.
            sec = next((s for s in self._sections() if s.list is tree), None)
            menu = QMenu(self)
            menu.addAction("Refresh", self.reload)
            if sec is not None:
                menu.addAction("Moving out as a panel", lambda: self.move_out.emit(sec))
                menu.addAction("Hiding", lambda: sec.setVisible(False))
            if tree is self.bookmark.list:
                menu.addAction("Pinning folder shown", self.pin_current.emit)
            menu.exec(tree.viewport().mapToGlobal(pos))
            return
        group = item.data(0, Qt.UserRole + 2)
        if group:
            self._group_menu(tree, pos, group)
            return
        path = item.data(0, _PLACE_ROLE)
        if not path:
            return
        if item.parent() is not None or tree is not self.bookmark.list or path not in bookmarks.load(self._bookmarks_path):
            menu = QMenu(self)
            menu.addAction("Opening in new tab", lambda: self.navigate_new_tab.emit(path))
            menu.addAction("Opening in terminal", lambda: getattr(self.window(), "open_terminal_at", lambda p: None)(path))
            from . import shell_ops as _ops

            menu.addAction("Showing in " + _ops.file_manager_name(), lambda: _ops.show_in_file_manager(path))
            if tree is self.recent.list and item.parent() is None:
                menu.addAction("Removal from Recent", lambda: self._remove_recent(path))
            # Bookmark, as everywhere else in Rill (it was "Pin", and with Bookmark hidden it seemed to do nothing); the path compared in the form bookmarks keep.
            pinned = native(path) in bookmarks.load(self._bookmarks_path) or path in bookmarks.load(self._bookmarks_path)
            if pinned:
                menu.addAction("Bookmark removal", lambda: self.remove_bookmark(native(path)))
            else:
                menu.addAction("Bookmark", lambda: self.add_bookmark(path))
            if tree is self.drives.list and item.parent() is None:
                # Eject is always listed; it is on only for a drive that can be ejected.
                def eject():
                    from . import device

                    device.eject(path)
                    self._fill_drives()

                a = menu.addAction("Eject", eject)
                a.setEnabled(_is_removable(path))
                menu.addAction("Refresh", self._fill_drives)
            menu.addSeparator()
            self._native_menu(menu, path)
            menu.addAction("Properties", lambda: self.properties.emit(path))
            menu.exec(tree.viewport().mapToGlobal(pos))
            return
        self._bookmark_menu(tree, pos, path)

    def _native_menu(self, menu, path: str) -> None:
        """Windows' own menu for the place (other programs' commands too)."""
        from . import shell_ops as ops

        more = menu.addMenu("More options")

        def fill():
            more.clear()
            for name, verb in ops.native_verbs(path):
                if "Retrieving" not in name:
                    more.addAction(name.replace("&&", "&"), lambda v=verb: v.DoIt())
            if more.isEmpty():
                more.addAction("Nothing more").setEnabled(False)

        more.aboutToShow.connect(fill)

    def _group_menu(self, tree, pos, group: str) -> None:
        menu = QMenu(self)
        self._look_menu(menu, group)
        menu.exec(tree.viewport().mapToGlobal(pos))

    def _look_menu(self, menu: QMenu, group: str, emoji: bool = True) -> None:
        """A badge's look, for a group or (key "@<path>") one item: Each shape opens its fills (one colour, two colours, the rainbow); an emoji sits among the shapes."""
        look = self._group_looks().get(group, {"shape": "Circle", "color": "Blue"})
        for shape in SHAPES:
            sm = menu.addMenu(look_icon({**look, "shape": shape, "image": None, "emoji": None}), _t(shape))
            self._fill_menu(sm, shape, lambda **kw: self._set_group_look(group, image=None, emoji=None, **kw))
        if emoji:  # a bookmark group's look only; an item's badge is a shape
            menu.addAction(_t("Emoji..."), lambda: self._ask_emoji(group))
        if look.get("image") or look.get("emoji"):
            menu.addAction("Shape again", lambda: self._set_group_look(group, image=None, emoji=None))

    def _fill_menu(self, sm: QMenu, shape: str, apply) -> None:
        """A shape's fills: Solid (one colour), Gradient (the first colour, then the second), Rainbow; apply(**look) sets the chosen one."""
        names = list(BOOKMARK_COLORS)
        one = sm.addMenu(_t("Solid"))
        for n in names:
            one.addAction(look_icon({"shape": shape, "color": n}), _t(n),
                          lambda n=n: apply(shape=shape, color=n, fill="solid", colors=None, color2=None))
        # Two colors, each flat, in halves: top and bottom, or left and right (no gradient).
        two = sm.addMenu(_t("Two colors"))
        for way, fill in (("Top and bottom", "halves_v"), ("Left and right", "halves_h")):
            side = two.addMenu(_t(way))
            for n in names:
                first = side.addMenu(look_icon({"shape": shape, "color": n}), _t(n))
                for m in names:
                    if m != n:
                        first.addAction(look_icon({"shape": shape, "color": n, "fill": fill, "colors": [m]}), _t(m),
                                        lambda n=n, m=m, f=fill: apply(shape=shape, color=n, fill=f, colors=[m], color2=None))
        # The rainbow either way: Red to violet, or violet to red.
        for label, bow in (("Rainbow (red to violet)", list(RAINBOW_NAMES)), ("Rainbow (violet to red)", list(RAINBOW_NAMES)[::-1])):
            rainbow = {"shape": shape, "color": bow[0], "fill": "gradient", "colors": bow[1:]}
            sm.addAction(look_icon(rainbow), _t(label),
                         lambda b=bow: apply(shape=shape, color=b[0], fill="gradient", colors=b[1:], color2=None))

    def _add_badge(self, path: str, look: dict | None) -> None:
        """One more badge for a bookmark (None: ask for an emoji)."""
        if look is None:
            from .emoji_picker import pick_emoji

            chosen = pick_emoji(self)
            if not chosen:
                return
            # Each emoji a badge of its own (counted on its own in sorting and grouping).
            looks = self._group_looks()
            looks.setdefault("+" + path, []).extend({"emoji": e} for e in chosen)
            self._write_looks(looks)
            return
        looks = self._group_looks()
        looks.setdefault("+" + path, []).append(look)
        self._write_looks(looks)

    def _clear_badges(self, path: str) -> None:
        """Every badge of the item gone at once."""
        looks = self._group_looks()
        looks.pop("@" + path, None)
        looks.pop("+" + path, None)
        self._write_looks(looks)

    def _remove_first_badge(self, path: str) -> None:
        """The first badge goes; the next one (if any) takes its place."""
        looks = self._group_looks()
        extra = looks.get("+" + path, [])
        if extra:
            looks["@" + path] = extra.pop(0)
            if not extra:
                looks.pop("+" + path, None)
        else:
            looks.pop("@" + path, None)
        self._write_looks(looks)

    def _remove_badge(self, path: str, k: int) -> None:
        looks = self._group_looks()
        extra = looks.get("+" + path, [])
        if 0 <= k < len(extra):
            extra.pop(k)
        if not extra:
            looks.pop("+" + path, None)
        self._write_looks(looks)

    def _write_looks(self, looks: dict) -> None:
        self._group_look_path.parent.mkdir(parents=True, exist_ok=True)
        self._group_look_path.write_text(json.dumps(looks, indent=1), encoding="utf-8")
        self._fill_bookmarks()

    def _ask_emoji(self, key: str) -> None:
        """An emoji as the badge, from the picker (found by name, or typed)."""
        from .emoji_picker import pick_emoji

        chosen = pick_emoji(self)
        if not chosen:
            return
        self._set_group_look(key, emoji=chosen[0], image=None)
        # More than one: The rest as further badges of the same item.
        if len(chosen) > 1 and key.startswith("@"):
            looks = self._group_looks()
            looks.setdefault("+" + key[1:], []).extend({"emoji": e} for e in chosen[1:])
            self._write_looks(looks)

    def _group_picture(self, group: str) -> None:
        from PySide6.QtWidgets import QFileDialog

        path, _ = QFileDialog.getOpenFileName(self, f"Picture for {group}", "", "Pictures (*.png *.ico *.svg *.jpg)")
        if path:
            self._set_group_look(group, image=path)

    def _bookmark_menu(self, tree, pos, path) -> None:
        menu = QMenu(self)
        opening = menu.addMenu("Opening")
        opening.addAction("New tab", lambda: self.navigate_new_tab.emit(path))
        opening.addAction("New window", lambda: self.navigate_new_window.emit(path))
        menu.addAction("Unpinning", lambda: (bookmarks.remove(self._bookmarks_path, path), self._fill_bookmarks()))

        def move_to_group():
            existing = sorted(set(bookmarks.load_groups(self._bookmarks_path).values()))
            current = bookmarks.load_groups(self._bookmarks_path).get(path, "")
            name, ok = QInputDialog.getItem(
                self, "Move to group", "Group (empty for none):", [current] + [g for g in existing if g != current], 0, True
            )
            if ok:
                bookmarks.set_group(self._bookmarks_path, path, name)
                self._fill_bookmarks()

        menu.addAction("Moving to group...", move_to_group)
        badge = menu.addMenu("Badge")
        self.badge_menu_for(badge, path)
        menu.exec(tree.viewport().mapToGlobal(pos))

    def badge_menu_for(self, badge, path: str) -> None:
        """An item's badge: One at most (a shape and its fill), or none. (Several badges, and emoji as badges, are parked: rill/TODO.md.)"""
        own = self._group_looks().get("@" + path)
        if own:
            badge.addAction(_t("(No badge)"), lambda: self._clear_badges(path))
            badge.addSeparator()
        self._look_menu(badge, "@" + path, emoji=False)
        if own:
            # How the badge stands out from the name: Its own choice, or the one in Settings.
            effect = badge.addMenu(_t("Effect"))
            current = own.get("effect")
            for label, key in (("As in Settings", None), ("(None)", "none"), ("Halo", "halo"), ("Glow", "glow"), ("Pulse", "pulse"),
                               ("Bounce", "bounce"), ("Glitter", "glitter")):
                act = effect.addAction(_t(label), lambda k=key: self._set_group_look("@" + path, effect=k))
                act.setCheckable(True)
                act.setChecked(current == key)


def window_icon(hwnd: int):
    """A window's own small icon (as the taskbar shows it), or None."""
    if sys.platform != "win32":
        return None
    import ctypes

    from PySide6.QtGui import QIcon, QImage, QPixmap

    u = ctypes.windll.user32
    u.SendMessageTimeoutW.restype = ctypes.c_ssize_t
    res = ctypes.c_size_t(0)
    h = 0
    for which in (2, 0, 1):  # ICON_SMALL2, ICON_SMALL, ICON_BIG
        if u.SendMessageTimeoutW(hwnd, 0x7F, which, 0, 2, 50, ctypes.byref(res)) and res.value:
            h = res.value
            break
    if not h:
        u.GetClassLongPtrW.restype = ctypes.c_size_t
        h = u.GetClassLongPtrW(hwnd, -34) or u.GetClassLongPtrW(hwnd, -14)  # GCLP_HICONSM, GCLP_HICON
    if not h:
        return None
    img = QImage.fromHICON(h)
    return QIcon(QPixmap.fromImage(img)) if not img.isNull() else None


def window_program(hwnd: int) -> str:
    """The program a window belongs to (its file name, e.g. chrome.exe)."""
    if sys.platform != "win32":
        return ""
    import ctypes
    from ctypes import wintypes

    pid = wintypes.DWORD()
    ctypes.windll.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
    try:
        import psutil

        return psutil.Process(pid.value).name()
    except Exception:
        return str(pid.value)


def switch_to_window(hwnd) -> None:
    """Brings another program's window to the front, as Alt+Tab does."""
    if not hwnd or sys.platform != "win32":
        return
    import ctypes

    u = ctypes.windll.user32
    if u.IsIconic(hwnd):
        u.ShowWindow(hwnd, 9)  # restore
    # Windows lets a program hand the foreground on only in some cases;
    # a tap of Alt and sharing input with the window now in front are what Alt+Tab itself relies on.
    k32 = ctypes.windll.kernel32
    front = u.GetForegroundWindow()
    here = k32.GetCurrentThreadId()
    there = u.GetWindowThreadProcessId(front, None)
    u.keybd_event(0x12, 0, 0, 0)
    u.keybd_event(0x12, 0, 2, 0)
    attached = there != here and u.AttachThreadInput(here, there, True)
    u.BringWindowToTop(hwnd)
    u.SetForegroundWindow(hwnd)
    u.SetFocus(hwnd)
    if attached:
        u.AttachThreadInput(here, there, False)
