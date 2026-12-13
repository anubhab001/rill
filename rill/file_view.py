"""The main content area: a Miller-column (macOS Finder-style cascading) browser. Clicking a folder opens its contents in a new column to the right, rather than replacing the current view.
"""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import (
    QDir,
    QEvent,
    QFile,
    QFileInfo,
    QMimeData,
    QModelIndex,
    QObject,
    QPersistentModelIndex,
    QPointF,
    QRect,
    QRectF,
    QSize,
    Qt,
    QUrl,
    QVariantAnimation,
    Signal,
)
from PySide6.QtGui import (
    QColor,
    QGuiApplication,
    QKeySequence,
    QLinearGradient,
    QPainter,
    QPalette,
    QPen,
    QPolygonF,
    QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileSystemModel,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QListView,
    QMenu,
    QMessageBox,
    QScrollArea,
    QScrollBar,
    QSizePolicy,
    QSplitter,
    QStyle,
    QStyledItemDelegate,
    QStyleOptionViewItem,
    QToolTip,
    QVBoxLayout,
    QWidget,
)

from .clipboard import FileClipboard


def droppable(mime) -> bool:
    # edition: remote
    if mime.hasFormat("application/x-rill-remote"):
        return True
    # edition: end
    return mime.hasUrls() or mime.hasImage() or mime.hasText()
from .operations import CLASH_CHOICES, History, Step, Transfer, remove_tree


def new_shared_model(parent=None, show_hidden: bool = True) -> QFileSystemModel:
    """One QFileSystemModel, shared by every tab's FileView. Each tab having its own would mean one full filesystem scan/watch per tab, which is both wasteful and (observed on a real machine with active antivirus scanning) slow enough to make the UI feel hung."""
    from .filemodel import FileModel
    from .iconpack import provider

    model = FileModel(parent)

    model.setIconProvider(provider())
    model.setRootPath(QDir.rootPath())
    set_show_hidden(model, show_hidden)
    return model


SORT_LABELS = (("Name", "name"), ("Modified", "modified"), ("Size", "size"), ("Type", "type"), ("Bookmark", "bookmark"),
               ("Pattern...", "regex"))


def set_sort(model: QFileSystemModel, key: str, descending: bool) -> None:
    """Sorts every column of every tab (the model is shared). Folders stay grouped ahead of files, as QFileSystemModel always places them."""
    from .theme import SORT_COLUMNS

    if hasattr(model, "sort_by"):
        model.sort_by(None if key in SORT_COLUMNS else key, SORT_COLUMNS.get(key, 0), descending)
    else:
        model.sort(SORT_COLUMNS.get(key, 0), Qt.DescendingOrder if descending else Qt.AscendingOrder)


def add_sort_menu(menu: QMenu, current: str, descending: bool, on_choose) -> QMenu:
    """Sorting: The key (one of several) and the direction (Ascending or Descending), each an exclusive choice; on_choose(key, descending)."""
    from PySide6.QtGui import QActionGroup

    sub = menu.addMenu("Sorting")
    state = {"key": current, "down": descending}
    keys = QActionGroup(sub)
    for label, key in SORT_LABELS:
        a = sub.addAction(label)
        a.setCheckable(True)
        a.setChecked(key == current)
        keys.addAction(a)
        a.triggered.connect(lambda _=False, k=key: (state.update(key=k), on_choose(k, state["down"])))
    sub.addSeparator()
    ways = QActionGroup(sub)
    for label, down in (("Ascending", False), ("Descending", True)):
        a = sub.addAction(label)
        a.setCheckable(True)
        a.setChecked(down == descending)
        ways.addAction(a)
        a.triggered.connect(lambda _=False, d=down: (state.update(down=d), on_choose(state["key"], d)))
    return sub


def set_show_hidden(model: QFileSystemModel, show: bool) -> None:
    base = QDir.AllEntries | QDir.NoDotAndDotDot | QDir.AllDirs
    model.setFilter(base | QDir.Hidden if show else base)
    if hasattr(model, "set_hiding"):  # items hidden by name come back too
        from .filemodel import HIDE

        model.set_hiding(HIDE["patterns"], show)


_children_seen: dict[str, tuple[bool, float]] = {}


def forget_children(path: str) -> None:
    _children_seen.pop(path, None)


def _has_children(model, index) -> bool:
    """Whether a directory has anything in it, asked of the disk directly: QFileSystemModel loads folders in the background, so its own row count reads 0 for any folder not loaded yet, and a folder would wrongly look empty (and not open) until then. Answers are kept a few seconds, so painting does not list the disk again on every repaint."""
    import time

    path = model.filePath(index)
    if not path:
        return False
    now = time.monotonic()
    hit = _children_seen.get(path)
    if hit and now - hit[1] < 5.0:
        return hit[0]
    answer = not QDir(path).isEmpty(model.filter())
    _children_seen[path] = (answer, now)
    if len(_children_seen) > 5000:
        _children_seen.clear()
    return answer


def _human_size(num_bytes: int) -> str:
    from .i18n import digits, unit

    size = float(num_bytes)
    for u in ("B", "KB", "MB", "GB", "TB"):
        if size < 1024 or u == "TB":
            return digits(f"{size:.0f} {unit(u)}" if u == "B" else f"{size:.1f} {unit(u)}")
        size /= 1024
    return digits(f"{size:.1f} {unit('TB')}")


def _paint_badge(painter, icon, rect, motion, palette) -> None:
    """One badge, moving as badge_motion says (all badges in step, a slow cycle of about two seconds)."""
    import math
    import time

    if motion not in ("halo", "glow", "pulse", "bounce", "glitter"):
        icon.paint(painter, rect)
        return
    if motion != "halo":
        _Marks.moving = True
    wave = 0.5 + 0.5 * math.sin(time.monotonic() * math.pi) if motion != "halo" else 0.6  # 0 .. 1; a halo stays still
    painter.save()
    painter.setRenderHint(painter.RenderHint.Antialiasing)
    # The badge's own colour (its centre), for its halo.
    img = icon.pixmap(rect.size()).toImage()
    own = img.pixelColor(img.width() // 2, img.height() // 2) if not img.isNull() else palette.color(QPalette.Highlight)
    if own.alpha() < 128:
        own = palette.color(QPalette.Highlight)
    if motion == "glitter":
        # Very small sparkles in random colors around the badge, lit in turn (the badge itself unchanged).
        icon.paint(painter, rect)
        from .progress_themes import sparkles

        sparkles(painter, QRectF(rect).adjusted(-3, -3, 3, 3), time.monotonic(), count=6, size=0.55)
    elif motion in ("glow", "halo"):
        from PySide6.QtGui import QRadialGradient

        # A soft disc of the badge's colour behind it, and a fine ring round it; a glow breathes (stronger and wider, then fainter).
        reach = rect.width() * (0.95 + 0.25 * wave)
        g = QRadialGradient(QPointF(rect.center()), reach)
        c = QColor(own)
        c.setAlpha(int(70 + 120 * wave))
        g.setColorAt(0, c)
        g.setColorAt(0.55, c)
        c.setAlpha(0)
        g.setColorAt(1, c)
        painter.setPen(Qt.NoPen)
        painter.setBrush(g)
        painter.drawEllipse(QPointF(rect.center()), reach, reach)
        ring = QColor(own)
        ring.setAlpha(int(140 + 100 * wave))
        painter.setPen(QPen(ring, 1.0))
        painter.setBrush(Qt.NoBrush)
        painter.drawEllipse(QPointF(rect.center()), rect.width() * 0.78, rect.width() * 0.78)
        icon.paint(painter, rect)
    elif motion == "pulse":
        k = 0.6 + 0.55 * wave  # the same shape, from small to a little larger than at rest
        w = rect.width() * k
        icon.paint(painter, QRect(int(rect.center().x() - w / 2 + 0.5), int(rect.center().y() - w / 2 + 0.5), int(w), int(w)))
    else:
        hop = int(round(5 * abs(math.sin(time.monotonic() * math.pi))))
        icon.paint(painter, rect.translated(0, -hop))
    painter.restore()


class _MotionClock:
    """Repaints the item views while a badge moves (about 20 times a second); idle when no moving badge was drawn."""

    timer = None

    @classmethod
    def start(cls) -> None:
        from PySide6.QtCore import QTimer

        if cls.timer is None:
            cls.timer = QTimer()
            from . import timing

            cls.timer.setInterval(max(10, timing.ms("motion_frame_ms")))
            cls.timer.timeout.connect(cls._tick)
        if not cls.timer.isActive():
            cls.timer.start()

    @classmethod
    def _tick(cls) -> None:
        from PySide6.QtWidgets import QAbstractItemView

        if not _Marks.moving:
            cls.timer.stop()
            return
        _Marks.moving = False  # set again by any badge drawn moving
        for w in QApplication.topLevelWidgets():
            if w.isVisible() and not w.isMinimized():
                for v in w.findChildren(QAbstractItemView):
                    if v.isVisible():
                        v.viewport().update()


class _Marks:
    """Badges and the bookmark mark around an item's icon and name, where Settings (and the YAML file) put them. badge_place: "icon" (left of the icon), "name" (between the icon and the name) or "after" (right of the name). bookmark_place: "end" (the row's right end), "after" (right of the name), "icon" (left of the icon) or "none". A badge is a filled shape and the bookmark an outlined ribbon, so the two read apart wherever they stand."""

    badge_place = "name"
    bookmark_place = "end"
    # The badge's effect: "none", "halo" (a still light behind it), "glow" (the halo breathing), "pulse" (it swells and shrinks a little, its shape kept), "bounce" (a small hop) or "glitter" (sparkles at its corners).
    badge_motion = "pulse"
    _mid = 0  # room made between the icon and the name
    moving = False  # a moving badge was drawn since the last tick

    def _widen(self, option) -> None:
        if self._mid:
            size = option.decorationSize
            option.decorationSize = QSize(size.width() + self._mid, size.height())
            option.decorationAlignment = Qt.AlignLeft | Qt.AlignVCenter

    def paint_marks(self, painter, label, index, badges, more, marked, base_paint, center=None, effect=None) -> None:
        from PySide6.QtWidgets import QStyle as _QS

        from .icons import ribbon_outline

        # Badges and the ribbon grow with the icons (about three-fifths of an icon's height).
        size, gap = max(10, min(24, int(label.decorationSize.height() * 0.6))), 2
        fm = label.fontMetrics
        ribbon = object()
        bp, mp = _Marks.badge_place, _Marks.bookmark_place
        shown = list(badges) + ([more] if more else [])
        left = (shown if bp == "icon" else []) + ([ribbon] if marked and mp == "icon" else [])
        mid = shown if bp == "name" else []
        after = (shown if bp == "after" else []) + ([ribbon] if marked and mp == "after" else [])

        def width(items) -> int:
            return sum((fm.horizontalAdvance(i) + 2 if isinstance(i, str) else size) + gap for i in items) + 2 if items else 0

        label = QStyleOptionViewItem(label)
        end_x = None
        if marked and mp == "end":
            label.rect.adjust(0, 0, -(size + 6), 0)
            end_x = label.rect.right() + 4
        wl, wm, wa = width(left), width(mid), width(after)
        label.rect.adjust(wl, 0, 0, 0)
        text = index.data(Qt.DisplayRole) or ""
        # The name gives up only the room the marks after it need (and then ends in ...).
        text_left = label.rect.left() + label.decorationSize.width() + wm + 10
        label.rect.adjust(0, 0, -max(0, min(wa, text_left + fm.horizontalAdvance(text) + wa - label.rect.right())), 0)
        self._mid = wm
        try:
            base_paint(painter, label, index)
            if not (left or mid or after or end_x is not None):
                return
            o = QStyleOptionViewItem(label)
            self.initStyleOption(o, index)
        finally:
            self._mid = 0
        w_ = label.widget
        st = w_.style() if w_ is not None else QApplication.style()
        tr = st.subElementRect(_QS.SE_ItemViewItemText, o, w_)
        deco = st.subElementRect(_QS.SE_ItemViewItemDecoration, o, w_)
        cy = center(tr) if center else tr.center().y()
        selected = bool(label.state & _QS.State_Selected)
        ink = label.palette.color(QPalette.HighlightedText if selected else QPalette.PlaceholderText)

        def draw(items, x) -> None:
            for item in items:
                if item is ribbon:
                    ribbon_outline(painter, QRect(int(x), cy - size // 2, size, size), ink)
                    x += size + gap
                elif isinstance(item, str):
                    painter.save()
                    painter.setPen(ink)
                    painter.drawText(QRect(int(x), cy - fm.height() // 2, fm.horizontalAdvance(item) + 2, fm.height()), Qt.AlignVCenter | Qt.AlignLeft, item)
                    painter.restore()
                    x += fm.horizontalAdvance(item) + 2 + gap
                else:
                    _paint_badge(painter, item, QRect(int(x), cy - size // 2 + 1, size, size), effect, label.palette)
                    x += size + gap

        effect = effect or _Marks.badge_motion
        if shown and effect in ("glow", "pulse", "bounce", "glitter"):
            _MotionClock.start()
        draw(left, label.rect.left() - wl + 3)
        draw(mid, deco.left() + label.decorationSize.width() + 3)
        if after:
            m = st.pixelMetric(_QS.PM_FocusFrameHMargin, None, w_) + 1
            draw(after, min(tr.left() + m + fm.horizontalAdvance(text) + 5, label.rect.right() + 3))
        if end_x is not None:
            draw([ribbon], end_x)


class _DirectoryArrowDelegate(_Marks, QStyledItemDelegate):
    trail = "soft"  # how open folders along the path are marked (Layout)
    # Bookmarked items: {normalized path: QIcon} (their colour label, their group's look, or a ribbon), drawn just after the name.
    badges: dict = {}
    badge_names: dict = {}  # the same paths: their badges' names (colour, group, emoji)
    badges_max = 4  # drawn beside a name; more show as +n
    badge_effects: dict = {}  # the same paths: their own badge's effect, where one was chosen (else Settings' badge_motion)
    show_icons = True  # Behavior: Icons beside names (off: names only)

    # A name wider than its column (Settings > Cascade > Long names; each theme gives the default): "end" or "middle" ends it in an ellipsis, "wrap" breaks it over two lines, "widen" lets the column grow. The chevron is never covered.
    name_fit = "middle"
    place = "right"  # chevron_place: right, after, long_hidden or hover
    fill = "theme"  # chevron_fill: theme, open, filled or outline

    def _name_is_long(self, option, index) -> bool:
        room = option.rect.width() - option.decorationSize.width() - 14 - self._CHEVRON_SPACE
        return option.fontMetrics.horizontalAdvance(str(index.data() or "")) > room

    def _chevron_reserved(self, option, index) -> bool:
        """Room kept at the edge for the chevron (not when it is hidden for a long name, nor when it follows the name)."""
        if not self._shows_chevron(index):
            return False
        if self.place == "long_hidden" and self._name_is_long(option, index):
            return False
        return True

    def initStyleOption(self, option, index) -> None:
        super().initStyleOption(option, index)
        self._widen(option)
        if self.name_fit == "wrap":
            option.features |= QStyleOptionViewItem.WrapText
            option.textElideMode = Qt.ElideRight
        else:
            option.features &= ~QStyleOptionViewItem.WrapText
            option.textElideMode = Qt.ElideRight if self.name_fit == "end" else Qt.ElideMiddle
        if not _DirectoryArrowDelegate.show_icons:
            from PySide6.QtWidgets import QStyleOptionViewItem as _O

            option.features &= ~_O.HasDecoration
            option.icon = __import__("PySide6.QtGui", fromlist=["QIcon"]).QIcon()
            option.decorationSize = QSize(0, 0)
    bookmarked: set = set()  # bookmarked paths (badges may be on others too)

    """Draws the normal row (icon + name), then a small gradient-shaded
    "glossy" triangle on a folder row's trailing edge -- replacing the
    plain flat arrow a native Miller-column view draws. Mirrors for a
    right-to-left row (pointing left instead of right); `point_down`
    draws a downward chevron instead, for the top-to-bottom cascade,
    where "deeper" is further down the page rather than sideways."""

    def __init__(self, model_getter, *, point_down: bool = False, open_checker=None, parent=None) -> None:
        super().__init__(parent)
        self._model_getter = model_getter
        self._point_down = point_down
        self._open_checker = open_checker

    _CHEVRON_SPACE = 18

    def _shows_chevron(self, index) -> bool:
        model = self._model_getter()
        return model is not None and model.isDir(index) and _has_children(model, index)

    fixed_width = 0  # Set for a top-to-bottom band: every cell this wide
    hide_extensions = False  # Class-wide: View > File extensions
    # Class-wide, from View > Theme: The color of an open folder's arrow (None: the highlight color), a hue shift per column level, and how an open folder's arrow moves ("still", "pulse" or "turn").
    open_color = None
    by_depth = False
    motion = "still"
    phase = 0.0
    scale = 1.0  # chevron size: 1, 1.25 or 1.5 (Layout > Chevron size)
    # View > Group by (headings between groups) and Details (size and date beside or below each name).
    group_by = "none"
    details = "none"
    detail_fields = ["size", "modified"]
    folder_sizes = False  # Behavior: Folder size (reads everything inside)

    def _badges_for(self, index) -> list:
        """The bookmark badges beside an item: those of bookmarked folders it lies in (farthest first), then its own."""
        if not self.badges:
            return []
        model = self._model_getter()
        if model is None:
            return []
        import os as _os

        # Its own badges only: A folder's do not pass to what is inside it (Search can look at the parents: Including parent folder).
        own = _os.path.normcase(_os.path.normpath(model.filePath(index)))
        return list(self.badges.get(own, []))

    def helpEvent(self, event, view, option, index):
        """The tooltip of a bookmarked item names every badge."""
        import os as _os

        model = self._model_getter()
        if event.type() == QEvent.ToolTip and model is not None and index.isValid():
            names = self.badge_names.get(_os.path.normcase(_os.path.normpath(model.filePath(index))))
            if names:
                from PySide6.QtWidgets import QToolTip

                from .i18n import t as _t

                QToolTip.showText(event.globalPos(), f"{index.data(Qt.DisplayRole)}\n{_t('Badge')}: " + ", ".join(_t(n) for n in names), view)
                return True
        return super().helpEvent(event, view, option, index)

    def _header(self, index) -> str:
        """The heading to draw above this row: Its group, when it differs from the row before."""
        if self.group_by == "none" or self._point_down:
            return ""
        model = self._model_getter()
        if model is None:
            return ""
        key = group_key(model, index, self.group_by)
        if index.row() == 0:
            return key
        prev = index.sibling(index.row() - 1, 0)
        return key if group_key(model, prev, self.group_by) != key else ""

    def displayText(self, value, locale) -> str:
        text = super().displayText(value, locale)
        if _DirectoryArrowDelegate.hide_extensions and "." in text[1:]:
            stem, _, ext = text.rpartition(".")
            if stem and len(ext) <= 5:
                return stem
        return text

    # Sizes already worked out, by row and name (a row that moved is measured again); forgotten whenever the look changes (sizes_changed). A theme change asked every row for its size a dozen times over, and took seconds.
    _sizes: dict = {}
    _sizes_gen = 0

    @classmethod
    def sizes_changed(cls) -> None:
        cls._sizes_gen += 1
        cls._sizes.clear()

    def sizeHint(self, option, index):
        key = (id(index.model()), index.row(), index.internalId(), index.data(), option.decorationSize.width(), option.decorationSize.height(),
               option.font.key(), self.details, self.fixed_width, _DirectoryArrowDelegate.hide_extensions)
        hit = _DirectoryArrowDelegate._sizes.get(key)
        if hit is not None:
            return QSize(hit)
        size = self._size_hint(option, index)
        if len(_DirectoryArrowDelegate._sizes) > 20000:
            _DirectoryArrowDelegate._sizes.clear()
        _DirectoryArrowDelegate._sizes[key] = QSize(size)
        return size

    def _size_hint(self, option, index):
        size = super().sizeHint(option, index)
        if self.name_fit == "wrap" and option.rect.width() > 40:
            # Two lines at most, when the name does not fit on one.
            room = option.rect.width() - option.decorationSize.width() - 14 - (self._CHEVRON_SPACE if self._shows_chevron(index) else 4)
            if option.fontMetrics.horizontalAdvance(str(index.data() or "")) > room:
                size.setHeight(max(size.height(), option.fontMetrics.height() * 2 + 6))
        if self._shows_chevron(index):
            size.setWidth(size.width() + self._CHEVRON_SPACE)
        if self.details == "below":
            size.setHeight(size.height() + option.fontMetrics.height())
        elif self.details == "beside":
            size.setWidth(size.width() + 112)
        if self._header(index):
            size.setHeight(size.height() + _HEADER_H)
        if self.fixed_width:
            size.setWidth(self.fixed_width)
        return size

    def paint(self, painter, option, index) -> None:
        heading = self._header(index)
        if heading:
            painter.save()
            top = QRectF(option.rect.x() + 6, option.rect.y() + 2, option.rect.width() - 12, _HEADER_H - 4)
            f = painter.font()
            f.setBold(True)
            f.setPointSizeF(max(7.0, f.pointSizeF() - 1))
            painter.setFont(f)
            painter.setPen(option.palette.color(QPalette.Highlight))
            painter.drawText(top, Qt.AlignLeft | Qt.AlignVCenter, heading)
            w = painter.fontMetrics().horizontalAdvance(heading)
            painter.setPen(option.palette.color(QPalette.Mid))
            painter.drawLine(QPointF(top.x() + w + 8, top.center().y()), QPointF(top.right(), top.center().y()))
            painter.restore()
            option = QStyleOptionViewItem(option)
            option.rect.adjust(0, _HEADER_H, 0, 0)
        # Open folders along the path carry one mark, all alike (whether their list still has them selected or not); the chosen items carry the full highlight. The mark: soft (a band), full (the highlight), bar (a stripe at the leading edge) or none (the chevron only).
        if self._open_checker and self._open_checker(index):
            option = QStyleOptionViewItem(option)
            option.state &= ~QStyle.State_Selected
            # The band alone marks it: Qt's own current-item and hover shading covered only the name, a second, narrower band inside this one.
            option.state &= ~(QStyle.State_HasFocus | QStyle.State_MouseOver)
            mark = self.trail
            if mark == "full":
                option.state |= QStyle.State_Selected
            elif mark in ("soft", "bar"):
                painter.save()
                c = option.palette.color(QPalette.Highlight)
                c.setAlpha(60 if mark == "soft" else 28)
                painter.setPen(Qt.NoPen)
                painter.setBrush(c)
                painter.drawRoundedRect(QRectF(option.rect).adjusted(1, 1, -1, -1), 4, 4)
                if mark == "bar":
                    c.setAlpha(255)
                    painter.setBrush(c)
                    edge = option.rect.right() - 3 if option.direction == Qt.RightToLeft else option.rect.left() + 1
                    painter.drawRect(QRectF(edge, option.rect.top() + 3, 3, option.rect.height() - 6))
                painter.restore()
        arrow_rect = QRect(option.rect)
        if self.details != "none" and option.state & QStyle.State_Selected:
            # The chosen item's highlight over the whole cell, details too (the name's part alone would look narrower than the open band).
            painter.save()
            painter.setPen(Qt.NoPen)
            painter.setBrush(option.palette.color(QPalette.Highlight))
            painter.drawRoundedRect(QRectF(option.rect).adjusted(1, 1, -1, -1), 3, 3)
            painter.restore()
        if self.details != "none":
            model = self._model_getter()
            if model is not None:
                text = details_text(model, index, short=self.details == "beside")
                painter.save()
                painter.setPen(option.palette.color(QPalette.PlaceholderText))
                f = painter.font()
                f.setPointSizeF(max(7.0, f.pointSizeF() - 1))
                painter.setFont(f)
                r = option.rect
                room = self._CHEVRON_SPACE if self._shows_chevron(index) else 4
                if self.details == "below":
                    line = QRectF(r.x() + option.decorationSize.width() + 10, r.bottom() - option.fontMetrics.height() - 1, r.width() - room - option.decorationSize.width() - 12, option.fontMetrics.height())
                    painter.drawText(line, Qt.AlignLeft | Qt.AlignVCenter, text)
                    option = QStyleOptionViewItem(option)
                    option.rect.adjust(0, 0, 0, -option.fontMetrics.height())
                else:
                    # As wide as the details need, at most under half the cell.
                    need = min(painter.fontMetrics().horizontalAdvance(text) + 8, int(r.width() * 0.45))
                    line = QRectF(r.right() - room - need, r.y(), need - 4, r.height())
                    painter.drawText(line, Qt.AlignRight | Qt.AlignVCenter,
                                     painter.fontMetrics().elidedText(text, Qt.ElideRight, need - 4))
                    option = QStyleOptionViewItem(option)
                    option.rect.adjust(0, 0, -need, 0)
                painter.restore()
        shown = self._badges_for(index)
        import os as _os

        model_ = self._model_getter()
        marked = model_ is not None and _os.path.normcase(_os.path.normpath(model_.filePath(index))) in self.bookmarked
        drawn = shown[: self.badges_max] if len(shown) > self.badges_max else shown
        more = f"+{len(shown) - len(drawn)}" if len(shown) > len(drawn) else ""
        label = QStyleOptionViewItem(option)
        if self._chevron_reserved(option, index):
            # Keep the label clear of the chevron instead of drawing under it.
            if not self._point_down and option.direction == Qt.RightToLeft:
                label.rect.adjust(self._CHEVRON_SPACE, 0, 0, 0)
            else:
                label.rect.adjust(0, 0, -self._CHEVRON_SPACE, 0)
        fm = option.fontMetrics
        center = (lambda tr: tr.top() + fm.height() // 2) if self.details == "below" else None
        key = _os.path.normcase(_os.path.normpath(model_.filePath(index))) if model_ is not None else ""
        painter.save()
        if self._chevron_reserved(option, index):
            # Whatever the name or the marks do, nothing is drawn over the chevron's room.
            keep = QRect(option.rect)
            if not self._point_down and option.direction == Qt.RightToLeft:
                keep.adjust(self._CHEVRON_SPACE, 0, 0, 0)
            else:
                keep.adjust(0, 0, -self._CHEVRON_SPACE, 0)
            painter.setClipRect(keep, Qt.IntersectClip)
        self.paint_marks(painter, label, index, drawn, more, marked, super().paint, center, self.badge_effects.get(key))
        painter.restore()
        widget = option.widget
        if widget is not None and hasattr(widget, "flash_alpha"):
            alpha = widget.flash_alpha(index)
            if alpha:
                painter.save()
                flash_color = option.palette.highlight().color()
                flash_color.setAlpha(alpha)
                painter.fillRect(option.rect, flash_color)
                painter.restore()

        from . import selection as _sel

        if _sel.shown(bool(option.state & QStyle.State_MouseOver), bool(option.state & QStyle.State_Selected)):
            from PySide6.QtWidgets import QStyleOptionButton

            box = QStyleOptionButton()
            box.rect = _sel.box_rect(option.rect, option.direction == Qt.RightToLeft)
            box.state = QStyle.State_Enabled | (QStyle.State_On if option.state & QStyle.State_Selected else QStyle.State_Off)
            painter.save()
            painter.setOpacity(1.0 if option.state & QStyle.State_Selected else 0.75)
            QApplication.style().drawPrimitive(QStyle.PE_IndicatorItemViewItemCheck, box, painter, option.widget)
            painter.restore()
        model = self._model_getter()
        if model is None or not model.isDir(index) or not _has_children(model, index):
            return

        is_open_ = bool(self._open_checker and self._open_checker(index))
        hovered = bool(option.state & QStyle.State_MouseOver)
        if self.place == "long_hidden" and not is_open_ and self._name_is_long(option, index):
            return  # a long name keeps the whole row; the open folder's chevron stays
        if self.place == "hover" and not (is_open_ or hovered):
            return
        rect = arrow_rect
        size = min(rect.height(), 12) * self.scale  # Layout > Chevron size
        half = size / 2
        if self._point_down:
            cx, cy = rect.right() - 12, rect.center().y()
            points = [
                QPointF(cx - half, cy - half * 0.6),
                QPointF(cx + half, cy - half * 0.6),
                QPointF(cx, cy + half * 0.6),
            ]
        else:
            rtl = option.direction == Qt.RightToLeft
            cx = rect.left() + 10 if rtl else rect.right() - 10
            cy = rect.center().y()
            if self.place == "after" and not self._name_is_long(option, index):
                # Just after the name (before it, for a right-to-left row), not at the edge.
                shown = option.fontMetrics.horizontalAdvance(str(index.data() or ""))
                step = option.decorationSize.width() + 14 + shown + 8
                cx = rect.right() - step if rtl else rect.left() + step
                cx = max(rect.left() + 10, min(rect.right() - 10, cx))
            half_w = size * 0.35
            points_right = [
                QPointF(cx - half_w, cy - half),
                QPointF(cx + half_w, cy),
                QPointF(cx - half_w, cy + half),
            ]
            points = [QPointF(2 * cx - p.x(), p.y()) for p in points_right] if rtl else points_right

        is_open = bool(self._open_checker and self._open_checker(index))
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        # Two colors only, by choice: Closed folders in the arrow color (View > Theme, else the text color), open ones in the open color (else the highlight color); optionally shifted in hue column by column.
        if is_open:
            base = QColor(self.open_color) if self.open_color else option.palette.highlight().color()
        else:
            chosen = getattr(self.parent(), "chevron_color", None)
            base = QColor(chosen) if chosen else option.palette.text().color()
        if self.by_depth:
            depth = getattr(widget, "depth", 0)
            h, s, v, a = base.getHsv()
            if s < 40:  # grey: give it a hue to shift
                s, v = 160, max(v, 150)
                h = 210
            base = QColor.fromHsv((h + 38 * depth) % 360, s, v, a)
        gradient = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        gradient.setColorAt(0.0, base.lighter(125))
        gradient.setColorAt(1.0, base.darker(110))
        if is_open and self.motion != "still":
            import math

            c = QPointF(cx, cy)
            if self.motion == "pulse":
                k = 1.0 + 0.22 * math.sin(self.phase)
                points = [c + (p - c) * k for p in points]
            elif self.motion == "turn":  # as if spinning about its own axis
                k = math.cos(self.phase * 0.6)
                points = [QPointF(c.x() + (p.x() - c.x()) * k, p.y()) if not self._point_down else QPointF(p.x(), c.y() + (p.y() - c.y()) * k) for p in points]
        from . import icons as _icons

        shape = _icons.ARROW_SHAPE
        solid = {"filled": True, "outline": False, "open": is_open, "theme": (is_open if shape == "dot" else True)}.get(self.fill, True)
        if shape in ("chevron", "double"):
            from PySide6.QtGui import QPen

            painter.setPen(QPen(base, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            painter.setBrush(Qt.NoBrush)
            painter.drawPolyline(QPolygonF(points))
            if shape == "double":
                shift = QPointF(0, -4) if self._point_down else QPointF(4 if option.direction == Qt.RightToLeft else -4, 0)
                painter.drawPolyline(QPolygonF([q + shift for q in points]))
        elif shape == "leaf":
            # A leaf pointing the way the cascade opens: two curves from its stalk to its tip, a vein down the middle.
            from PySide6.QtGui import QPainterPath, QPen

            tip = points[2] if self._point_down else points[1]
            ends = [p for p in points if p is not tip]
            back = (ends[0] + ends[1]) / 2
            leaf = QPainterPath(back)
            leaf.quadTo(ends[0], tip)
            leaf.quadTo(ends[1], back)
            painter.setPen(Qt.NoPen if solid else QPen(base, 1.4))
            painter.setBrush(gradient if solid else Qt.NoBrush)
            painter.drawPath(leaf)
            painter.setPen(QPen(QColor(255, 255, 255, 140), 0.8))
            painter.drawLine(back, tip)
        elif shape in ("rounded", "arrow"):
            from PySide6.QtGui import QPen

            tip = points[2] if self._point_down else points[1]
            ends = [p for p in points if p is not tip]
            if shape == "rounded":
                # The triangle with soft corners: filled, its edge drawn round in the same colour.
                painter.setPen(QPen(base, 2.6 if solid else 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.setBrush(gradient if solid else Qt.NoBrush)
                c = QPointF(cx, cy)
                painter.drawPolygon(QPolygonF([c + (p - c) * 0.82 for p in points]))
            else:
                # An arrow pointing the way the cascade opens.
                back = (ends[0] + ends[1]) / 2
                painter.setPen(QPen(base, 1.8, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
                painter.setBrush(Qt.NoBrush)
                painter.drawLine(back - (tip - back) * 0.35, tip)
                painter.drawPolyline(QPolygonF([(ends[0] + tip) / 2, tip, (ends[1] + tip) / 2]))
        elif shape in ("plus", "dot"):
            from PySide6.QtGui import QPen

            painter.setPen(QPen(base, 1.5, Qt.SolidLine, Qt.RoundCap))
            c = QPointF(cx, cy)
            if shape == "plus":
                painter.setBrush(Qt.NoBrush)
                painter.drawRoundedRect(QRectF(c.x() - 5, c.y() - 5, 10, 10), 2, 2)
                painter.drawLine(QPointF(c.x() - 2.5, c.y()), QPointF(c.x() + 2.5, c.y()))
                if not is_open:
                    painter.drawLine(QPointF(c.x(), c.y() - 2.5), QPointF(c.x(), c.y() + 2.5))
            else:
                painter.setBrush(gradient if solid else Qt.NoBrush)  # the open folder: a filled disc; the others: a ring only (Settings > Cascade > Chevron fill)
                painter.drawEllipse(c, 3.4, 3.4)
        else:
            from PySide6.QtGui import QPen

            painter.setBrush(gradient if solid else Qt.NoBrush)
            painter.setPen(Qt.NoPen if solid else QPen(base, 1.4))
            painter.drawPolygon(QPolygonF(points))
        if is_open and self.motion == "glitter":
            # Tiny sparkles of random colours about the chevron; its shape stays as it is.
            from .progress_themes import sparkles

            sparkles(painter, QRectF(cx - half - 3, cy - half - 3, size + 6, size + 6), self.phase, count=5, size=0.6)
        painter.restore()


GROUP_LABELS = (("(None)", "none"), ("Type", "type"), ("Size", "size"), ("Date modified", "modified"), ("Bookmark", "bookmark"),
                ("Pattern...", "regex"))
DETAILS_LABELS = (("Name only", "none"), ("Beside name", "beside"), ("Below name", "below"))
_HEADER_H = 22


def group_key(model, index, by: str) -> str:
    """The heading a row falls under when grouped."""
    import time

    if by == "none" or not index.isValid():
        return ""
    if by == "bookmark":
        names = badge_of(model.filePath(index))
        return names[0] if names else "No bookmark"
    if by == "regex":
        from .filemodel import pattern_part

        part = pattern_part(model.fileName(index))
        return part if part is not None else "Other"
    if model.isDir(index):
        return "Folder"
    if by == "type":
        ext = Path(model.fileName(index)).suffix.lstrip(".").upper()
        return f"{ext} file" if ext else "File"
    if by == "size":
        n = model.size(index)
        for limit, name in ((0, "Empty"), (16 << 10, "Tiny (under 16 KB)"), (1 << 20, "Small (under 1 MB)"),
                            (128 << 20, "Medium (under 128 MB)"), (1 << 30, "Large (under 1 GB)")):
            if n <= limit:
                return name
        return "Huge (1 GB or more)"
    from .operations import is_unspecified

    if is_unspecified(model.lastModified(index).toSecsSinceEpoch()):
        return "(Unspecified)"  # written in a private window: a group of its own
    age = time.time() - model.lastModified(index).toSecsSinceEpoch()
    for limit, name in ((86400, "Today"), (2 * 86400, "Yesterday"), (7 * 86400, "This week"),
                        (31 * 86400, "This month"), (365 * 86400, "This year")):
        if age < limit:
            return name
    return "Older"


def _plain(p) -> QModelIndex:
    """A kept (persistent) index as a plain one; rows move under a sorted model, so an index is kept persistent and made plain when used."""
    if p is None or not p.isValid():
        return QModelIndex()
    return p.model().index(p.row(), p.column(), p.parent())


class _RowWatcher(QObject):
    """A band's listener on the shared model: a child of the band, so its connections end with the band."""

    def __init__(self, row, timer) -> None:
        super().__init__(row)
        self._row, self._timer = row, timer

    def touched(self, parent=None, *_a) -> None:
        # Only the band whose folder changed (or all, on a layout change).
        if parent is None or not hasattr(parent, "isValid") or parent == self._row.rootIndex():
            self._timer.start()


def _quiet_disconnect(signal, slot) -> None:
    """A slot disconnected, quietly when either end is already gone (PySide reports a deleted end as SystemError)."""
    try:
        signal.disconnect(slot)
    except (RuntimeError, TypeError, SystemError):
        pass


def is_bookmarked(path: str) -> bool:
    import os

    return os.path.normcase(os.path.normpath(path)) in _DirectoryArrowDelegate.bookmarked


def _chain_to_root(index, root) -> list:
    """The folders from the cascade's root down to `index`'s parent: The whole way up to the drive, unless a root was set (a place opened as the first column) and `index` lies under it."""
    root = _plain(root) if root is not None else None
    if root is not None and root.isValid() and index == root:
        return []
    chain = []
    node = index.parent()
    while node.isValid():
        chain.append(node)
        if root is not None and root.isValid() and node == root:
            chain.reverse()
            return chain
        node = node.parent()
    chain.reverse()
    return chain


def _stat_of(path: str):
    """Size and time of an item (a folder: its own time), None if gone."""
    try:
        st = os.stat(path)
    except OSError:
        return None
    return (st.st_size if not Path(path).is_dir() else 0, st.st_mtime_ns)


def _snapshot(step) -> dict:
    """What each copied or moved item was when the work finished, so Revert can tell what changed since."""
    return {b: _stat_of(b) for _a, b in getattr(step, "pairs", [])}


def badge_of(path: str) -> list[str]:
    """The names of a path's own bookmark badges ([] when not bookmarked)."""
    import os

    return list(_DirectoryArrowDelegate.badge_names.get(os.path.normcase(os.path.normpath(path)), []))


DETAIL_FIELDS = (("Size", "size"), ("Modified", "modified"), ("Created", "created"),
                 ("Type", "type"), ("Pages", "pages"), ("Author", "author"))
_meta_cache: dict = {}


def _author(path: str) -> str:
    """A document's author (PDF, or Word, Excel, PowerPoint), kept until the file changes; "" when it has none."""
    import os

    try:
        st = os.stat(path)
    except OSError:
        return ""
    key = (path, st.st_mtime, st.st_size)
    if key in _meta_cache:
        return _meta_cache[key]
    who = ""
    low = path.lower()
    try:
        if low.endswith(".pdf"):
            from .preview import _pdf

            doc = _pdf(path)
            from PySide6.QtPdf import QPdfDocument

            who = str(doc.metaData(QPdfDocument.MetaDataField.Author) or "")
            doc.close()
        elif low.endswith((".docx", ".xlsx", ".pptx")):
            import re
            import zipfile

            with zipfile.ZipFile(path) as z:
                xml = z.read("docProps/core.xml").decode("utf-8", "replace")
            m = re.search(r"<dc:creator>([^<]*)</dc:creator>", xml)
            who = m.group(1) if m else ""
    except Exception:
        who = ""
    _meta_cache[key] = who
    return who


def details_text(model, index, short: bool = False) -> str:
    fields = _DirectoryArrowDelegate.detail_fields
    fmt = "d MMM yyyy" if short else "d MMM yyyy, HH:mm"
    parts = []
    is_dir = model.isDir(index)
    for f in fields:
        if f == "size":
            if is_dir:
                if _DirectoryArrowDelegate.folder_sizes:
                    n = folder_size(model.filePath(index))
                    parts.append(_human_size(n) if n is not None else "...")
            else:
                parts.append(_human_size(model.size(index)))
        elif f == "modified":
            from .i18n import date_text

            parts.append(date_text(model.lastModified(index), fmt))
        elif f == "created":
            born = model.fileInfo(index).birthTime()
            if born.isValid():
                from .i18n import date_text

                parts.append(date_text(born, fmt))
        elif f == "type" and not is_dir:
            ext = Path(model.fileName(index)).suffix.lstrip(".").upper()
            if ext:
                parts.append(ext)
        elif f == "pages" and not is_dir and model.fileName(index).lower().endswith(".pdf"):
            from .preview import pdf_pages

            n = pdf_pages(model.filePath(index))
            if n:
                from .names import count

                parts.append(count(n, "page"))
        elif f == "author" and not is_dir:
            who = _author(model.filePath(index))
            if who:
                parts.append(who)
    return " · ".join(parts)


_size_cache: dict = {}
_size_pending: set = set()
_size_pool = []


def folder_size(path: str):
    """A folder's size, everything in it (None until worked out: that is done in the background, a few folders at a time, and kept a while; the lists are drawn again when it is known)."""
    import time

    hit = _size_cache.get(path)
    if hit and time.time() - hit[1] < 120:
        return hit[0]
    if path not in _size_pending:
        _size_pending.add(path)
        if not _size_pool:
            from concurrent.futures import ThreadPoolExecutor

            _size_pool.append(ThreadPoolExecutor(max_workers=2))
        _size_pool[0].submit(_measure, path)
    return hit[0] if hit else None


def _measure(path: str) -> None:
    import os
    import time

    total, seen = 0, 0
    stack = [path]
    while stack and seen < 300000:
        d = stack.pop()
        try:
            with os.scandir(d) as it:
                for e in it:
                    seen += 1
                    try:
                        if e.is_dir(follow_symlinks=False):
                            stack.append(e.path)
                        else:
                            total += e.stat(follow_symlinks=False).st_size
                    except OSError:
                        pass
        except OSError:
            pass
    _size_cache[path] = (total, time.time())
    _size_pending.discard(path)
    _redraw_soon()


_redraw = []


def _redraw_soon() -> None:
    """From a worker thread: the lists draw again (once for a burst)."""
    from PySide6.QtCore import QMetaObject, QObject, Slot
    from PySide6.QtCore import Qt as _Qt

    if not _redraw:
        class _R(QObject):
            @Slot()
            def go(self):
                for w in _MillerListRow.live():
                    w.viewport().update()

        from PySide6.QtWidgets import QApplication

        r = _R()
        r.moveToThread(QApplication.instance().thread())
        _redraw.append(r)
    QMetaObject.invokeMethod(_redraw[0], "go", _Qt.QueuedConnection)


_count_cache: dict = {}


def _children_count(path: str):
    """How many items a folder holds (kept briefly; None if unreadable)."""
    import os
    import time

    hit = _count_cache.get(path)
    if hit and time.time() - hit[1] < 10:
        return hit[0]
    try:
        with os.scandir(path) as it:
            n = sum(1 for _ in it)
    except OSError:
        n = None
    _count_cache[path] = (n, time.time())
    return n


_ARROW_TIMER = None


def set_arrow_motion(motion: str) -> None:
    """Starts or stops the clock that moves open folders' arrows."""
    global _ARROW_TIMER
    from PySide6.QtCore import QTimer

    _DirectoryArrowDelegate.motion = motion
    if motion == "still":
        if _ARROW_TIMER is not None:
            _ARROW_TIMER.stop()
        return
    if _ARROW_TIMER is None:
        _ARROW_TIMER = QTimer()

        def tick():
            _DirectoryArrowDelegate.phase += 0.16
            for w in _MillerListRow.live():
                if w.isVisible():
                    w.viewport().update()

        _ARROW_TIMER.timeout.connect(tick)
    _ARROW_TIMER.start(40)


import weakref


class _MillerListRow(QListView):
    alive: weakref.WeakSet = weakref.WeakSet()

    @classmethod
    def live(cls) -> list:
        """The lists still standing (one deleted on the C++ side lingers in the set until Python lets it go)."""
        import shiboken6

        return [w for w in list(cls.alive) if shiboken6.isValid(w)]

    def changeEvent(self, event) -> None:  # noqa: N802 - Qt override
        """A new font (a language with letters of its own) or style: the rows are measured again. Otherwise a column laid out before keeps its old row size, and its icons look smaller than a newer column's."""
        from PySide6.QtCore import QEvent

        if event.type() in (QEvent.FontChange, QEvent.StyleChange):
            _DirectoryArrowDelegate.sizes_changed()
            self.scheduleDelayedItemsLayout()
        super().changeEvent(event)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        # The empty part looks unused (a rule for every theme).
        from .theme import paint_empty

        model, root = self.model(), self.rootIndex()
        if model is None:
            return
        last = None
        for r in range(model.rowCount(root) - 1, -1, -1):
            if not self.isRowHidden(r):
                last = self.visualRect(model.index(r, 0, root))
                break
        if last is None:
            paint_empty(self, 0)
            self._say_why_empty()
        elif self.flow() == QListView.LeftToRight and not self.isWrapping():
            paint_empty(self, 0, last.right() + 1)
        else:
            paint_empty(self, last.bottom() + 1)

    def _look_again(self) -> None:
        try:
            self.viewport().update()
        except RuntimeError:
            pass  # the column was closed meanwhile

    def _say_why_empty(self) -> None:
        """A column with nothing in it says so: Empty, or No access (the folder could not be read; the reason in the tooltip). Asked of the disk once per folder, not at every repaint."""
        import os

        model = self.model()
        path = model.filePath(self.rootIndex()) if model is not None else ""
        if not path:
            return
        if getattr(self, "_empty_for", None) != path:
            hidden_only = False
            try:
                with os.scandir(path) as it:
                    hidden_only = next(it, None) is not None  # there are items, none of them shown
                why = ""
            except OSError as exc:
                why = exc.strerror or str(exc)
            import time as _time

            self._empty_for, self._empty_why, self._hidden_only = path, why, hidden_only
            self._empty_since = _time.monotonic()
            if hidden_only:
                # Items on the disk, none shown yet: Maybe still being read;
                # look again in a moment before saying they are hidden.
                from PySide6.QtCore import QTimer as _T

                _T.singleShot(2100, self._look_again)
            self.viewport().setToolTip(why or ("Its items are hidden ones (View > Show > Hidden item)" if hidden_only else ""))
        from PySide6.QtGui import QPainter

        from .i18n import t

        p = QPainter(self.viewport())
        c = self.palette().color(QPalette.Text)
        c.setAlpha(120)
        p.setPen(c)
        f = p.font()
        f.setItalic(True)
        p.setFont(f)
        p.drawText(self.viewport().rect().adjusted(0, 14, 0, 0), Qt.AlignHCenter | Qt.AlignTop,
                   t("No access") if self._empty_why else (
                       (t("Reading...") if __import__("time").monotonic() - self._empty_since < 2 else t("Hidden items only"))
                       if self._hidden_only else t("Empty")))
        p.end()

    def startDrag(self, supported) -> None:  # noqa: N802 - Qt override
        """As Qt does it, with a label at the pointer that says what dropping here would do (rill/draghint.py)."""
        from PySide6.QtGui import QDrag

        from .draghint import Hint

        indexes = [i for i in self.selectedIndexes() if i.column() == 0]
        if not indexes:
            return
        drag = QDrag(self)
        drag.setMimeData(self.model().mimeData(indexes))
        pm = self.viewport().grab(self.visualRect(indexes[0]))
        if len(indexes) > 1:  # the count in a blue disc, as printtool's list shows it
            from PySide6.QtGui import QColor, QFont, QPainter

            p = QPainter(pm)
            p.setRenderHint(QPainter.Antialiasing)
            p.setBrush(QColor("#2f6fd6"))
            p.setPen(Qt.NoPen)
            d = min(20, max(14, pm.height()))
            p.drawEllipse(pm.width() - d, pm.height() - d, d, d)
            p.setPen(QColor("white"))
            f = QFont()
            f.setPixelSize(int(d * 0.55))
            f.setBold(True)
            p.setFont(f)
            p.drawText(pm.width() - d, pm.height() - d, d, d, Qt.AlignCenter, str(len(indexes)))
            p.end()
        drag.setPixmap(pm)
        move = bool(supported & Qt.MoveAction)
        hint = Hint(drag, move)
        try:
            result = drag.exec(supported, Qt.MoveAction if move else Qt.CopyAction)
        finally:
            hint.close()
        if result == Qt.MoveAction:
            self.clearSelection()

    def mousePressEvent(self, event) -> None:
        """A click with a meaning set in Settings > Mouse (middle, Ctrl or
        Alt click on an item; the mouse's back and forward buttons);
        otherwise as usual."""
        w = self.parentWidget()
        while w is not None and not hasattr(w, "open_branch"):
            w = w.parentWidget()
        button, mods = event.button(), event.modifiers()
        if button == Qt.LeftButton and not mods:
            from . import selection as _sel

            pos = event.position().toPoint()
            idx = self.indexAt(pos)
            if idx.isValid() and _sel.clicks_box(self.visualRect(idx), pos, self.layoutDirection() == Qt.RightToLeft, True, self.selectionModel().isSelected(idx)):
                from PySide6.QtCore import QItemSelectionModel

                self.selectionModel().select(idx, QItemSelectionModel.Toggle)
                rows = [i for i in self.selectionModel().selectedIndexes() if i.column() == 0]
                if len(rows) == 1 and not self.model().isDir(rows[0]):  # the one left is the item in use (a folder is not opened by a box)
                    self.selectionModel().setCurrentIndex(rows[0], QItemSelectionModel.NoUpdate)
                event.accept()
                return
        if w is not None and button in (Qt.BackButton, Qt.ForwardButton):
            key = "button_back" if button == Qt.BackButton else "button_forward"
            what = w.setting(key, "back" if button == Qt.BackButton else "forward")
            if what in ("back", "forward"):
                (w.go_back if what == "back" else w.go_forward)()
                return
        gesture = ("click_middle" if button == Qt.MiddleButton else
                   "click_ctrl" if button == Qt.LeftButton and mods & Qt.ControlModifier else
                   "click_alt" if button == Qt.LeftButton and mods & Qt.AltModifier else None)
        if gesture and w is not None:
            idx = self.indexAt(event.position().toPoint())
            model = self.model()
            if idx.isValid() and model is not None:
                from .options import MOUSE

                what = w.setting(gesture, MOUSE[gesture][2])
                path = model.filePath(idx)
                is_dir = model.isDir(idx)
                if what == "tab" and is_dir:
                    w.open_new_tab_requested.emit(path)
                    return
                if what == "properties":
                    w._show_properties(path)
                    return
        super().mousePressEvent(event)

    def selectionChanged(self, selected, deselected) -> None:
        super().selectionChanged(selected, deselected)
        # The status line follows the choice (one item, several, or none).
        w = self.parentWidget()
        while w is not None and not hasattr(w, "_update_status"):
            w = w.parentWidget()
        if w is not None and getattr(w, "show_status_bar", False):
            try:
                w._update_status(w.current_path())
            except RuntimeError:
                pass
        if w is not None and hasattr(w, "_split_later"):
            w._split_later()

    def _step_column(self, step: int) -> bool:
        """Focus to the neighbouring column (by depth) in the same cascade;
        into a column, the first item is chosen if none is."""
        siblings = sorted((w for w in _MillerListRow.live() if w.parentWidget() is self.parentWidget() and w.isVisible()),
                          key=lambda w: getattr(w, "depth", 0))
        if self not in siblings:
            return False
        k = siblings.index(self) + step
        if not 0 <= k < len(siblings):
            return False
        target = siblings[k]
        target.setFocus(Qt.OtherFocusReason)
        if not target.currentIndex().isValid() and target.model() is not None:
            first = target.model().index(0, 0, target.rootIndex())
            if first.isValid():
                target.setCurrentIndex(first)
        return True
    """One column (_HorizontalMillerView) or row (_VerticalMillerView) of
    the cascade: suppresses the native tooltip in favour of a custom one
    (size/modified), on request. Also tracks a brief "flash" highlight
    on whichever row was just made current, animated via QVariantAnimation
    so selecting a row reads as a quick pulse rather than an instant,
    easy-to-miss color swap."""

    show_tooltips = True
    # Set by the view: on_drop(paths, target_folder, move), and on_zoom(steps) for Ctrl + mouse wheel.
    on_drop = None
    on_zoom = None

    def __init__(self, parent=None) -> None:
        _MillerListRow.alive.add(self)
        super().__init__(parent)
        self.setDragEnabled(True)
        self.setAcceptDrops(True)
        self.setDropIndicatorShown(True)
        self.setDragDropMode(QAbstractItemView.DragDrop)
        self.setDefaultDropAction(Qt.MoveAction)
        self._flash_index = None
        self._flash_anim = QVariantAnimation(self)
        self._flash_anim.setDuration(260)  # set again from Settings > Timing at each flash
        self._flash_anim.setStartValue(170)
        self._flash_anim.setEndValue(0)
        self._flash_anim.valueChanged.connect(self._on_flash_tick)

    def flash(self, index) -> None:
        self._flash_index = QPersistentModelIndex(index)
        self._flash_anim.stop()
        from . import timing

        ms = timing.of(self, "flash_ms")
        if ms <= 0:
            self._flash_index = None
            return
        self._flash_anim.setDuration(ms)
        self._flash_anim.start()

    def _on_flash_tick(self, _value) -> None:
        if self._flash_index is not None:
            self.viewport().update(self.visualRect(_plain(self._flash_index)))

    def flash_alpha(self, index) -> int:
        if self._flash_index is not None and index == _plain(self._flash_index) and self._flash_anim.state() == QVariantAnimation.Running:
            return int(self._flash_anim.currentValue())
        return 0

    def dragEnterEvent(self, event) -> None:
        if droppable(event.mimeData()):
            event.acceptProposedAction()

    def dragMoveEvent(self, event) -> None:
        if droppable(event.mimeData()):
            event.acceptProposedAction()

    def dropEvent(self, event) -> None:
        """Dropped on a folder: into it; elsewhere: into the folder this list shows. Ctrl copies, Shift moves; otherwise a move on the same drive and a copy across drives, as Explorer does."""
        index = self.indexAt(event.position().toPoint())
        model = self.model()
        target = model.filePath(index) if index.isValid() and model.isDir(index) else model.filePath(self.rootIndex())
        if not target or self.on_drop is None:
            return
        move = self.on_drop(event.mimeData(), target, event.modifiers())
        event.setDropAction(Qt.MoveAction if move else Qt.CopyAction)
        event.accept()

    def keyPressEvent(self, event) -> None:
        """A letter moves to the next name starting with it (wrapping), so pressing K again and again goes through every K name. Left and Right go to the column before or after (into the open folder)."""
        if event.key() in (Qt.Key_Left, Qt.Key_Right) and not event.modifiers():
            rtl = self.layoutDirection() == Qt.RightToLeft
            step = 1 if (event.key() == Qt.Key_Right) != rtl else -1
            if self._step_column(step):
                return
        ch = event.text()
        if len(ch) == 1 and ch.isprintable() and not ch.isspace() and not (event.modifiers() & (Qt.ControlModifier | Qt.AltModifier)):
            model, root = self.model(), self.rootIndex()
            n = model.rowCount(root)
            start = self.currentIndex().row() if self.currentIndex().isValid() and self.currentIndex().parent() == root else -1
            for step in range(1, n + 1):
                r = (start + step) % n
                if self.isRowHidden(r):
                    continue
                idx = model.index(r, 0, root)
                if model.fileName(idx).lower().startswith(ch.lower()):
                    self.setCurrentIndex(idx)
                    return
            return
        super().keyPressEvent(event)

    def wheelEvent(self, event) -> None:
        w = self.parentWidget()
        while w is not None and not hasattr(w, "setting"):
            w = w.parentWidget()
        zoom_on = w is None or w.setting("wheel_ctrl", "zoom") == "zoom"
        if event.modifiers() & Qt.ControlModifier and self.on_zoom is not None and zoom_on:
            steps = 1 if event.angleDelta().y() > 0 else -1
            if event.modifiers() & Qt.ShiftModifier:  # Ctrl+Shift+wheel: every tab of the window
                view = w
                while view is not None and not hasattr(view, "zoom_window"):
                    view = view.parentWidget()
                if view is not None:
                    view.zoom_window(steps)
                    event.accept()
                    return
            self.on_zoom(steps)
            event.accept()
            return
        super().wheelEvent(event)

    def event(self, event) -> bool:
        if event.type() == QEvent.ToolTip:
            if not self.show_tooltips:
                return True
            index = self.indexAt(event.pos())
            if index.isValid():
                info = QFileInfo(self.model().filePath(index))
                size = "-" if info.isDir() else _human_size(info.size())
                modified = __import__('rill.i18n', fromlist=['date_text']).date_text(info.lastModified())
                from .i18n import t as _t

                QToolTip.showText(event.globalPos(), f"{info.fileName()}\n{_t('Size')}: {size}\n{_t('Modified')}: {modified}", self)
            else:
                QToolTip.hideText()
            return True
        return super().event(event)


class _SelectionSignal(QObject):
    """A QItemSelectionModel-shaped stand-in: FileView only ever connects to `.currentChanged`, never reads selection state back off it."""

    currentChanged = Signal(object, object)


class _VerticalMillerView(QWidget):
    """A top-to-bottom cascade: the same Miller-column idea as _HorizontalMillerView (clicking a folder opens its contents one level deeper), but each level is a row stacked downward in a scroll area instead of a column stacked rightward."""

    doubleClicked = Signal(object)
    customContextMenuRequested = Signal(object)

    show_tooltips = True
    on_drop = None
    on_zoom = None
    icon_px = 16
    chevron_color = None

    def _cell_height(self) -> int:
        """A cell as tall as its icon or its line of text, and a line more for details under the name."""
        fm = self.fontMetrics()
        h = max(24, self.icon_px + 6, fm.height() + 8)
        if _DirectoryArrowDelegate.details == "below":
            h += fm.height()
        return h

    def _regrid_row(self, row) -> None:
        """Cells share the band's width evenly (no gap at the right); the band is only as tall as its items need, up to its set lines."""
        import math

        h = self._cell_height()
        # The width without the scrollbar's room, whether the bar shows or not: Measured with it, the cells changed as the bar came and went, which made it go and come again (the band flickered for a second or two).
        bar_room = row.style().pixelMetric(QStyle.PM_ScrollBarExtent, None, row)
        width = max(1, row.contentsRect().width() - bar_room)
        per = max(1, width // max(60, self.cell_width))
        cell_w = (width - 6) // per  # a little slack, or Qt wraps the last one
        model, root = row.model(), row.rootIndex()
        n = model.rowCount(root) if model is not None else 0
        shown = sum(1 for r in range(n) if not row.isRowHidden(r)) if n < 5000 else n
        lines = max(1, min(self.band_lines, math.ceil(shown / per)))
        changed = False
        if row.gridSize() != QSize(cell_w, h):
            row.setGridSize(QSize(cell_w, h))
            d = row.itemDelegate()
            if d is not None and hasattr(d, "fixed_width"):
                d.fixed_width = cell_w - 6
            changed = True
        # While a band's folder is still being read it keeps its height (no shrinking to one line and growing back: the bands below jolted).
        settling = getattr(row, "settling", False) and shown == 0
        if row.height() != h * lines + 6 and not settling:
            row.setFixedHeight(h * lines + 6)
            row.updateGeometry()
            changed = True
        if changed:
            bar = row.verticalScrollBar()
            keep = bar.value()
            row.doItemsLayout()
            bar.setValue(keep)

    def eventFilter(self, obj, event):
        if event.type() == QEvent.Resize and obj in getattr(self, "_rows", []):
            self._regrid_row(obj)
            # Again once the band's inside has its new width too (a split tab left the old, wider cells otherwise).
            from PySide6.QtCore import QTimer as _T

            _T.singleShot(0, lambda r=obj: self._regrid_later(r))
        return super().eventFilter(obj, event)

    def _regrid_later(self, row) -> None:
        try:
            if row in self._rows:
                self._regrid_row(row)
        except RuntimeError:
            pass  # the cascade was closed meanwhile

    def regrid(self) -> None:
        """After Details or the icon size changed."""
        for row in getattr(self, "_rows", []):
            self._regrid_row(row)

    def __init__(self, parent=None, *, cell_width: int = 180, band_lines: int = 4) -> None:
        super().__init__(parent)
        self.cell_width = cell_width
        self.band_lines = band_lines
        self._model = None
        self._root_index = None
        self._current = None
        self._rows: list[QListView] = []
        self._selection_proxy = _SelectionSignal()
        self._context_menu_policy = Qt.DefaultContextMenu

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._container = QWidget()
        self._rows_layout = QVBoxLayout(self._container)
        self._rows_layout.setContentsMargins(0, 0, 0, 0)
        self._rows_layout.setSpacing(2)
        self._rows_layout.addStretch()
        self._scroll.setWidget(self._container)
        # See-through, as the columns' area is: the theme's picture shows below the bands (a filled box hid it).
        self._scroll.setFrameShape(QScrollArea.NoFrame)
        self._scroll.viewport().setAutoFillBackground(False)
        self._container.setAutoFillBackground(False)
        self._scroll.setStyleSheet("QScrollArea, QScrollArea > QWidget > QWidget { background: transparent; }")

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(self._scroll)


    def setModel(self, model) -> None:
        self._model = model

    def model(self):
        return self._model

    def setLayoutDirection(self, _direction) -> None:
        pass  # a vertical cascade has no left/right to mirror

    def setContextMenuPolicy(self, policy) -> None:
        self._context_menu_policy = policy
        for row in self._rows:
            row.setContextMenuPolicy(policy)

    def selectionModel(self):
        return self._selection_proxy

    def setRootIndex(self, index) -> None:
        self._root_index = QPersistentModelIndex(index)
        if not self._rows:
            self._rebuild([index])

    def currentIndex(self):
        return _plain(self._current)

    def last_folder_index(self):
        """The folder the browser is actually showing right now (the deepest row's own root), as opposed to currentIndex() which may be a selected item several levels deeper -- used when restoring a tab's position across a rebuild, where re-exploding every ancestor the user ever selected into would read as "everything got opened" rather than "back to where I was browsing"."""
        return self._rows[-1].rootIndex() if self._rows else _plain(self._root_index)

    def setCurrentIndex(self, index) -> None:
        if not index.isValid():
            return
        ancestors = _chain_to_root(index, getattr(self, "_root_index", None))
        self._rebuild(ancestors or [index])
        self._current = QPersistentModelIndex(index)
        if ancestors:
            self._rows[-1].setCurrentIndex(index)


    def _rebuild(self, dir_indices: list) -> None:
        while len(self._rows) > len(dir_indices):
            self._pop_row()
        for i, dir_index in enumerate(dir_indices):
            if i < len(self._rows):
                if self._rows[i].rootIndex() != dir_index:
                    # A band given another folder is laid out again (its old items drew over the new ones), steady while it is read.
                    self._reuse_row(self._rows[i], dir_index)
            else:
                self._rows.append(self._make_row(dir_index))

    def _pop_row(self) -> None:
        row = self._rows.pop()
        self._rows_layout.removeWidget(row)
        # Hidden and let go at once: Out of the layout but still shown, it drew over the bands that took its place until it was deleted.
        row.hide()
        row.deleteLater()  # not detached first: a detached widget is a stray window until deleted

    def _make_row(self, dir_index) -> QListView:
        row = _MillerListRow()
        row.setSelectionMode(QAbstractItemView.ExtendedSelection)
        row.depth = len(self._rows)
        row.on_drop, row.on_zoom = self.on_drop, self.on_zoom
        row.chevron_color = self.chevron_color
        row.setIconSize(QSize(self.icon_px, self.icon_px))
        row.setModel(self._model)
        row.setRootIndex(dir_index)
        row.show_tooltips = self.show_tooltips
        # One folder's contents as a grid read left to right that wraps onto several lines and scrolls up and down inside its own band (depth goes downward in this cascade). Each name gets a fixed cell and is shortened in the middle when long, so names never run into each other; the tooltip shows the whole name.
        row.setFlow(QListView.LeftToRight)
        row.setWrapping(True)
        row.setResizeMode(QListView.Adjust)
        row.setWordWrap(False)
        row.setTextElideMode(Qt.ElideMiddle)
        row.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        row.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        self._regrid_row(row)
        # Again as the folder's items arrive (they are read in the background) and when the band is resized.
        row.installEventFilter(self)
        from PySide6.QtCore import QTimer as _T

        again = _T(row, singleShot=True, interval=60)
        again.timeout.connect(lambda r=row: r in self._rows and self._regrid_row(r))
        m = self._model

        # Connected through an object the band owns, so the connection goes when the band goes: the model is shared by every window and outlives them, and a plain function connected to it was called after its band was deleted (a crash at exit).
        watcher = _RowWatcher(row, again)
        m.rowsInserted.connect(watcher.touched)
        m.rowsRemoved.connect(watcher.touched)
        m.layoutChanged.connect(watcher.touched)
        row.setContextMenuPolicy(self._context_menu_policy)
        delegate = _DirectoryArrowDelegate(
            lambda: self._model,
            point_down=True,
            open_checker=lambda idx, r=row: self._is_open(r, idx),
            parent=row,
        )
        delegate.fixed_width = self.cell_width - 6
        row.setItemDelegate(delegate)
        # currentChanged (not clicked) so arrow-key navigation cascades into a folder exactly like a mouse click does -- QColumnView did this natively; clicked alone only covers the mouse.
        row.selectionModel().currentChanged.connect(lambda idx, _prev, r=row: self._on_row_clicked(r, idx))
        row.selectionModel().currentChanged.connect(lambda idx, _prev, r=row: r.flash(idx))
        row.doubleClicked.connect(lambda idx: self.doubleClicked.emit(idx))
        row.customContextMenuRequested.connect(
            lambda pos, r=row: self.customContextMenuRequested.emit(self.mapFromGlobal(r.mapToGlobal(pos)))
        )
        self._rows_layout.insertWidget(self._rows_layout.count() - 1, row)
        return row

    def _on_row_clicked(self, row: QListView, index) -> None:
        if row not in self._rows or not index.isValid() or index.parent() != row.rootIndex():
            return  # a reused band's old current item, not a click
        depth = self._rows.index(row)
        previous = self._current
        self._current = QPersistentModelIndex(index)
        if depth + 1 < len(self._rows) and self._rows[depth + 1].rootIndex() == index:
            self._selection_proxy.currentChanged.emit(_plain(self._current), _plain(previous))
            return  # already showing index's own children; nothing to rebuild
        opens = self._model is not None and self._model.isDir(index) and _has_children(self._model, index)
        while len(self._rows) > depth + (2 if opens else 1):
            self._pop_row()
        if opens and len(self._rows) > depth + 1:
            # The band below shows the new folder instead: Same place, same height until its items are in, so nothing below it jumps.
            self._reuse_row(self._rows[depth + 1], index)
        elif opens:
            self._rows.append(self._make_row(index))
        self._selection_proxy.currentChanged.emit(_plain(self._current), _plain(previous))

    def _reuse_row(self, row, index) -> None:
        from PySide6.QtCore import QTimer as _T

        row.settling = True
        row.clearSelection()
        row.setRootIndex(index)
        row.verticalScrollBar().setValue(0)

        def settle(r=row):
            try:
                if r in self._rows:
                    r.settling = False
                    self._regrid_row(r)
            except RuntimeError:
                pass  # the cascade was closed meanwhile

        _T.singleShot(400, settle)
        self._regrid_row(row)

    def _is_open(self, row: QListView, index) -> bool:
        try:
            pos = self._rows.index(row)
        except ValueError:
            return False
        return pos + 1 < len(self._rows) and self._rows[pos + 1].rootIndex() == index


class _FitSplitter(QSplitter):
    """Exactly as wide as its columns, whatever the layout around it asks (a fixed width set once was undone by a later layout pass, and a lone column then filled the whole row)."""

    def __init__(self, *a) -> None:
        super().__init__(*a)
        self._total = 1
        self.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Expanding)

    def fit(self, total: int) -> None:
        self._total = total
        self.setMinimumWidth(total)
        self.setMaximumWidth(total)
        self.updateGeometry()

    def sizeHint(self):
        return QSize(self._total, super().sizeHint().height())

    def minimumSizeHint(self):
        return QSize(self._total, super().minimumSizeHint().height())


class _HorizontalMillerView(QWidget):
    """The usual left-to-right (or right-to-left) Miller-column cascade, replacing QColumnView entirely: that widget always reserves a full extra column for its "preview" slot and briefly shows/animates it even for a plain file before collapsing it back down, which read as a visible jump. Nothing is reserved here -- clicking a file simply adds no column, full stop -- and a right-to-left cascade is just Qt's own automatic layout mirroring (QHBoxLayout already does this for a RightToLeft-direction widget), not a manual re-implementation."""

    doubleClicked = Signal(object)
    customContextMenuRequested = Signal(object)

    show_tooltips = True
    on_drop = None
    on_zoom = None
    icon_px = 16
    chevron_color = None

    name_fit = "middle"
    name_widen_max = 400

    def __init__(self, parent=None, *, column_width: int = 220, scrollbar_top: bool = False) -> None:
        super().__init__(parent)
        self._model = None
        self._root_index = None
        self._current = None
        self._column_width = column_width
        self._columns: list[QListView] = []
        self._selection_proxy = _SelectionSignal()
        self._context_menu_policy = Qt.DefaultContextMenu

        self._scroll = QScrollArea(self)
        self._scroll.setWidgetResizable(True)
        self._container = QWidget()
        self._columns_layout = QHBoxLayout(self._container)
        self._columns_layout.setContentsMargins(0, 0, 0, 0)
        self._columns_layout.setSpacing(0)
        # Columns sit in a splitter, so the edge between two can be dragged to make one wider or narrower.
        self._split = _FitSplitter(Qt.Horizontal)
        self._split.setChildrenCollapsible(False)
        self._split.setHandleWidth(4)
        self._widths: list[int] = []
        self._split.splitterMoved.connect(self._on_edge_dragged)
        self._columns_layout.addWidget(self._split)
        self._columns_layout.addStretch()
        self._scroll.setWidget(self._container)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        if scrollbar_top:
            # A separate bar above the columns, kept in step with the scroll area's own (hidden) one.
            inner = self._scroll.horizontalScrollBar()
            self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            top = QScrollBar(Qt.Horizontal)
            inner.rangeChanged.connect(lambda lo, hi: (top.setRange(lo, hi), top.setVisible(hi > lo)))
            inner.valueChanged.connect(top.setValue)
            top.valueChanged.connect(inner.setValue)
            top.setPageStep(inner.pageStep())
            top.setRange(inner.minimum(), inner.maximum())
            top.setVisible(inner.maximum() > inner.minimum())
            outer.addWidget(top)
        outer.addWidget(self._scroll)


    def setModel(self, model) -> None:
        self._model = model

    def model(self):
        return self._model

    def setLayoutDirection(self, direction) -> None:
        super().setLayoutDirection(direction)
        self._container.setLayoutDirection(direction)

    def setContextMenuPolicy(self, policy) -> None:
        self._context_menu_policy = policy
        for column in self._columns:
            column.setContextMenuPolicy(policy)

    def selectionModel(self):
        return self._selection_proxy

    def setRootIndex(self, index) -> None:
        self._root_index = QPersistentModelIndex(index)
        if not self._columns:
            self._rebuild([index])

    def currentIndex(self):
        return _plain(self._current)

    def last_folder_index(self):
        """The folder the browser is actually showing right now (the deepest column's own root), as opposed to currentIndex() which may be a selected item several levels deeper -- used when restoring a tab's position across a rebuild, where re-exploding every ancestor the user ever selected into would read as "everything got opened" rather than "back to where I was browsing"."""
        return self._columns[-1].rootIndex() if self._columns else _plain(self._root_index)

    def setCurrentIndex(self, index) -> None:
        if not index.isValid():
            return
        ancestors = _chain_to_root(index, getattr(self, "_root_index", None))
        self._rebuild(ancestors or [index])
        self._current = QPersistentModelIndex(index)
        if ancestors:
            self._columns[-1].setCurrentIndex(index)


    def _rebuild(self, dir_indices: list) -> None:
        while len(self._columns) > len(dir_indices):
            self._pop_column()
        for i, dir_index in enumerate(dir_indices):
            if i < len(self._columns):
                if self._columns[i].rootIndex() != dir_index:
                    self._columns[i].setRootIndex(dir_index)
            else:
                self._columns.append(self._make_column(dir_index))

    def _pop_column(self) -> None:
        column = self._columns.pop()
        column.deleteLater()  # not detached first: a detached widget is a stray window until deleted
        self._widths = self._widths[: len(self._columns)]
        self._fit_split()

    def _make_column(self, dir_index) -> QListView:
        column = _MillerListRow()
        column.setSelectionMode(QAbstractItemView.ExtendedSelection)
        column.depth = len(self._columns)
        column.on_drop, column.on_zoom = self.on_drop, self.on_zoom
        column.chevron_color = self.chevron_color
        column.setIconSize(QSize(self.icon_px, self.icon_px))
        column.setModel(self._model)
        column.setRootIndex(dir_index)
        column.show_tooltips = self.show_tooltips
        column.setMinimumWidth(80)
        # No sideways scrolling inside a column: long names are shortened in the middle instead of being cut at the start.
        column.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        column.setTextElideMode(Qt.ElideRight if _DirectoryArrowDelegate.name_fit == "end" else Qt.ElideMiddle)
        # Every row the same height unless grouping puts headings between them (or details go below the name): then Qt measures one row, not all of them over and over (a theme change asked each row its size a hundred thousand times).
        column.setUniformItemSizes(_DirectoryArrowDelegate.group_by == "none" and _DirectoryArrowDelegate.details != "below" and _DirectoryArrowDelegate.name_fit != "wrap")
        column.setWordWrap(_DirectoryArrowDelegate.name_fit == "wrap")
        column.setContextMenuPolicy(self._context_menu_policy)
        column.setItemDelegate(
            _DirectoryArrowDelegate(
                lambda: self._model, open_checker=lambda idx, c=column: self._is_open(c, idx), parent=column
            )
        )
        # currentChanged (not clicked) so arrow-key navigation cascades into a folder exactly like a mouse click does -- QColumnView did this natively; clicked alone only covers the mouse.
        column.selectionModel().currentChanged.connect(lambda idx, _prev, c=column: self._on_column_clicked(c, idx))
        column.selectionModel().currentChanged.connect(lambda idx, _prev, c=column: c.flash(idx))
        column.doubleClicked.connect(lambda idx: self.doubleClicked.emit(idx))
        column.customContextMenuRequested.connect(
            lambda pos, c=column: self.customContextMenuRequested.emit(self.mapFromGlobal(c.mapToGlobal(pos)))
        )
        self._split.addWidget(column)
        self._widths.append(self._width_for(dir_index, column))
        self._fit_split()
        return column

    def _width_for(self, dir_index, column) -> int:
        """A new column's width: the set one; with Long names on widen, as wide as its longest name needs (never more than Widest column, never less than the set one)."""
        if self.name_fit != "widen" or self._model is None:
            return self._column_width
        fm = column.fontMetrics()
        icon = column.iconSize().width() + 14 + _DirectoryArrowDelegate._CHEVRON_SPACE
        need = 0
        for r in range(min(self._model.rowCount(dir_index), 400)):
            need = max(need, fm.horizontalAdvance(str(self._model.index(r, 0, dir_index).data() or "")) + icon)
        return max(self._column_width, min(int(self.name_widen_max), need))

    def _on_edge_dragged(self, _pos: int, index: int) -> None:
        """Dragging the edge after a column changes that column only; the others keep their widths and the row grows or shrinks."""
        sizes = self._split.sizes()
        if 0 < index <= len(self._widths):
            self._widths[index - 1] = max(80, sizes[index - 1])
        self._fit_split()

    def _fit_split(self) -> None:
        """The splitter is exactly as wide as its columns, so the scroll area scrolls across them and nothing is squeezed."""
        widths = self._widths[: self._split.count()]
        total = sum(widths) + self._split.handleWidth() * max(0, len(widths) - 1)
        self._split.fit(max(total, 1))
        self._split.setSizes(widths)

    def _on_column_clicked(self, column: QListView, index) -> None:
        depth = self._columns.index(column)
        previous = self._current
        self._current = QPersistentModelIndex(index)
        if depth + 1 < len(self._columns) and self._columns[depth + 1].rootIndex() == index:
            self._selection_proxy.currentChanged.emit(_plain(self._current), _plain(previous))
            return  # already showing index's own children; nothing to rebuild
        while len(self._columns) > depth + 1:
            self._pop_column()
        if self._model is not None and self._model.isDir(index) and _has_children(self._model, index):
            self._columns.append(self._make_column(index))
        self._selection_proxy.currentChanged.emit(_plain(self._current), _plain(previous))

    def _is_open(self, column: QListView, index) -> bool:
        try:
            pos = self._columns.index(column)
        except ValueError:
            return False
        return pos + 1 < len(self._columns) and self._columns[pos + 1].rootIndex() == index


class FileView(QWidget):
    path_changed = Signal(str)
    history_changed = Signal()
    open_file_requested = Signal(str)
    bookmark_requested = Signal(str)
    unbookmark_requested = Signal(str)
    open_new_tab_requested = Signal(str)

    def __init__(
        self,
        model: QFileSystemModel,
        start_path: str,
        clipboard: FileClipboard | None = None,
        history: History | None = None,
        parent: QWidget | None = None,
        *,
        cascade_direction: str = "ltr",
        show_tooltips: bool = True,
        show_status_bar: bool = True,
        column_width: int = 220,
        scrollbar_position: str = "bottom",
        band_lines: int = 4,
        icon_size: int = 16,
        name_fit: str = "middle",
        name_widen_max: int = 400,
    ) -> None:
        super().__init__(parent)
        self.model = model
        _DirectoryArrowDelegate.name_fit = name_fit if name_fit in ("end", "middle", "wrap", "widen") else "middle"
        _HorizontalMillerView.name_fit = _DirectoryArrowDelegate.name_fit
        _HorizontalMillerView.name_widen_max = int(name_widen_max)
        self.show_tooltips = show_tooltips
        # Set by the window: () -> (key, descending), and (key, descending) -> None.
        self.sort_state = None
        self.sort_chosen = None
        # Shared with every other tab, same as the model, so a file cut or copied in one tab can be pasted in another.
        self.clipboard = clipboard if clipboard is not None else FileClipboard()
        self.history = history if history is not None else History()
        # Set by the window: settings reads (key -> value) and writes.
        self.setting = lambda key, default=None: default
        self.save_setting = lambda key, value: None
        self._transfer: Transfer | None = None

        from .addressbar import AddressBar

        self.address_bar = AddressBar()
        self.address_bar.returnPressed.connect(self._on_address_entered)
        self.address_bar.go.connect(self.navigate)
        self.address_bar.dropped.connect(self.drop)
        self.address_bar.refresh.connect(self.refresh)
        self.address_bar.leave.connect(lambda: self.columns.setFocus())
        # A folder read after it was shown: Count it again once its items are in;
        # and again as items arrive or go (a paste, a delete, another program).
        self.model.directoryLoaded.connect(self._loaded)
        self._loaded_hooked = True
        # The model outlives a closed tab: it stops telling this one.
        # (No disconnect on destruction: _loaded is this view's own method, so Qt drops the connection with the view; a second disconnect only warned.)
        from PySide6.QtCore import QTimer as _QTimer

        self._recount = _QTimer(self)
        self._recount.setSingleShot(True)
        self._recount.setInterval(250)
        self._recount.timeout.connect(lambda: self._loaded(self._folder_of_current()))
        # A method of this view (not a plain function): Qt drops the connection when the view is deleted; the shared model outlives every view.
        self.model.rowsInserted.connect(self._schedule_recount)
        self.model.rowsRemoved.connect(self._schedule_recount)

        self.columns = (
            _VerticalMillerView(cell_width=column_width - 40, band_lines=band_lines)
            if cascade_direction == "ttb"
            else _HorizontalMillerView(column_width=column_width, scrollbar_top=scrollbar_position == "top")
        )
        self.columns.setModel(self.model)
        # A right-to-left cascade is Qt's own automatic layout mirroring (new columns still get added in the same logical order; they just render mirrored) -- _VerticalMillerView ignores this (no left/right to mirror in a top-to-bottom cascade).
        self.columns.setLayoutDirection(Qt.RightToLeft if cascade_direction == "rtl" else Qt.LeftToRight)
        self.columns.show_tooltips = show_tooltips
        self.columns.on_drop = self.drop
        self.columns.on_zoom = lambda steps: self.zoom(steps, cascade=self.columns)
        self.columns.icon_px = icon_size

        self.show_status_bar = show_status_bar
        # Counts, the last two operations, a row per copy or move, and a bar for questions (or dialogs, as set in Options).
        from .statusbar import StatusArea

        self.status = StatusArea(lambda: self.setting("ask_in", "status line") == "dialogs")
        self.status.on_rows_grew = lambda: self._keep_chosen_in_view()
        # Click: The clipboard's own window (it stays); hover: A list that goes when the pointer leaves.
        self.status.clip_btn.clicked.connect(self._clipboard_window)
        self.status.clip_btn.installEventFilter(self)
        self._hover_timer = None
        self._jobs = []
        self.status_label = self.status.counts
        self.status_label.setVisible(show_status_bar)
        self._rows: dict = {}

        layout = QVBoxLayout(self)
        layout.setContentsMargins(3, 2, 3, 2)
        layout.setSpacing(3)
        layout.addWidget(self.address_bar)
        from PySide6.QtWidgets import QSplitter

        # Branches stack across the cascade's own direction: one above another for left to right (or right to left), side by side for top to bottom.
        self._stack = QSplitter(Qt.Horizontal if isinstance(self.columns, _VerticalMillerView) else Qt.Vertical)
        self._stack.setChildrenCollapsible(False)
        self._stack.addWidget(self.columns)
        self._branches: list = []
        layout.addWidget(self._stack, 1)
        layout.addWidget(self.status)
        self._main_layout = layout

        self._history: list[str] = []
        self._history_index = -1

        # Resolved once, not on every navigate() call: re-resolving the filesystem root's index repeatedly was observed to make the UI feel hung on a machine with active antivirus scanning, since each resolution forces a synchronous directory listing.
        self._root_index = QPersistentModelIndex(self.model.index(QDir.rootPath()))

        self.columns.selectionModel().currentChanged.connect(self._on_column_selection_changed)
        self.columns.doubleClicked.connect(self._on_double_clicked)
        self.columns.setContextMenuPolicy(Qt.CustomContextMenu)
        self.columns.customContextMenuRequested.connect(self._show_context_menu)
        self._init_shortcuts()
        self.navigate(start_path)

    def _init_shortcuts(self) -> None:
        here = Qt.WidgetWithChildrenShortcut
        for keys, fn in (
            ("Ctrl+C", self._copy_current),
            ("Ctrl+X", self._cut_current),
            ("Ctrl+V", self._paste),
            ("F2", self._rename_current),
            ("Ctrl+Shift+N", self._new_folder),
            ("Delete", self._delete_current),
            ("Shift+Delete", lambda: self._delete_current(permanent=True)),
            ("Ctrl+Z", self.undo),
            ("Ctrl+Y", self.redo),
            ("Ctrl+Shift+Z", self.redo),
            ("Ctrl+R", self.refresh),
            ("Backspace", self.go_back),
            ("Shift+Backspace", self.go_forward),
            ("Alt+Backspace", self.go_forward),
            ("Alt+Down", self.navigate_down),
            ("Ctrl+L", lambda: self.address_bar.toggle_editing()),
            ("Alt+D", lambda: self.address_bar.start_editing()),
            ("F4", lambda: self.address_bar.start_editing()),
            ("Alt+Return", self._properties_current),
            ("Ctrl+Return", self._properties_current),
            ("Alt+Enter", self._properties_current),  # the keypad's Enter
            ("Ctrl+Enter", self._properties_current),
            ("Return", self._open_current),
            ("F5", self.refresh),
            ("Ctrl+F2", lambda: self.open_renaming()),
            ("Ctrl+Shift+V", self._clipboard_menu),
            ("Ctrl+Alt+`", self._clipboard_window),

            ("Ctrl+A", self.choose_all_shown),
            ("Space", self.preview_current),
            ("Ctrl+Space", self.toggle_selection_mode),
            ("F11", lambda: self.toggle_info()),
            ("Ctrl+Shift+F", self.open_content_search),
            ("Escape", self.clear_choice),
            ("Ctrl+=", lambda: self.zoom(1)),
            ("Ctrl+-", lambda: self.zoom(-1)),
        ):
            QShortcut(QKeySequence(keys), self, activated=fn, context=here)

    def place_status(self, where: str) -> None:
        """The status line under the columns, or above them."""
        self._main_layout.removeWidget(self.status)
        self._main_layout.insertWidget(0 if where == "top" else self._main_layout.count(), self.status)

    SIZES = (16, 20, 24, 32, 48, 64, 96, 128, 256)

    def _next_size(self, now: int, steps: int) -> int:
        i = min(range(len(self.SIZES)), key=lambda k: abs(self.SIZES[k] - now))
        return self.SIZES[max(0, min(len(self.SIZES) - 1, i + steps))]

    def zoom_window(self, steps: int) -> None:
        """Ctrl+Shift + mouse wheel: every tab of the window to one size, a step from this tab's."""
        size = self._next_size(getattr(self.columns, "icon_px", 24), steps)
        win = self.window()
        for view in (win._each_view() if hasattr(win, "_each_view") else [self]):
            view.zoom(0, px=size, keep=False)

    def zoom(self, steps: int, px: int | None = None, cascade=None, keep: bool = True) -> None:
        """Ctrl + mouse wheel: Larger or smaller icons in the whole tab (both halves of a split, every cascade), a step from the size under the pointer; or exactly `px` (the toolbar's Icon size, kept as default when `keep`)."""
        size = px if px is not None else self._next_size(getattr(cascade or self.columns, "icon_px", 24), steps)
        twin = getattr(self, "twin", None)
        views = [self] + ([twin] if twin is not None else [])
        targets = [c for v in views for c in [v.columns] + list(getattr(v, "_branch_cascades", []))]
        for c in targets:
            c.icon_px = size
            from .filemodel import FileModel as _FM

            _FM.THUMB_PX = max(96, size)  # thumbnails made to suit
            for lst in c.findChildren(QListView):
                lst.setIconSize(QSize(size, size))
            if hasattr(c, "regrid"):
                c.regrid()
        if px is not None and keep:
            self.save_setting("icon_size", px)

    def say(self, text: str) -> None:
        """The last operation, shown in the status line (and heard, when Options > Sounds is on)."""
        self.status.say(text)
        if self.setting("sounds", False) and text:
            from . import sounds

            kind = sounds.for_message(text)
            if kind:
                sounds.play(kind)

    def open_place(self, path: str) -> None:
        """A place (Pictures, a bookmark) opened as the cascade's first column, not from the drive down; the address bar shows it alone. A file opens its folder as the first column, the file chosen in it."""
        here = Path(path)
        self._place_root = str(here if here.is_dir() or not here.exists() else here.parent)
        self.navigate(path)

    def navigate(self, path: str, *, record_history: bool = True) -> None:
        from .iconpack import provider as _icons

        _icons().cancel_pending()  # thumbnails asked for in the folder left are not made
        # Rooting the column chain at the drive/filesystem root (rather than at `path` itself) is what makes this a Miller-column browser: every ancestor folder gets shown as its own column, like Finder/Marlin. The cascade starts at the drive the path is on (C:\, D:\, a pen drive), so a folder on another drive opens from that drive's root.
        drive = Path(path).anchor
        root = self.model.index(drive) if drive else _plain(self._root_index)
        # A place opened as the first column stays the root while one is inside it; anywhere else, the cascade starts at the drive again.
        place = getattr(self, "_place_root", None)
        if place and (Path(path) == Path(place) or Path(place) in Path(path).parents):
            root = self.model.index(place)
        else:
            self._place_root = None
        self.columns._root_index = QPersistentModelIndex(root) if root.isValid() else self.columns._root_index
        self.columns.setRootIndex(root if root.isValid() else _plain(self._root_index))
        if getattr(self.address_bar, "base", None) != self._place_root:
            self.address_bar.base = self._place_root
            self.address_bar._build()  # the crumbs from the new root
        self.columns.setCurrentIndex(self.model.index(path))
        self._set_address(path)

        if record_history:
            del self._history[self._history_index + 1 :]
            if not self._history or self._history[-1] != path:
                self._history.append(path)
                self._history_index = len(self._history) - 1
            self.history_changed.emit()

    def navigate_up(self) -> None:
        here = self.current_path()
        parent = QDir(here)
        if parent.cdUp():
            # Alt+Down goes back down the same way.
            self._down_trail = getattr(self, "_down_trail", [])
            self._down_trail.append(here)
            self.navigate(parent.absolutePath())

    def navigate_down(self) -> None:
        """Alt+Down: Back into the folder Up left (Up, Up, Down, Down retraces the steps)."""
        trail = getattr(self, "_down_trail", [])
        while trail:
            target = trail.pop()
            if Path(target).exists():
                self.navigate(target)
                return

    def can_go_down(self) -> bool:
        """Whether Down has a folder to go back into (one Up left, still there)."""
        return any(Path(t).exists() for t in getattr(self, "_down_trail", []))

    def can_go_back(self) -> bool:
        return self._history_index > 0

    def can_go_forward(self) -> bool:
        return self._history_index < len(self._history) - 1

    def go_back(self) -> None:
        if self.can_go_back():
            self._history_index -= 1
            self.navigate(self._history[self._history_index], record_history=False)
            self.history_changed.emit()

    def go_forward(self) -> None:
        if self.can_go_forward():
            self._history_index += 1
            self.navigate(self._history[self._history_index], record_history=False)
            self.history_changed.emit()

    def current_path(self) -> str:
        return self.model.filePath(self.columns.currentIndex())

    def current_folder_path(self) -> str:
        """The deepest folder actually open right now, not whatever item happens to be selected within it -- see last_folder_index()."""
        return self.model.filePath(self.columns.last_folder_index())

    def _on_column_selection_changed(self, current, _previous) -> None:
        path = self.model.filePath(current)
        if path:
            self._set_address(path)

    def _on_double_clicked(self, index) -> None:
        # A click opens a folder (the cascade); a double click shows the item's properties, or opens a file, as set in Settings.
        if not index.isValid():
            return
        path = self.model.filePath(index)
        if self.setting("double_click_action", "open") == "open" and not self.model.isDir(index):
            if self.setting("sounds", False):
                from . import sounds

                sounds.play("open")
            self.open_file_requested.emit(path)
        else:
            self._show_properties(path)

    def _open_current(self) -> None:
        index = self.columns.currentIndex()
        from . import selection as _sel

        if _sel.State.mode and index.isValid():  # in the selection mode Enter turns the box of the item in use
            from PySide6.QtCore import QItemSelectionModel

            for lst in self._lists():
                if lst.currentIndex() == index:
                    lst.selectionModel().select(index, QItemSelectionModel.Toggle)
            return
        if index.isValid() and not self.model.isDir(index):
            self.open_file_requested.emit(self.model.filePath(index))
            self.say(f"Open {Path(self.model.filePath(index)).name}")

    def _properties_current(self) -> None:
        index = self.columns.currentIndex()
        if index.isValid():
            self._show_properties(self.model.filePath(index))

    def _target_at(self, pos, cascade=None):
        """What the right click landed on: (list, index) for an item, or (list, invalid index) for the empty part of a column."""
        from PySide6.QtCore import QModelIndex

        cascade = cascade or self.columns
        w = cascade.childAt(pos)
        while w is not None and not isinstance(w, QListView):
            w = w.parentWidget()
        if w is None:
            return None, QModelIndex()
        local = w.viewport().mapFrom(cascade, pos)
        return w, w.indexAt(local)

    def _show_context_menu(self, pos, cascade=None) -> None:
        """Two menus: One for an item (open, edit, its properties), one for the empty part of a column (new file or folder, paste, the folder's own view and properties). Both end in More options: what Windows' own menu offers there, other programs' commands included."""
        cascade = cascade or self.columns
        lst, index = self._target_at(pos, cascade)
        if lst is None:  # past the last column: the open folder's own menu
            self._space_menu(self.current_folder_path()).exec(cascade.mapToGlobal(pos))
            return
        if index.isValid():
            lst.setCurrentIndex(index)
            menu = self._item_menu(self.model.filePath(index), self.model.isDir(index))
        else:
            folder = self.model.filePath(lst.rootIndex()) or self.current_folder_path()
            menu = self._space_menu(folder)
        menu.exec(cascade.mapToGlobal(pos))


    def split_with(self, twin: FileView, orientation=Qt.Horizontal) -> None:
        """Twin is a whole view of its own (address bar, cascade, status line), beside this one or under it; one split at a time."""
        from PySide6.QtWidgets import QSplitter

        if getattr(self, "twin", None) is not None:
            return
        own = QWidget()
        own_layout = QVBoxLayout(own)
        own_layout.setContentsMargins(0, 0, 0, 0)
        own_layout.setSpacing(self._main_layout.spacing())
        while self._main_layout.count():
            item = self._main_layout.takeAt(0)
            if item.widget() is not None:
                own_layout.addWidget(item.widget(), 1 if item.widget() is self._stack else 0)
        halves = QSplitter(orientation)
        halves.setChildrenCollapsible(False)
        halves.setHandleWidth(6)
        halves.addWidget(own)
        halves.addWidget(twin)
        self._main_layout.addWidget(halves, 1)
        self._own_half, self._halves, self.twin = own, halves, twin
        twin.host = self
        room = halves.width() if orientation == Qt.Horizontal else halves.height()
        halves.setSizes([max(room // 2, 200)] * 2)

    def unsplit(self) -> None:
        twin = getattr(self, "twin", None)
        if twin is None:
            return
        own_layout = self._own_half.layout()
        while own_layout.count():
            item = own_layout.takeAt(0)
            if item.widget() is not None:
                self._main_layout.addWidget(item.widget(), 1 if item.widget() is self._stack else 0)
        self._halves.hide()
        self._main_layout.removeWidget(self._halves)
        # The other half closed while it copies or moves: they go on in a window of their own (as for a closed tab).
        win = self.window()
        if twin.busy() and not getattr(win, "private", False) and hasattr(win, "_finish_apart"):
            win._finish_apart(twin)
        else:
            twin.stop_work()
            twin.deleteLater()  # not detached first: a detached widget is a stray window until deleted
        self._halves.deleteLater()
        self._own_half.deleteLater()
        self.twin = self._halves = self._own_half = None


    def open_branch(self, path: str) -> None:
        """The folder opens in a cascade of its own under the others (Ctrl+click a folder, or its menu); each branch can be resized, moved up or down, and closed. Branches need not share a parent."""
        from PySide6.QtWidgets import QHBoxLayout, QToolButton

        box = QWidget()
        lay = QVBoxLayout(box)
        lay.setContentsMargins(0, 2, 0, 0)
        lay.setSpacing(2)
        head = QHBoxLayout()
        title = QLabel(QDir.toNativeSeparators(path))
        title.setStyleSheet("color: palette(highlight); font-weight: 600;")
        head.addWidget(title, 1)
        # The branch runs the way the tab's cascade runs.
        if isinstance(self.columns, _VerticalMillerView):
            cascade = _VerticalMillerView(cell_width=self.columns.cell_width, band_lines=self.columns.band_lines)
        else:
            cascade = _HorizontalMillerView(column_width=getattr(self.columns, "_column_width", 220))
        cascade.setLayoutDirection(self.columns.layoutDirection())
        cascade.setModel(self.model)
        cascade.on_drop = self.drop
        cascade.icon_px = getattr(self.columns, "icon_px", 24)
        cascade.on_zoom = lambda steps, c=cascade: self.zoom(steps, cascade=c)
        self._branch_cascades = getattr(self, "_branch_cascades", []) + [cascade]
        cascade.on_zoom = self.zoom
        cascade.icon_px = self.columns.icon_px
        cascade.show_tooltips = self.columns.show_tooltips
        cascade.setRootIndex(self.model.index(path))
        cascade.setContextMenuPolicy(Qt.CustomContextMenu)
        cascade.customContextMenuRequested.connect(lambda pos, c=cascade: self._show_context_menu(pos, c))
        cascade.doubleClicked.connect(self._on_double_clicked)
        across = self._stack.orientation() == Qt.Horizontal
        for text, tip, fn in (("◀" if across else "▲", "Moving left" if across else "Moving up", lambda: self._move_branch(box, -1)),
                              ("▶" if across else "▼", "Moving right" if across else "Moving down", lambda: self._move_branch(box, 1)),
                              ("✕", "Close this branch", lambda: self._close_branch(box))):
            b = QToolButton()
            b.setText(text)
            b.setToolTip(tip)
            b.setAutoRaise(True)
            b.clicked.connect(fn)
            head.addWidget(b)
        lay.addLayout(head)
        lay.addWidget(cascade, 1)
        box.cascade = cascade
        self._stack.addWidget(box)
        self._branches.append(box)
        # Every cascade gets the same share of the room to start with.
        n = self._stack.count()
        room = self._stack.width() if self._stack.orientation() == Qt.Horizontal else self._stack.height()
        self._stack.setSizes([max(room // n, 120)] * n)
        self.say(f"Open {Path(path).name or path} in a new branch")

    def _split_later(self) -> None:
        """After the choice settles (a moment, so Shift+click over many does not open and close branches on the way)."""
        from PySide6.QtCore import QTimer

        if getattr(self, "_split_timer", None) is None:
            self._split_timer = QTimer(self, singleShot=True, interval=180)
            self._split_timer.timeout.connect(self._split_for_choice)
        self._split_timer.start()

    def _split_for_choice(self) -> None:
        """(Parked with branches, see TODO: no click opens a branch for now, and Ctrl+click only chooses.) Kept for when branches come back: Two or more folders chosen, each further one in a branch of its own."""
        if True:  # branches are parked: nothing opens one
            return
        try:
            chosen = [p for p in self.chosen_paths() if os.path.isdir(p)]
            here = str(Path(self.current_path()))
        except RuntimeError:
            return
        want = [p for p in chosen if str(Path(p)) != here] if len(chosen) >= 2 else []
        auto = self.__dict__.setdefault("_auto_branches", {})
        for path, box in list(auto.items()):
            if path not in want or box not in self._branches:
                if box in self._branches:
                    self._close_branch(box)
                del auto[path]
        armed = getattr(self, "_split_armed", False)
        self._split_armed = False
        for path in want[:6]:  # at most six at once: a choice of many folders is for copying, not for looking into
            if path not in auto and armed:
                self.open_branch(path)
                auto[path] = self._branches[-1]

    def _move_branch(self, box, step: int) -> None:
        k = self._stack.indexOf(box)
        to = k + step
        if 1 <= to < self._stack.count():
            self._stack.insertWidget(to, box)

    def _close_branch(self, box) -> None:
        if box in self._branches:
            self._branches.remove(box)
        box.hide()
        box.deleteLater()  # not detached first: a detached widget is a stray window until deleted

    def _bookmark_item(self, item, path: str) -> None:
        """Bookmark, or (already one) Bookmark removal."""
        if is_bookmarked(path):
            item("Bookmark removal", lambda: self.unbookmark_requested.emit(path))
        else:
            item("Bookmark", lambda: self.bookmark_requested.emit(path))

    def _menu_item(self, menu, label, fn, enabled=True):
        a = menu.addAction(label)
        a.setEnabled(enabled)
        a.triggered.connect(fn)
        return a

    def _more_options(self, menu, path: str) -> None:
        """Windows' own menu for the path (filled when opened, as reading it takes a moment), then the actions of KDE service menus that fit what is chosen (Settings > Service menu)."""
        from . import shell_ops as ops

        verbs = [(n, v) for n, v in ops.native_verbs(path) if "Retrieving" not in n]
        services = self._service_entries(path)
        if not verbs and not services:
            return  # nothing to offer: no entry at all
        more = menu.addMenu("More options")
        for name, verb in verbs:
            more.addAction(name.replace("&&", "&"), lambda v=verb: v.DoIt())
        subs: dict = {}
        for sub, act, sm in services:
            target = more
            if sub:
                target = subs.get(sub) or subs.setdefault(sub, more.addMenu(sub))
            target.addAction(act.name, lambda a=act, m=sm: self._run_service(a, m, self._service_paths(path)))

    def _service_paths(self, path: str) -> list[str]:
        chosen = self.chosen_paths()
        return chosen if path in chosen else [path]

    def _service_entries(self, path: str) -> list:
        """The service-menu actions that fit the chosen items (none when Settings > Service menu is off)."""
        get = getattr(self, "setting", lambda k, d=None: d)
        if not get("service_menus", True):
            return []
        from . import i18n, servicemenu

        return servicemenu.entries(self._service_paths(path), get("service_menu_dirs", []) or [], i18n.current())

    def _run_service(self, action, menu, paths: list[str]) -> None:
        from . import servicemenu

        args = servicemenu.command(action.exec, paths, icon=action.icon, desktop_file=menu.file)
        ok = servicemenu.run(args, cwd=str(Path(paths[0]).parent))
        self.say(f"Run {action.name}" if ok else f"Run {action.name} failed")

    def run_service(self, cid: str) -> None:
        """A custom key of a service-menu action (service:<file name>:<action id>) on what is chosen."""
        from . import i18n, servicemenu

        _p, fname, aid = cid.split(":", 2)
        paths = self.chosen_paths()
        get = getattr(self, "setting", lambda k, d=None: d)
        for _sub, act, sm in servicemenu.entries(paths, get("service_menu_dirs", []) or [], i18n.current()):
            if Path(sm.file).name == fname and act.id == aid:
                self._run_service(act, sm, paths)
                return

    def extract_chosen(self) -> None:
        from . import shell_ops as ops

        for p in self.chosen_paths():
            if ops.is_archive(p):
                self._extract_here(p)

    def compress_chosen(self) -> None:
        chosen = self.chosen_paths()
        if chosen:
            self._compress(chosen, "zip")

    def _item_menu(self, path: str, is_dir: bool) -> QMenu:
        from . import shell_ops as ops

        menu = QMenu(self)
        item = lambda *a, **k: self._menu_item(menu, *a, **k)
        path if is_dir else str(Path(path).parent)
        if is_dir:
            item("Opening in new tab", lambda: self.open_new_tab_requested.emit(path))
            item("Opening in new window", lambda: self._open_in_window(path))
            self._bookmark_item(item, path)
            self._badge_menu(menu, path)
        else:
            item("Opening\tEnter", lambda: self.open_file_requested.emit(path))
            item("File preview\tSpace", lambda: (self.navigate(path), self.preview_current()))
            item("Opening with...", lambda: ops.open_with(path))
            self._bookmark_item(item, path)
            self._badge_menu(menu, path)
        target = ops.shortcut_target(path)
        if target:
            item("Opening shortcut location", lambda: self.navigate(target))
        menu.addSeparator()
        item("Cutting\tCtrl+X", self._cut_current)
        item("Copying\tCtrl+C", self._copy_current)
        if is_dir:
            item("Pasting into\tCtrl+V", lambda: self._paste_into(path), self.clipboard.has_content())
        item("Copying path", lambda: (QGuiApplication.clipboard().setText(QDir.toNativeSeparators(path)), self.say("Copying path")))
        item("Opening in terminal", lambda: self._open_terminal(path if is_dir else str(Path(path).parent)))
        item("Showing in " + ops.file_manager_name(), lambda: ops.show_in_file_manager(path))
        item("Duplication", lambda: self.duplicate(self.chosen_paths() if path in self.chosen_paths() else [path]))
        item("Duplication to...", lambda: self.duplicate(self.chosen_paths() if path in self.chosen_paths() else [path], ask_where=True))
        # Choosing, only when asked: by the grouping and sorting in force.
        choose = menu.addMenu("Choose")
        by = self.setting("group_by", "none")
        if by != "none":
            key = group_key(self.model, self.model.index(path), by)
            choose.addAction(f"Its group ({key})", lambda: self.choose_where(path, "group"))
        choose.addAction("Up to here", lambda: self.choose_where(path, "before"))
        choose.addAction("From here on", lambda: self.choose_where(path, "after"))
        marks = badge_of(path)
        if marks:  # one badge per item: Its name adds nothing
            choose.addAction("Same badge", lambda m=marks[0]: self.choose_where(path, "badge", m))
        menu.addSeparator()
        many = self.chosen_paths()
        several = len(many) > 1 and path in many
        item("Renaming\tF2", lambda: self._rename(path))
        if not getattr(self.status, "private", False):  # a private window has no Recycle Bin: Delete there is permanent
            item("Moving to Recycle Bin\tDelete", lambda: self._delete_many(many, False) if several else self._delete(path))
        item("Permanent deletion\tShift+Delete", lambda: self._delete_many(many, True) if several else self._delete(path, permanent=True))
        menu.addSeparator()
        from . import tools

        chosen = self.chosen_paths() if path in self.chosen_paths() else [path]
        pack = menu.addMenu("Compress")
        for label, _ext in tools.formats():
            pack.addAction(label, lambda f=label: self._compress(chosen, f))
        if not is_dir and ops.is_archive(path):
            item("Extraction here", lambda: self._extract_here(path))
        if not is_dir:
            from . import splitmerge

            if splitmerge.is_part(path):
                item("Merging parts", lambda: self._merge_parts(path))
            else:
                item("Splitting into parts", lambda: self._split_parts(path))
        files = [p for p in chosen if Path(p).is_file()]
        if len(files) > 1:
            sums = menu.addMenu(f"Checksum ({len(files)} files)")
            for algo in tools.DIGESTS:
                sums.addAction(tools.DIGEST_NAMES[algo], lambda a=algo: self._checksum_many(files, a))
        elif not is_dir:
            sums = menu.addMenu("Checksum")
            for algo in tools.DIGESTS:
                sums.addAction(tools.DIGEST_NAMES[algo], lambda a=algo: self._checksum(path, a))
            sums.addSeparator()
            sums.addAction("Compare with...", lambda: self._compare_checksum(path))
        hidden = ops.is_hidden(path)
        item("Unhiding" if hidden else "Hiding", lambda: (ops.set_hidden(path, not hidden), self.say(("Unhide " if hidden else "Hide ") + Path(path).name)))
        item("Locking process", lambda: self._show_lockers(path))
        menu.addSeparator()
        self._more_options(menu, path)
        item("Properties\tAlt+Enter", lambda: self._show_properties(path))
        return menu

    def _badge_menu(self, menu, path: str) -> None:
        """Badge for any item (bookmarked or not), from Place's own choices."""
        side = getattr(self.window(), "sidebar", None)
        if side is None:
            return
        badge = menu.addMenu("Badge")
        badge.aboutToShow.connect(lambda b=badge, p=path, s=side: (b.clear(), s.badge_menu_for(b, p)))

    def _first_in(self, folder: str) -> str:
        """Any item of the folder (choosing finds the folder's list by it)."""
        root = self.model.index(folder)
        return self.model.filePath(self.model.index(0, 0, root)) if self.model.rowCount(root) else ""

    def _open_in_window(self, path: str) -> None:
        win = self.window()
        if hasattr(win, "_open_new_window"):
            win._open_new_window(private=getattr(win, "private", False), paths=[path], rooted=True)

    def _space_menu(self, folder: str) -> QMenu:

        menu = QMenu(self)
        item = lambda *a, **k: self._menu_item(menu, *a, **k)
        new = menu.addMenu("New")
        self._menu_item(new, "Folder\tCtrl+Shift+N", lambda: self._new_folder_in(folder))
        self._menu_item(new, "Text file", lambda: self._new_file_in(folder, "New text file.txt"))
        self._menu_item(new, "Empty file...", lambda: self._new_file_in(folder, None))
        menu.addSeparator()
        item("Pasting\tCtrl+V", lambda: self._paste_into(folder), self.clipboard.has_content())
        item("Pasting shortcut", lambda: self._paste_shortcut(folder), self.clipboard.has_content())
        menu.addSeparator()
        item("Undo\tCtrl+Z", self.undo, self.history.can_undo())
        item("Redo\tCtrl+Y", self.redo, self.history.can_redo())
        menu.addSeparator()
        if self.sort_state is not None:
            add_sort_menu(menu, *self.sort_state(), self.sort_chosen)
        item("Renaming many...\tCtrl+F2", lambda: self.open_renaming(folder))
        # Choosing in this folder (all, by bookmark, by pattern, the rest).
        first = self._first_in(folder)
        if first:
            choose = menu.addMenu("Choose")
            choose.addAction("All shown\tCtrl+A", self.choose_all_shown)
            choose.addAction("Bookmarked", lambda: self.choose_where(first, "bookmarked"))
            choose.addAction("Not bookmarked", lambda: self.choose_where(first, "not bookmarked"))
            choose.addAction("Matching pattern...", lambda: self._choose_pattern(first))
            choose.addSeparator()
            choose.addAction("Invert", lambda: self.choose_where(first, "invert"))
        item("Opening in new tab", lambda: self.open_new_tab_requested.emit(folder))
        item("Opening in new window", lambda: self._open_in_window(folder))
        # Hidden items: Shown or not, for every folder (one item's own Hide and Unhide are on its menu).
        hidden = getattr(self.window(), "hidden_action", None)
        if hidden is not None:
            menu.addAction(hidden)
        item("Opening in terminal", lambda: self._open_terminal(folder))
        from . import shell_ops as ops

        item("Showing in " + ops.file_manager_name(), lambda: ops.show_in_file_manager(folder))
        item("Refresh\tF5", self.refresh)
        menu.addSeparator()
        self._more_options(menu, folder)
        item("Properties", lambda: self._show_properties(folder))
        return menu

    def _open_terminal(self, folder: str) -> None:
        opener = getattr(self.window(), "open_terminal_at", None)
        if opener:
            opener(folder)

    def _paste_into(self, folder: str) -> None:
        sync = getattr(self.window(), "_outside_copy", None)
        if sync:
            sync()
        if not self.clipboard.has_content():
            return
        self._transfer_paths(self.clipboard.paths, folder, self.clipboard.cut)
        if self.clipboard.cut or getattr(self.window(), "private", False):
            self.clipboard.clear()

    def _new_folder_in(self, folder: str) -> None:
        self.navigate(folder)
        self._new_folder()

    def _new_file_in(self, folder: str, name: str | None) -> None:
        from . import shell_ops as ops

        def done(text, _all=False):
            if text:
                from .operations import name_problem

                why = name_problem(text.strip())
                if why:
                    self.say(f"New file {text.strip()}: {why}")
                    return
                made = ops.new_file(folder, text.strip())
                self.say(f"New {made.name}")

        if name:
            done(name)
        else:
            self.status.ask("New file name", done, edit="New file.txt", ok="Create")

    def _paste_shortcut(self, folder: str) -> None:
        from . import shell_ops as ops

        for p in self.clipboard.paths:
            self.say(f"Paste shortcut {ops.make_shortcut(p, folder).name}")

    def _show_lockers(self, path: str) -> None:
        """Lists the programs holding the item open, with a way to end one."""
        from . import shell_ops as ops

        found = ops.lockers(path)
        name = Path(path).name
        if not found:
            self.say(f"Nothing is using {name}")
            return
        choices = [(f"{n} (process {pid})", pid) for pid, n in found]
        self.status.ask(f"Locking process of {name}", lambda pid, _a: pid and self.say(
            ("End process " if ops.end_process(pid) else "Could not end process ") + str(pid)), choices=choices, ok="End process")

    def refresh(self) -> None:
        """F5: Reads the open folders again."""
        path = self.current_path()
        root = self.model.rootPath()
        self.model.setRootPath("")
        self.model.setRootPath(root)
        self.navigate(path, record_history=False)
        self.say("Refresh")

    def _rename(self, path: str) -> None:
        old = Path(path)
        # A file's extension stays as it is unless Options says otherwise.
        keep_ext = bool(self.setting("rename_keeps_extension", True)) and old.is_file() and old.suffix and not old.name.startswith(".")
        shown = old.stem if keep_ext else old.name

        def done(new_name, _all):
            new_name = (new_name or "").strip()
            if keep_ext and new_name:
                new_name += old.suffix
            if not new_name or new_name == old.name:
                return
            from .operations import name_problem

            why = name_problem(new_name)
            if why:
                self.say(f"Rename {old.name}: {why}")
                return
            new_path = old.with_name(new_name)
            if new_path.exists():
                self.say(f"Rename {old.name}: {new_name} exists")
                return
            qfile = QFile(str(old))
            if qfile.rename(str(new_path)):
                self.history.push(Step("rename", [(str(old), str(new_path))]))
                self.say(f"Rename {old.name} to {new_name}")
            else:
                from . import adminui, elevate

                if not os.access(str(old.parent), os.W_OK) or "denied" in qfile.errorString().lower():
                    adminui.offer(self, elevate.Request("rename", (str(old.absolute()),), new_name), f"Rename {old.name} failed: {qfile.errorString()}")
                else:
                    self.say(f"Rename {old.name} failed: {qfile.errorString()}")

        self.status.ask("New name" + (f" ({old.suffix} kept)" if keep_ext else ""), done, edit=shown, ok="Rename")

    def open_renaming(self, folder: str | None = None) -> None:
        """Renaming many items of a folder at once, with a preview; one undo."""
        from .renaming import RenamingDialog

        folder = folder or self.current_folder_path()
        try:
            items = sorted((str(p) for p in Path(folder).iterdir()), key=lambda s: Path(s).name.lower())
        except OSError:
            return
        # Renaming takes what is chosen (several items: by hand, by Search, by Sorting or Grouping), else the search in force, else the folder.
        chosen = [p for p in self.chosen_paths() if Path(p).parent == Path(folder)]
        if len(chosen) > 1:
            items = sorted(chosen, key=lambda s: Path(s).name.lower())
        else:
            from .search import item_matcher

            query = getattr(self.window(), "_query", None)
            ok = item_matcher(query) if query is not None else None
            if ok is not None:
                items = [i for i in items if Path(i).is_dir() or ok(i)]
        dlg = RenamingDialog(items, self)
        if not dlg.exec():
            return
        done = []
        for old, new in dlg.changes:
            if QFile(old).rename(new):
                done.append((old, new))
        if done:
            self.history.push(Step("rename", done))
        self.say(f"Rename {len(done)} of {len(dlg.changes)}")

    def _rename_current(self) -> None:
        index = self.columns.currentIndex()
        if index.isValid():
            self._rename(self.model.filePath(index))

    def _delete(self, path: str, permanent: bool = False) -> None:
        """Delete: To the recycle bin (undo brings it back). Shift+Delete: Gone for good, after a question unless Options turns that off."""
        name = Path(path).name

        def really(answer, _all=False):
            if answer is None:
                return
            if permanent:
                try:
                    p = Path(path)
                    remove_tree(p) if p.is_dir() else p.unlink()
                    self.say(f"Erase {name}")
                    self.status.flash_mark("erase")
                except OSError as exc:
                    from . import adminui, elevate
                    from .operations import needs_admin

                    if needs_admin(str(exc)):
                        adminui.offer(self, elevate.Request("delete", (str(Path(path).absolute()),)), f"Erase {name} failed: {exc}")
                    else:
                        self.say(f"Erase {name} failed: {exc}")
                return
            qfile = QFile(path)
            if qfile.moveToTrash():
                self.history.push(Step("trash", [(path, qfile.fileName())]))
                self.say(f"Move {name} to Recycle Bin")
                self.status.flash_mark("trash")
            else:
                self.say(f"Move {name} to Recycle Bin failed")
                # Often a matter of rights: offer to try as administrator.
                if not os.access(str(Path(path).parent), os.W_OK) or "denied" in qfile.errorString().lower():
                    from . import adminui, elevate

                    adminui.offer(self, elevate.Request("delete", (str(Path(path).absolute()),)), f"Move {name} to Recycle Bin failed")

        key = "confirm_permanent" if permanent else "confirm_delete"
        if self.setting(key, permanent) and not getattr(self, "_asked_already", False):
            self.status.ask((f'Permanent deletion of "{name}"' if permanent else f'Move "{name}" to Recycle Bin'), really,
                            ok="Delete permanently" if permanent else "Move to Recycle Bin")
        else:
            really(True)

    def chosen_paths(self) -> list[str]:
        """The items chosen: Several in one list (Shift or Ctrl+click), else the current one."""
        for lst in reversed(self._lists()):
            rows = [i for i in lst.selectionModel().selectedIndexes() if i.column() == 0]
            if len(rows) > 1:
                return [self.model.filePath(i) for i in rows]
        index = self.columns.currentIndex()
        return [self.model.filePath(index)] if index.isValid() else []

    def _lists(self) -> list:
        """The lists of the cascade, first to last."""
        return list(getattr(self.columns, "_columns", None) or getattr(self.columns, "_rows", None) or [])

    def choose_where(self, path: str, how: str, mark: str = "") -> None:
        """Chooses, in the list holding `path`, the items of its group ("group"), or those up to it or from it on in the order shown ("before", "after"; Sorting decides the order: by date it is everything modified before or after it); those with its badge `mark` ("badge"), with any or none ("bookmarked", "not bookmarked"); or all but those chosen ("invert")."""
        index = self.model.index(path)
        target = next((l for l in self._lists() if l.rootIndex() == index.parent()), None)
        if target is None:
            return
        model, root = target.model(), target.rootIndex()
        rows = [r for r in range(model.rowCount(root)) if not target.isRowHidden(r)]
        # Reading order on screen (the model's rows may be sorted differently;
        # in a top-to-bottom cascade items run along a row, then the next row).
        rtl = target.layoutDirection() == Qt.RightToLeft

        def at(r):
            v = target.visualRect(model.index(r, 0, root))
            return (v.top(), -v.left() if rtl else v.left())

        rows.sort(key=at)
        here = rows.index(index.row()) if index.row() in rows else 0
        if how == "group":
            by = self.setting("group_by", "none")
            key = group_key(model, index, by)
            keep = [r for r in rows if group_key(model, model.index(r, 0, root), by) == key]
        elif how in ("badge", "bookmarked", "not bookmarked"):
            def ok(p):
                if how == "badge":
                    return mark in badge_of(p)
                return is_bookmarked(p) == (how == "bookmarked")

            keep = [r for r in rows if ok(model.filePath(model.index(r, 0, root)))]
        elif how == "pattern":
            import re

            keep = [r for r in rows if re.search(mark, model.fileName(model.index(r, 0, root)))]
        elif how == "invert":
            had = {i.row() for i in target.selectionModel().selectedIndexes()}
            keep = [r for r in rows if r not in had]
        elif how == "before":
            keep = rows[: here + 1]
        else:
            keep = rows[here:]
        from PySide6.QtCore import QItemSelection, QItemSelectionModel

        chosen = QItemSelection()
        for r in keep:
            i = model.index(r, 0, root)
            chosen.select(i, i)
        target.selectionModel().select(chosen, QItemSelectionModel.ClearAndSelect)
        self._update_status(self.current_path())

    def _in_background(self, work, done) -> None:
        """`work()` on a thread; `done(result or exception)` back here."""
        import threading

        from PySide6.QtCore import QTimer

        box = {}

        def run():
            try:
                box["r"] = work()
            except Exception as exc:  # reported, not raised
                box["r"] = exc

        th = threading.Thread(target=run, daemon=True)
        th.start()
        timer = QTimer(self)

        def check():
            if not th.is_alive():
                timer.stop()
                done(box.get("r"))

        timer.timeout.connect(check)
        timer.start(100)

    def _checksum(self, path: str, algo: str) -> None:
        from . import tools

        name = tools.DIGEST_NAMES[algo]
        self.say(f"Checksum {Path(path).name} ({name})")

        def done(r):
            if isinstance(r, Exception):
                self.say(f"Checksum failed: {r}")
                return
            self.status.ask(f"{name} of {Path(path).name}: {r}", lambda yes, _all: yes and QGuiApplication.clipboard().setText(r), ok="Copy")

        self._in_background(lambda: tools.digest(path, algo), done)

    def _choose_pattern(self, path: str) -> None:
        """Chooses the names a regular expression finds (the same patterns Sorting, Grouping and Search take); then Delete, Duplicate, Rename or Compress act on them."""
        import re

        from .filemodel import PATTERN

        text, ok = QInputDialog.getText(self, "Choose matching", r"A regular expression (e.g. \.(jpe?g|png)$, ^IMG_\d+):", text=PATTERN[0])
        if not ok or not text:
            return
        try:
            re.compile(text)
        except re.error as exc:
            self.say(f"Not a regular expression: {exc}")
            return
        self.choose_where(path, "pattern", text)

    def _checksum_many(self, paths: list, algo: str) -> None:
        """Every chosen file's checksum, one line each ("<sum>  <name>", as
        sha256sum writes them), to copy."""
        from . import tools

        name = tools.DIGEST_NAMES[algo]
        self.say(f"Checksum {len(paths)} files ({name})")

        def done(r):
            if isinstance(r, Exception):
                self.say(f"Checksum failed: {r}")
                return
            self.status.ask(f"{name} of {len(paths)} files ready", lambda yes, _all: yes and QGuiApplication.clipboard().setText(r),
                            ok="Copy")

        self._in_background(lambda: "\n".join(f"{tools.digest(p, algo)}  {Path(p).name}" for p in paths), done)

    def _compare_checksum(self, path: str) -> None:

        from . import tools

        expected, ok = QInputDialog.getText(self, "Compare with", "Checksum it should have (SHA-256, SHA-512, SHA-1 or MD5):")
        if not ok or not expected.strip():
            return
        algo = tools.algo_for(expected)
        if algo is None:
            self.say("That is not a checksum (hexadecimal, of SHA-256, SHA-512, SHA-1 or MD5 length)")
            return
        self._in_background(lambda: tools.matches(path, expected),
                            lambda r: self.say(f"{Path(path).name}: {tools.DIGEST_NAMES[algo]} " + ("matches" if r is True else "does not match")))

    def preview_current(self) -> None:
        """Space: A look at the file (pictures, PDFs page by page, text);
        Up and Down step through the files beside it."""
        index = self.columns.currentIndex()
        if not index.isValid() or self.model.isDir(index):
            return
        from .preview import OTHER, PreviewWindow, reader_for, set_readers

        set_readers({k: self.setting(k) for k in ("preview_picture", "preview_text", "preview_document", "preview_other")})
        path = self.model.filePath(index)
        if reader_for(Path(path).suffix) is None and OTHER[0] == "nothing":
            return
        parent = index.parent()
        files = [self.model.filePath(self.model.index(r, 0, parent)) for r in range(self.model.rowCount(parent))
                 if not self.model.isDir(self.model.index(r, 0, parent))]
        PreviewWindow(path, files, self).exec()

    def open_content_search(self) -> None:
        """Search inside files (Ctrl+Shift+F): a window of its own for the folder shown."""
        from .contentsearch import ContentSearchDialog

        get = getattr(self, "setting", lambda k, d=None: d)
        settings = getattr(self.window(), "_settings", {})
        save = getattr(self.window(), "_save_setting", lambda k, v: None)
        dlg = self._content_search = ContentSearchDialog(self.current_folder_path(), settings, save, lambda p: self.navigate(p), self)
        dlg.setAttribute(Qt.WA_DeleteOnClose)
        dlg.show()

    def _timing(self, key: str) -> int:
        """A timing in milliseconds (Settings > Timing, else the theme's)."""
        from . import timing

        return timing.of(self, key)

    def toggle_info(self, show: bool | None = None) -> None:
        """The information panel beside the list (View > Information panel; Settings > Information): made at the first call."""
        from PySide6.QtWidgets import QSplitter

        from .infopanel import InfoPanel

        panel = getattr(self, "_info", None)
        if panel is None:
            get = getattr(self, "setting", lambda k, d=None: d)
            panel = self._info = InfoPanel(bool(get("info_checksum", False)), int(get("info_checksum_mb", 16)))
            body = self._info_body = QSplitter(Qt.Horizontal)
            body.setChildrenCollapsible(False)
            at = self._main_layout.indexOf(self._stack)
            self._main_layout.removeWidget(self._stack)
            body.addWidget(self._stack)
            body.addWidget(panel)
            body.setStretchFactor(0, 1)
            self._main_layout.insertWidget(at, body, 1)
            body.show()
            panel.setVisible(False)
        want = (not panel.isVisibleTo(self)) if show is None else show
        panel.setVisible(want)
        if want:
            self._info_update()
        if hasattr(self, "save_setting"):
            self.save_setting("info_panel", want)

    def _info_update(self) -> None:
        panel = getattr(self, "_info", None)
        if panel is None or not panel.isVisibleTo(self):
            return
        paths = self.chosen_paths()
        panel.show_path(paths[0] if len(paths) == 1 else "")

    def toggle_selection_mode(self) -> None:
        """Ctrl+Space: the selection mode on or off (Settings > Selection: selection_key)."""
        from . import selection as _sel

        if not getattr(self, "setting", lambda k, d=None: d)("selection_key", True):
            return
        _sel.State.mode = not _sel.State.mode
        self.say("Selection mode" if _sel.State.mode else "")
        self._repaint_lists()

    def _repaint_lists(self) -> None:
        for lst in self._lists():
            lst.viewport().update()

    def clear_choice(self) -> None:
        """Esc: Nothing chosen any more (the place shown stays); the selection mode ends first."""
        from . import selection as _sel

        if _sel.State.mode:
            _sel.State.mode = False
            self.say("")
            self._repaint_lists()
            return
        for lst in self._lists():
            if len(lst.selectionModel().selectedIndexes()) > 1 or lst is self._lists()[-1]:
                lst.selectionModel().clearSelection()
        self._update_status(self.current_path())

    def choose_all_shown(self) -> None:
        """Ctrl+A: Every item shown in the list in use (those a search left in view), chosen together."""
        lists = self._lists()
        if not lists:
            return
        target = next((l for l in lists if l.hasFocus()), lists[-1])
        model, root = target.model(), target.rootIndex()
        sel = target.selectionModel()
        from PySide6.QtCore import QItemSelection, QItemSelectionModel

        chosen = QItemSelection()
        for r in range(model.rowCount(root)):
            if not target.isRowHidden(r):
                i = model.index(r, 0, root)
                chosen.select(i, i)
        sel.select(chosen, QItemSelectionModel.ClearAndSelect)
        self._update_status(self.current_path())

    def _delete_current(self, permanent: bool = False) -> None:
        paths = self.chosen_paths()
        if paths and not permanent and getattr(self.status, "private", False):
            from .names import count

            what = Path(paths[0]).name if len(paths) == 1 else count(len(paths), "item", where="transfer")

            def answer(yes, _all=False):
                if yes:
                    self._asked_already = True
                    try:
                        self._delete_current(permanent=True)
                    finally:
                        self._asked_already = False

            self.status.ask(f"Permanent deletion of {what} (a private window has no Recycle Bin)",
                            answer, ok="Delete permanently")
            return
        if len(paths) == 1:
            self._delete(paths[0], permanent)
        elif paths:
            self._delete_many(paths, permanent)

    def _delete_many(self, paths: list[str], permanent: bool) -> None:
        """Several chosen items: One question, then each in turn."""
        def really(answer, _all=False):
            if answer is None:
                return
            done = []
            for p in paths:
                if permanent:
                    try:
                        q = Path(p)
                        remove_tree(q) if q.is_dir() else q.unlink()
                        done.append(p)
                    except OSError:
                        pass
                else:
                    qfile = QFile(p)
                    if qfile.moveToTrash():
                        self.history.push(Step("trash", [(p, qfile.fileName())]))
                        done.append(p)
            from .names import count

            if done:
                self.status.flash_mark("erase" if permanent else "trash")
            self.say(("Erase " + count(len(done), "item")) if permanent else f"Move {count(len(done), 'item')} to Recycle Bin")

        key = "confirm_permanent" if permanent else "confirm_delete"
        from .names import count

        if self.setting(key, permanent) and not getattr(self, "_asked_already", False):
            self.status.ask(("Permanent deletion of " + count(len(paths), 'item')) if permanent else f"Move {count(len(paths), 'item')} to Recycle Bin", really,
                            ok="Delete permanently" if permanent else "Move to Recycle Bin")
        else:
            really(True)


    def _copy_current(self, cut: bool = False) -> None:
        paths = self.chosen_paths()
        if not paths:
            return
        from .names import count

        self._set_clipboard(paths, cut=cut)
        self.say(("Cut " if cut else "Copy ") + (Path(paths[0]).name if len(paths) == 1 else count(len(paths), "item", where="transfer")))

    def _cut_current(self) -> None:
        self._copy_current(cut=True)

    def _set_clipboard(self, paths: list[str], *, cut: bool, remember: bool = True) -> None:
        self.clipboard.set(paths, cut=cut, remember=remember and not getattr(self.window(), "private", False))
        self.clipboard.private = bool(getattr(self.window(), "private", False))
        self.status.shimmer()
        # Also placed on the real OS clipboard as file URLs, so a copy made here can be pasted into the system's own file manager too.
        mime = QMimeData()
        mime.setUrls([QUrl.fromLocalFile(p) for p in paths])
        mime.setData("application/x-rill-private", b"1" if getattr(self.window(), "private", False) else b"0")
        from . import privacy

        get = getattr(self, "setting", lambda k, d=None: d)
        marker = b""
        if getattr(self.window(), "private", False):
            marker = privacy.clipboard_marker(str(get("clipboard_private_mode", "off")))
        elif privacy.in_folders(paths, get("clipboard_private_folders", []) or []):
            marker = privacy.clipboard_marker("skip")
        if marker:
            mime.setData(privacy.FORMAT, marker)
        QGuiApplication.clipboard().setMimeData(mime)

    def drop(self, mime, target: str, mods) -> bool:
        """Something dropped into `target`: Files are moved or copied (Ctrl copies, Shift moves; otherwise a move on the same drive), links from a browser are downloaded, a picture or text becomes a new file. Returns whether it was a move."""
        # Dragged from another Rill window of the other kind (private or public): Asked first.
        if mime.hasFormat("application/x-rill-private") and not getattr(self, "_crossing_ok", False):
            source = bytes(mime.data("application/x-rill-private")) == b"1"
            if bool(getattr(self.window(), "private", False)) != source:
                from PySide6.QtCore import QMimeData

                keep = QMimeData()
                keep.setUrls(mime.urls())

                def go():
                    self._crossing_ok = True
                    try:
                        self.drop(keep, target, mods)
                    finally:
                        self._crossing_ok = False

                self._crossing(source, go)
                return False
        # edition: remote
        if mime.hasFormat("application/x-rill-remote"):
            from .remote import between

            between.dropped_on_local(mime, target, bool(mods & Qt.ShiftModifier))
            return False
        # edition: end
        paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        # Dropped back into the folder it came from: Nothing to do.
        paths = [p for p in paths if Path(p).parent.resolve() != Path(target).resolve() and Path(p).resolve() != Path(target).resolve()]
        if not paths and mime.hasUrls() and any(u.isLocalFile() for u in mime.urls()):
            return False
        if paths:
            if mods & Qt.ControlModifier:
                move = False
            elif mods & Qt.ShiftModifier:
                move = True
            else:
                move = Path(paths[0]).anchor.lower() == Path(target).anchor.lower()
            self._transfer_paths(paths, target, move)
            return move
        from .operations import free_name

        web = [u.toString() for u in mime.urls() if u.scheme() in ("http", "https")]
        if web:
            from .web import WebSave

            job = WebSave(web, target)
            job.done.connect(lambda text: text and self.say(text))
            job.finished.connect(lambda: self._jobs.remove(job))
            self._jobs.append(job)
            job.start()
            self.say("Downloading " + ", ".join(web[:2]))
        elif mime.hasImage():
            from PySide6.QtGui import QImage

            dest = free_name(Path(target) / "Image.png")
            QImage(mime.imageData()).save(str(dest))
            self.say(f"Saved {dest.name}")
        elif mime.hasText():
            dest = free_name(Path(target) / "Text.txt")
            dest.write_text(mime.text(), encoding="utf-8")
            self.say(f"Saved {dest.name}")
        return False

    def busy(self) -> bool:
        """Whether a copy or move of this view is still running."""
        return any(t.isRunning() for t in list(getattr(self, "_rows", {})))

    def stop_work(self) -> None:
        """Before the window closes: Running copies stop cleanly and downloads finish, so no thread is destroyed while it runs."""
        if getattr(self, "_loaded_hooked", False):  # once only (stop_work runs on a tab's close and again as it is deleted)
            self._loaded_hooked = False
            _quiet_disconnect(self.model.directoryLoaded, self._loaded)
        for t in list(getattr(self, "_rows", {})):
            if t.isRunning():
                t.cancel()
                t.wait(5000)
        for job in list(self._jobs):
            job.wait(10000)

    def eventFilter(self, obj, event) -> bool:
        from PySide6.QtCore import QEvent, QTimer

        if obj is getattr(getattr(self, "status", None), "clip_btn", None):
            if event.type() == QEvent.Enter:
                self._hover_timer = QTimer.singleShot(450, lambda: obj.underMouse() and self._clipboard_menu())
            return False
        return super().eventFilter(obj, event)

    def _clipboard_window(self) -> None:
        """The clipboard history in a window of its own: Double click (or Choose) makes an entry ready to paste; Paste here pastes it."""
        from PySide6.QtWidgets import (
            QDialog,
            QDialogButtonBox,
            QListWidget,
            QListWidgetItem,
            QVBoxLayout,
        )

        dlg = QDialog(self)
        dlg.setWindowTitle("Clipboard")
        dlg.resize(460, 340)
        lst = QListWidget()
        for paths, cut in self.clipboard.history:
            names = ", ".join(Path(p).name for p in paths[:4]) + (f" and {len(paths) - 4} more" if len(paths) > 4 else "")
            it = QListWidgetItem(("Cut: " if cut else "Copy: ") + names)
            it.setToolTip("\n".join(paths[:30]))
            it.setData(Qt.UserRole, (paths, cut))
            lst.addItem(it)
        box = QDialogButtonBox()
        choose = box.addButton("Choose", QDialogButtonBox.AcceptRole)
        paste = box.addButton("Paste here", QDialogButtonBox.ApplyRole)
        clear = box.addButton("List clearance", QDialogButtonBox.ResetRole)
        clear.setEnabled(bool(self.clipboard.history))
        box.addButton(QDialogButtonBox.Close)

        def pick():
            it = lst.currentItem()
            if it:
                self._pick_clip(*it.data(Qt.UserRole))

        lst.itemDoubleClicked.connect(lambda _i: pick())
        choose.clicked.connect(pick)
        paste.clicked.connect(lambda: (pick(), self._paste()))
        clear.clicked.connect(lambda: (self.clipboard.forget(), lst.clear(), clear.setEnabled(False)))
        box.rejected.connect(dlg.close)
        lay = QVBoxLayout(dlg)
        lay.addWidget(lst)
        lay.addWidget(box)
        dlg.show()

    def _clipboard_menu(self) -> None:
        """Earlier copies and cuts; the chosen one is ready to paste."""
        from PySide6.QtWidgets import QMenu

        m = QMenu(self)
        for paths, cut in self.clipboard.history:
            names = ", ".join(Path(p).name for p in paths[:3]) + (f" and {len(paths) - 3} more" if len(paths) > 3 else "")
            a = m.addAction(("Cut: " if cut else "Copy: ") + names, lambda p=paths, c=cut: self._pick_clip(p, c))
            a.setToolTip(chr(10).join(paths[:20]))
            a.setCheckable(True)
            a.setChecked(paths == self.clipboard.paths and cut == self.clipboard.cut)
        if not self.clipboard.history:
            m.addAction("Nothing copied yet").setEnabled(False)
        m.addSeparator()
        # Greyed while there is nothing to clear.
        m.addAction("List clearance", self.clipboard.forget).setEnabled(bool(self.clipboard.history))
        m.setToolTipsVisible(True)
        b = self.status.clip_btn
        m.exec(b.mapToGlobal(b.rect().topLeft()) if b.isVisible() else self.mapToGlobal(self.rect().center()))

    def _pick_clip(self, paths: list[str], cut: bool) -> None:
        live = [p for p in paths if Path(p).exists()]
        if not live:
            self.say("Those items are gone")
            return
        self._set_clipboard(live, cut=cut, remember=False)
        self.clipboard.set(live, cut=cut)
        self.say(("Cut " if cut else "Copied ") + ", ".join(Path(p).name for p in live[:3]))

    def _paste(self) -> None:
        # Files copied in any program (another file manager too), even before this window was opened, are what is pasted.
        sync = getattr(self.window(), "_outside_copy", None)
        if sync:
            sync()
        # edition: remote
        if self._paste_remote_copy():
            return
        # edition: end
        if not self.clipboard.has_content():
            return
        index = self.columns.currentIndex()
        target_dir = Path(self.current_path())
        if index.isValid() and not self.model.isDir(index):
            target_dir = target_dir.parent
        if self._crossing(getattr(self.clipboard, "private", None), lambda: self._transfer_paths(self.clipboard.paths, str(target_dir), self.clipboard.cut)):
            return
        self._transfer_paths(self.clipboard.paths, str(target_dir), self.clipboard.cut)
        if self.clipboard.cut or getattr(self.window(), "private", False):
            self.clipboard.clear()

    # edition: remote
    def _paste_remote_copy(self) -> bool:
        """Files copied in a server tab (the clipboard format RillRemote) are downloaded into this folder. True when the clipboard held such a note (a plain copy of files is then not what is pasted)."""
        from .i18n import tid
        from .remote import clip

        mime = QGuiApplication.clipboard().mimeData()
        if clip.parse(mime) is None:
            return False
        index = self.columns.currentIndex()
        target = Path(self.current_path())
        if index.isValid() and not self.model.isDir(index):
            target = target.parent
        got = clip.paste_to_local(mime, str(target))
        if got == "gone":
            note = clip.parse(mime)
            self.say(tid("remote_paste_gone", host=note["label"] or note["address"]))
        return True
    # edition: end

    def duplicate(self, paths: list[str], ask_where: bool = False) -> None:
        """Copies beside the originals (or in a folder chosen, with `ask_where`), named by Behavior > Duplicate names."""
        groups: dict[str, list[str]] = {}
        if ask_where:
            from PySide6.QtWidgets import QFileDialog

            where = QFileDialog.getExistingDirectory(self, "Duplicate to", str(Path(paths[0]).parent))
            if not where:
                return
            groups[where] = list(paths)
        else:
            for p in paths:
                groups.setdefault(str(Path(p).parent), []).append(p)
        for folder, items in groups.items():
            t = Transfer(items, folder, move=False, clash_choice="both")
            title = "Duplicate " + (Path(items[0]).name if len(items) == 1 else f"{len(items)} items")
            row = self.status.add_transfer(t, title)
            self._rows[t] = row
            t.progress.connect(row.show_progress)
            row.on_go = lambda folder, pick: self.navigate(pick or folder)
            t.finished_step.connect(self._done_slot(t, lambda x: x.replace("Copied", "Duplicate")))
            t.begin()

    def _transfer_paths(self, paths: list[str], target: str, move: bool) -> None:
        """Copies or moves in the background, each with its own row in the status area (progress, speed, pause, cancel); several may run."""
        paths = [p for p in paths if Path(p).resolve() != Path(target).resolve() and Path(target).resolve() not in Path(p).resolve().parents or Path(p).parent.resolve() == Path(target).resolve()]
        if not paths:
            return
        t = Transfer(paths, target, move=move, clash_choice=self.setting("on_clash", "ask"))
        t.strip_meta = bool(getattr(self.window(), "private", False))  # a private window carries no dates over
        if t.strip_meta:
            from . import scrub

            win = self.window()
            t.date_choice = scrub.date_choice(lambda k, d=None: win._settings.get(k, d), win.theme.name)
        title = ("Move " if move else "Paste ") + (Path(paths[0]).name if len(paths) == 1 else f"{len(paths)} items")
        row = self.status.add_transfer(t, title)
        self._rows[t] = row
        t.progress.connect(row.show_progress)
        row.on_go = lambda folder, pick: self.navigate(pick or folder)  # From and To open the folder, the item chosen
        row.on_drop = self.drop  # something dropped on From or To: copied or moved there, with a row of its own
        t.clash.connect(self._clash_slot(t), Qt.QueuedConnection)
        t.finished_step.connect(self._done_slot(t))
        t.begin()

    def _after_cancel(self, t, step) -> None:
        """A cancelled copy or move: A private window puts everything back at once (it leaves nothing behind); a public one asks whether to."""
        from .operations import revert_transfer

        verb = "move" if t.move else "copy"
        if getattr(self.status, "private", False):
            try:
                revert_transfer(t, step)
            except OSError:
                pass
            return
        if step is None and t.partial is None:
            return
        n = len(step.pairs) if step is not None else 0
        done = f"{n} item{'s' if n != 1 else ''} {'moved' if t.move else 'copied'} before the stop" if n else "a part copied before the stop"

        def answer(yes, _all=False):
            if yes:
                try:
                    revert_transfer(t, step)
                    self.say(f"Revert {verb}")
                except OSError as exc:
                    self.say(f"Could not revert: {exc}")
            elif step is not None:
                self.history.push(step)  # kept, and Undo can still take it back

        self.status.ask(f"Revert of the cancelled {verb} ({done})", answer, ok="Revert")

    def _clash_slot(self, t):
        """A slot taking exactly the signal's one argument (a lambda with a default argument was not called by this PySide)."""
        def slot(name):
            self._on_clash(t, name)

        return slot

    def _done_slot(self, t, fix=lambda x: x):
        def slot(step, text):
            self._on_transfer_done(t, step, fix(text))

        return slot

    def _on_clash(self, t, name: str) -> None:
        if getattr(self.status, "closed", False) and getattr(self.window(), "private", False):
            t.cancel()  # a private window, its status line closed: no question; the copy is cancelled (and so put back)
            return
        if getattr(self.status, "closed", False):
            self.status.setVisible(True)  # a question shows even when the line was closed
        # The situation first, then the question.
        from html import escape

        from .operations import short_form

        folder = short_form(t.target)
        where = Path(folder).name or folder
        kind = "folder" if (Path(str(t.target)) / name).is_dir() else "file"
        shown = name if len(name) <= 32 else name[:15] + "…" + name[-14:]
        # The folder as a link, as a crumb of the address bar: A click goes there.
        text = (f'<a href="{escape(folder)}" style="text-decoration:none; font-weight:600">{escape(where)}</a> '
                f'has a {kind} "{escape(shown)}"')
        self.status.on_link = self.navigate
        self.status.ask(text, lambda key, all_: t.answer_clash(key or "skip", all_), tip=f"{QDir.toNativeSeparators(folder)}\n{name}",
                        choices=[(label, key) for key, label in CLASH_CHOICES[1:]], for_all=True, rich=True)

    def _notice(self, step, text: str) -> None:
        """A system notice for the end of a copy or move of local places: only when Settings > Notice is "All transfers"."""
        win = self.window()
        settings = getattr(win, "_settings", None)
        if settings is None:
            return
        if getattr(win, "private", False):
            return
        from . import notices
        from .i18n import t as _t

        if step is None:
            notices.send(settings, notices.LOCAL, _t("Transfer failed"), text, failure=True, plain=_t("Transfer failed"))
        else:
            notices.send(settings, notices.LOCAL, _t("Transfer finished"), text, plain=_t("Transfer finished"))

    def _on_transfer_done(self, t, step, text: str) -> None:
        self._notice(step, text)
        if getattr(t, "cancelled", False):
            self._after_cancel(t, step)
            step = None  # not kept for Undo: reverted, or asked about below
        row = self._rows.pop(t, None)
        if row is not None:
            # A finished copy or move can be reverted from its row: The row stays a few seconds (until closed, when popups stay), with Revert.
            done = step is not None and not getattr(t, "cancelled", False)
            permanent = self.setting("popups", "temporary") == "permanent"
            if done or permanent:
                snap = _snapshot(step) if done else {}
                row.finish(text, lambda r=row: self.status.remove_transfer(r),
                           (lambda _checked=False, r=row, s=step, k=snap: self._ask_revert(t, s, r, k)) if done else None)
                # A finished row stays a while (Settings: done_rows, done_seconds), then fades; or stays; or goes at once.
                from .theme import done_stay

                stay = done_stay(self.setting)
                if stay == 0:
                    self._drop_row(row)
                elif stay != "inf" and not permanent:
                    from PySide6.QtCore import QTimer as _T

                    _T.singleShot(int(float(stay) * 1000), lambda r=row: self._fade_row(r))
            else:
                self.status.remove_transfer(row)
        from . import adminui, elevate
        from .operations import needs_admin

        if step is None and needs_admin(text):
            verb = "move" if t.move else "copy"
            adminui.offer(self, elevate.Request(verb, tuple(str(Path(x).absolute()) for x in t.sources), str(Path(t.target).absolute())),
                          ("Move " if t.move else "Paste ") + (t.sources[0].name if len(t.sources) == 1 else f"{len(t.sources)} items") + " needs administrator rights")
            return
        if step is not None:
            self.history.push(step)
            self._auto_rules([b for _a, b in step.pairs])
        try:
            self._update_status(self.current_path())
        except RuntimeError:
            pass
        self._redraw_after_transfer()
        # "Copied x" reads as the command: "Paste x"; "Moved x": "Move x".
        self.say(text.replace("Copied", "Paste").replace("Moved", "Move"))

    def _redraw_after_transfer(self) -> None:
        """After a copy or move: The columns (counts, icons, names) and the status line drawn again at once, and once more when the folder watcher has caught up."""
        from PySide6.QtCore import QTimer as _T

        def redraw():
            try:
                for view in self.findChildren(QAbstractItemView):
                    if view.isVisible():
                        view.viewport().update()
                self._update_status(self.current_path())
            except RuntimeError:  # the view closed meanwhile
                pass

        redraw()
        _T.singleShot(500, redraw)


    def _keep_chosen_in_view(self) -> None:
        """Rows growing under the cascade must not cover the chosen item: It is scrolled back into sight."""
        try:
            col = self.columns.currentColumn() if hasattr(self.columns, "currentColumn") else None
            views = [col] if col is not None else [c for c in self.columns.findChildren(QAbstractItemView) if c.isVisible()]
            for view in views:
                idx = view.currentIndex()
                if idx.isValid():
                    view.scrollTo(idx)
        except RuntimeError:
            pass

    def _crossing(self, source_private, go) -> bool:
        """From a private window into a public one, or the other way: Asked first (a private window writes no dates; a public one keeps them). True when asked (go() runs on yes)."""
        here = bool(getattr(self.window(), "private", False))
        if source_private is None or bool(source_private) == here:
            return False
        what = "into a private window (no dates kept)" if here else "from a private window into a public one"
        self.status.ask(f"Copy or move {what}", lambda yes, _all: yes and go(), ok="Go on")
        return True

    def _ask_revert(self, t, step, row, snap) -> None:
        """Revert in a public window asks first (a click by accident); a private one keeps nothing, so it reverts at once."""
        if getattr(self.window(), "private", False):
            self._revert_done(t, step, row, snap)
            return
        what = "move" if t.move else "copy"
        self.status.ask(f"Revert of the {what}: everything back as it was before", lambda yes, _all: yes and self._revert_done(t, step, row, snap),
                        ok="Revert", ok_icon="revert")

    def _fade_row(self, row) -> None:
        """A finished row fading out, then gone (Settings: done_fade, fade or at once)."""
        if self.setting("done_fade", "fade") != "fade":
            self._drop_row(row)
            return
        try:
            from PySide6.QtCore import QPropertyAnimation
            from PySide6.QtWidgets import QGraphicsOpacityEffect

            effect = QGraphicsOpacityEffect(row)
            row.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", row)
            anim.setDuration(self._timing("row_fade_ms") or 1)
            anim.setStartValue(1.0)
            anim.setEndValue(0.0)
            anim.finished.connect(lambda r=row: self._drop_row(r))
            anim.start()
            row._fade = anim
        except RuntimeError:
            pass

    def _drop_row(self, row) -> None:
        try:
            self.status.remove_transfer(row)
        except RuntimeError:
            pass  # closed meanwhile

    def _revert_done(self, t, step, row, snap=None) -> None:
        """Revert on a finished row: The copy taken away, or the move put back; the step leaves Undo as well. An item changed since (edited, removed, or its old name taken by a new one) is left as it is, and said so."""
        from .operations import Step, revert_transfer

        safe, changed = [], 0
        for a, b in step.pairs:
            now = _stat_of(b)
            if now is None or (snap and snap.get(b) != now) or (step.kind == "move" and Path(a).exists()):
                changed += 1
            else:
                safe.append((a, b))
        if safe:
            revert_transfer(t, Step(step.kind, safe))
        if changed:
            self.say(f"Revert: {len(safe)} of {len(step.pairs)} ({changed} changed since, left as it is)")
        try:
            self.history._undo.remove(step)
        except (AttributeError, ValueError):
            pass
        self._drop_row(row)
        if not changed:
            self.say("Revert of the move" if t.move else "Revert of the copy")


    def _new_folder(self) -> None:
        index = self.columns.currentIndex()
        target_dir = Path(self.current_path())
        if index.isValid() and not self.model.isDir(index):
            target_dir = target_dir.parent

        def done(name, _all):
            name = (name or "").strip()
            if not name:
                return
            from .operations import name_problem

            why = name_problem(name)
            if why:
                self.say(f"New folder {name}: {why}")
                return
            new_dir = target_dir / name
            if new_dir.exists():
                self.say(f"New folder: {name} exists")
                return
            try:
                new_dir.mkdir()
                self.history.push(Step("new_folder", [("", str(new_dir))]))
                self.say(f"New folder {name}")
            except OSError as exc:
                from . import adminui, elevate
                from .operations import needs_admin

                if needs_admin(str(exc)):
                    adminui.offer(self, elevate.Request("mkdir", (str(target_dir.absolute()),), name), f"New folder {name} failed: {exc}")
                else:
                    self.say(f"New folder {name} failed: {exc}")

        self.status.ask("New folder", done, edit="New folder", ok="Create")

    _WORDS = {"rename": "rename", "move": "move", "copy": "copy", "new_folder": "new folder", "trash": "delete", "extract": "extraction", "compress": "compression", "split": "split", "merge": "merge"}

    def undo(self) -> None:
        try:
            step = self.history.undo()
            if step:
                self.say(f"Undo {self._WORDS.get(step.kind, step.kind)}")
        except OSError as exc:
            QMessageBox.warning(self, "Undo", f"Could not undo: {exc}")

    def redo(self) -> None:
        try:
            step = self.history.redo()
            if step:
                self.say(f"Redo {self._WORDS.get(step.kind, step.kind)}")
        except OSError as exc:
            QMessageBox.warning(self, "Redo", f"Could not redo: {exc}")

    def _show_properties(self, path: str) -> None:
        """Name, type, where, size, dates; and the Hidden and Read-only marks, set or cleared from here."""
        import os
        import stat

        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QFormLayout, QLabel

        from . import shell_ops as ops

        info = QFileInfo(path)
        dlg = QDialog(self)
        dlg.setWindowTitle("Properties")
        form = QFormLayout(dlg)
        fmt = lambda dt: __import__('rill.i18n', fromlist=['date_text']).date_text(dt)
        for label, value in (("Name", info.fileName() or QDir.toNativeSeparators(path)),
                             ("Type", "Folder" if info.isDir() else (info.suffix().upper() + " file" if info.suffix() else "File")),
                             ("Location", QDir.toNativeSeparators(info.absolutePath())),
                             ("Size", "-" if info.isDir() else f"{_human_size(info.size())} ({info.size():,} bytes)"),
                             ("Created", fmt(info.birthTime()) if info.birthTime().isValid() else "-"),
                             ("Modified", fmt(info.lastModified()))):
            v = QLabel(value)
            v.setTextInteractionFlags(Qt.TextSelectableByMouse)
            form.addRow(label, v)
        hidden = QCheckBox("Hidden")
        hidden.setChecked(ops.is_hidden(path))
        readonly = QCheckBox("Read-only")
        readonly.setChecked(not os.access(path, os.W_OK))
        form.addRow("", hidden)
        form.addRow("", readonly)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(dlg.accept)
        box.rejected.connect(dlg.reject)
        form.addRow(box)
        if not dlg.exec():
            return
        current = path
        if hidden.isChecked() != ops.is_hidden(current):
            current = ops.set_hidden(current, hidden.isChecked())
            self.say(("Hide " if hidden.isChecked() else "Unhide ") + Path(current).name)
        if readonly.isChecked() == os.access(current, os.W_OK):
            mode = os.stat(current).st_mode
            try:
                os.chmod(current, (mode & ~stat.S_IWRITE) if readonly.isChecked() else (mode | stat.S_IWRITE))
                self.say(("Read-only " if readonly.isChecked() else "Writable ") + Path(current).name)
            except PermissionError as exc:
                from . import adminui, elevate

                adminui.offer(self, elevate.Request("readonly", (str(Path(current).absolute()),), "", "on" if readonly.isChecked() else "off"),
                              f"{Path(current).name}: {exc}")

    def open_filter(self) -> None:
        """The filter bar above the list (Ctrl+I): made at the first call, with the mode, the case and the delay of Settings > Filter."""
        from . import settings30, theme
        from .filterbar import FilterBar

        bar = getattr(self, "_filter_bar", None)
        if bar is None:
            get = getattr(self, "setting", lambda key, default=None: default)
            delay = settings30.value({"filter_delay_ms": get("filter_delay_ms", None)}, "filter_delay_ms", theme.load_theme())
            bar = self._filter_bar = FilterBar(str(get("filter_mode", "plain")), bool(get("filter_case", False)), int(delay), self)
            bar.changed.connect(lambda q: getattr(self.window(), "_search", lambda _q: None)(q))
            self._main_layout.insertWidget(1, bar)
        bar.open_bar()

    def _split_parts(self, path: str) -> None:
        """Cuts the file into parts of Settings > Archive > Part size, off the window's thread."""
        from . import splitmerge

        mb = float(getattr(self, "setting", lambda k, d=None: d)("split_part_mb", 19))

        def done(r) -> None:
            if isinstance(r, Exception):
                self.say(f"Split {Path(path).name} failed: {r}")
            else:
                self.history.push(r)
                self.say(f"Split {Path(path).name}")

        self._in_background(lambda: splitmerge.split(path, mb), done)

    def _merge_parts(self, path: str) -> None:
        from . import splitmerge

        def done(r) -> None:
            if isinstance(r, Exception):
                self.say(f"Merge failed: {r}")
            else:
                self.history.push(r)
                self.say(f"Merge {Path(r.pairs[0][1]).name}")

        self._in_background(lambda: splitmerge.merge(path), done)

    def _auto_rules(self, paths: list[str]) -> None:
        """The automatic rules (Settings > Automatic) on what a copy, move or paste brought, off the window's thread."""
        settings = getattr(self.window(), "_settings", {})
        from . import autorules

        if not autorules.rules_from(settings) and not settings.get("auto_hide_sensitive"):
            return
        word = None
        if any(r.action == "encrypt" and matches for r in autorules.rules_from(settings) for matches in [any(autorules.matches(r, p) for p in paths)]):
            word = self._rules_passphrase()  # asked here, on the window's thread, once for the session
            if word is None:
                self.say("Seal cancelled")
                return

        def done(r) -> None:
            if isinstance(r, Exception):
                self.say(f"Automatic rule failed: {r}")
            elif r:
                self.say("; ".join(r[:3]) + (f" and {len(r) - 3} more" if len(r) > 3 else ""))

        self._in_background(lambda: autorules.apply(paths, settings, word), done)

    _passphrase: str | None = None

    def _rules_passphrase(self) -> str | None:
        """The passphrase of the encrypting rules: asked once for the session, kept in memory only."""
        if self._passphrase is None:
            from PySide6.QtWidgets import QLineEdit

            from .i18n import t

            text, ok = QInputDialog.getText(self, t("Seal"), t("Passphrase"), QLineEdit.Password)
            if not ok or not text:
                return None
            FileView._passphrase = text
        return self._passphrase

    def _compress(self, chosen: list[str], fmt: str) -> None:
        """An archive of the chosen items beside the first; Undo removes it."""
        try:
            out = tools.compress(chosen, fmt)
        except OSError as exc:
            self.say(f"Compress failed: {exc}")
            return
        self.history.push(Step("compress", [(p, str(out)) for p in chosen]))
        self.say(f"Compress {out.name}")

    def _extract_here(self, path: str) -> None:
        """Extraction next to the archive, off the window's thread; a protected place offers administrator rights, an unsafe or damaged archive says why."""
        from . import shell_ops as ops

        def done(r) -> None:
            if isinstance(r, PermissionError):
                from . import adminui, elevate

                where = str(Path(path).absolute().parent)
                adminui.offer(self, elevate.Request("extract", (str(Path(path).absolute()),), where), f"Extract {Path(path).name} failed: {r}")
            elif isinstance(r, Exception):
                self.say(f"Extract {Path(path).name} failed: {r}")
            else:
                self.history.push(Step("extract", [(path, str(r))]))
                self.say(f"Extract {r.name}")

        self._in_background(lambda: ops.extract(path), done)

    def _set_address(self, path: str) -> None:
        if hasattr(self, "setting"):
            self.address_bar.show_file = bool(self.setting("address_file", False))
            if not getattr(self.address_bar, "_configured", False):  # Settings > Location bar, read once for this tab
                from . import settings30, theme

                self.address_bar._configured = True
                self.address_bar.complete_on = bool(self.setting("location_complete", True))
                self.address_bar.complete_delay = int(settings30.value({"location_delay_ms": self.setting("location_delay_ms", None)}, "location_delay_ms", theme.load_theme()))
                self.address_bar.complete_max = int(self.setting("location_max", 12))
                from . import selection as _sel

                _sel.State.boxes = str(self.setting("check_boxes", "hover"))
                from . import customkeys

                customkeys.apply(self, self.setting("custom_keys", {}) or {})
                if self.setting("info_panel", False):
                    self.toggle_info(True)
            if self.address_bar.show_file_changed is None and hasattr(self, "save_setting"):
                self.address_bar.show_file_changed = lambda on: self.save_setting("address_file", on)
        self.address_bar.setText(QDir.toNativeSeparators(path))
        self.path_changed.emit(path)
        self._update_status(path)

    def _folder_of_current(self) -> str:
        try:
            here = self.current_path()
        except RuntimeError:
            return ""
        return here if Path(here).is_dir() else str(Path(here).parent)

    def _schedule_recount(self, *_a) -> None:
        """Items came or went in a folder: the counts again shortly."""
        self._recount.start()

    def _loaded(self, folder: str) -> None:
        try:
            here = self.current_path()
        except RuntimeError:
            return
        if here and Path(folder) == (Path(here) if Path(here).is_dir() else Path(here).parent):
            self._update_status(here)

    def _folder_counts(self, folder: str):
        """(items, subfolders, files, bytes of the files) of a folder, from the model (which has read it already; one not read yet is asked for, and the count follows)."""
        root = self.model.index(folder)
        if self.model.canFetchMore(root):
            self.model.fetchMore(root)
        n = self.model.rowCount(root)
        sub = size = 0
        for r in range(n):
            idx = self.model.index(r, 0, root)
            if self.model.isDir(idx):
                sub += 1
            else:
                size += self.model.size(idx)
        return n, sub, n - sub, size

    def _totals(self, files: list) -> list:
        """Several files chosen: their pages in all (when all are PDF) and the latest change, as one chose or the theme has it (Settings: status_totals; up to 200 files, so a large choice stays quick)."""
        from . import theme as _theme
        from .i18n import date_text
        from .names import count

        wanted = self.setting("status_totals", None)
        if wanted is None:
            wanted = _theme.THEME_STATUS_TOTALS.get(_theme.load_theme(), ["pages", "latest"])
        if not wanted or len(files) > 200:
            return []
        out = []
        if "pages" in wanted and all(p.lower().endswith(".pdf") for p in files) and self.setting("page_count", True):
            from .preview import pdf_pages

            pages = sum(pdf_pages(p) or 0 for p in files)
            if pages:
                out.append(count(pages, "page"))
        if "latest" in wanted:
            from .i18n import t as _t

            out.append(_t("latest") + " " + date_text(max(QFileInfo(p).lastModified() for p in files)))
        return out

    def _file_details(self, path: str) -> list:
        """What a single file can tell cheaply, each part one's choice (Settings: status_details): PDF pages, a picture's size, a text's characters, a Markdown file's words."""
        wanted = self.setting("status_details", ["pages", "image size"]) or []
        low = path.lower()
        out = []
        from .names import count

        if "pages" in wanted and low.endswith(".pdf") and self.setting("page_count", True):
            from .preview import pdf_pages

            n = pdf_pages(path) or 0
            if n:
                out.append(count(n, "page"))
        if "image size" in wanted and low.endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp", ".webp", ".ico", ".tif", ".tiff")):
            from PySide6.QtGui import QImageReader

            size = QImageReader(path).size()  # the header only, not the picture
            if size.isValid():
                from .i18n import digits

                # A proper multiplication sign, the numbers in the language's digits.
                out.append(digits(f"{size.width()} × {size.height()}"))
        if low.endswith((".docx", ".xlsx", ".pptx", ".odt", ".ods", ".odp")):
            from .i18n import t as _t
            from .preview import document_author

            who = document_author(path)
            if who:
                out.append(f"{_t('Author')}: {who}")
        if low.endswith((".txt", ".md", ".csv", ".log", ".py", ".json", ".yaml", ".yml", ".tex", ".ini")) and (
                "characters" in wanted or ("words" in wanted and low.endswith(".md"))):
            try:
                if QFileInfo(path).size() <= 4 * 1024 * 1024:  # not a huge log
                    text = Path(path).read_text(encoding="utf-8", errors="replace")
                    if "words" in wanted and low.endswith(".md"):
                        out.append(count(len(text.split()), "word"))
                    elif "characters" in wanted:
                        out.append(count(len(text), "character"))
            except OSError:
                pass
        return out

    def _update_status(self, path: str) -> None:
        """As Explorer: How many items the folder has, in a field of its own (a long number does not push the rest), then what is selected:
            40 items     1 selected (3 MB, 12 pages, 21/11/26 9:46)
            40 items     1 selected (2 subfolders, 9 files, 3 MB)
            40 items     3 selected (2 PDF, 1 PNG, 1.2 MB)
            40 items     2 selected (2 PDF, 4 MB, 30 pages, latest 21/11/26 9:46)
        With nothing selected, what the folder holds after the count."""
        if getattr(self, "_info", None) is not None and self._info.isVisibleTo(self):
            from PySide6.QtCore import QTimer

            timer = getattr(self, "_info_timer", None)
            if timer is None:
                timer = self._info_timer = QTimer(self)
                timer.setSingleShot(True)
                timer.setInterval(60)  # after the choice has settled; the last call wins
                timer.timeout.connect(self._info_update)
            timer.start()
        if not self.show_status_bar:
            return
        from .i18n import date_text
        from .i18n import t as _t
        from .names import capped, count, describe_choice

        chosen = self.chosen_paths() if hasattr(self, "columns") else []
        # A place opened as the first column is where one is, not a choice: Its items are counted.
        root = getattr(self, "_place_root", None)
        if root and [str(Path(p)) for p in chosen] == [str(Path(root))]:
            chosen = []
        info = QFileInfo(path)
        if not chosen and info.isFile():
            chosen = [path]
        if chosen:
            # The folder the selection is in; a chosen folder's own contents come after "selected".
            folder = str(Path(chosen[-1]).parent)
        else:
            folder = path if info.isDir() else str(Path(path).parent)
        n, sub, nfiles, size = self._folder_counts(folder)
        left = count(n, "item", where="status")
        if not chosen:
            held = ([count(sub, "folder")] if sub else []) + ([count(nfiles, "file"), _human_size(size)] if nfiles else [])
            right = ", ".join(held) if held else _t("Empty")
        else:
            files = [p for p in chosen if QFileInfo(p).isFile()]
            folders = [p for p in chosen if p not in files]
            # The chosen count padded to four digits with figure spaces (each as wide as a digit), so what follows stays put as the count grows.
            right = " " * max(0, 4 - len(str(len(chosen)))) + _t(f"{capped(len(chosen), 'status')} selected")
            # Everything about the choice in one bracket, a folder's or a file's alike: 1 selected (3 MB, 12 pages, 21/11/26 9:46).
            parts = []
            if len(chosen) > 1 and self.setting("status_by_type", True):
                kinds = describe_choice(files, folders, by_type=True)
                if "(" in kinds:
                    parts.append(kinds[kinds.index("(") + 1:kinds.index(")")])
            if len(folders) == 1 and len(chosen) == 1:
                _n, fsub, ffiles, fsize = self._folder_counts(folders[0])
                parts += (([count(fsub, "subfolder")] if fsub else []) + ([count(ffiles, "file"), _human_size(fsize)] if ffiles else [])) or [_t("Empty")]
            if files:
                parts.append(_human_size(sum(QFileInfo(p).size() for p in files)))
            if len(chosen) == 1 and files:
                parts += self._file_details(files[0])
                parts.append(date_text(QFileInfo(files[0]).lastModified()))
            elif len(files) > 1 and not folders:
                parts += self._totals(files)
            if parts:
                right += " (" + ", ".join(parts) + ")"
        # The count in a field of fixed width: as wide as "99999 items".
        width = self.status_label.fontMetrics().horizontalAdvance(count(9999, "item")) + 10
        from html import escape

        self.status_label.setTextFormat(Qt.RichText)
        from .statusbar import STATUS_INSET

        self.status_label.setContentsMargins(STATUS_INSET, 0, 0, 0)
        self.status_label.setText(f"<table cellspacing=0 cellpadding=0><tr><td width={width}>{escape(left)}</td>"
                                  f"<td>{escape(right)}</td></tr></table>")
        self.status_label.setToolTip(f"{left}    {right}")

    def _on_address_entered(self) -> None:
        path = self.address_bar.text().strip()
        # edition: remote
        from .remote import address as remote_address

        if remote_address.is_remote(path) and hasattr(self.window(), "_open_remote"):
            self.window()._open_remote(path)
            self.address_bar.setText(self.current_path())
            return
        # edition: end
        if path and QDir(path).exists():
            self.navigate(path)
        else:
            self.address_bar.setText(self.current_path())
