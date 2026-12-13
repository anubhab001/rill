"""The address bar in two forms: Clickable folder segments, each followed by a chevron listing the folders inside it; and the editable path (F6, or a click on the empty part of the bar). Enter goes there; Escape goes back to the segments.

Long paths fold their first folders into a « menu. Right-click copies or edits the path. Files dropped on a segment go into that folder. While typing, folder names complete; ~ and %NAME% (environment variables) are expanded."""

from __future__ import annotations

import os
from pathlib import Path

from PySide6.QtCore import QDir, QEvent, QSize, Qt, Signal
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLineEdit,
    QMenu,
    QScrollArea,
    QStackedWidget,
    QToolButton,
    QWidget,
)

from .names import place_name, shown_label


class _Crumbs(QWidget):
    clicked_empty = Signal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.LeftButton:
            self.clicked_empty.emit()


class _Segment(QToolButton):
    """One folder of the path; takes drops."""

    def __init__(self, folder: str, bar: AddressBar) -> None:
        super().__init__()
        self.folder, self._bar = folder, bar
        self.setProperty("no_tr", True)  # a folder's name, never translated
        self.setAutoRaise(True)
        self.setAcceptDrops(True)

    def dragEnterEvent(self, event) -> None:
        if event.mimeData().hasUrls() or event.mimeData().hasText() or event.mimeData().hasImage():
            self.setDown(True)
            event.acceptProposedAction()

    def dragLeaveEvent(self, event) -> None:
        self.setDown(False)

    def dropEvent(self, event) -> None:
        self.setDown(False)
        self._bar.dropped.emit(event.mimeData(), self.folder, event.modifiers())
        event.acceptProposedAction()


CRUMB_CSS = {
    # Each folder a small button: A light fill and a fine outline, so it reads as something to press; stronger under the pointer.
    "": ("#crumbs { background: palette(base); border: 1px solid rgba(128, 128, 128, 0.35); border-radius: 5px; }"
         "#crumbs QToolButton { border: 1px solid rgba(128, 128, 128, 0.28); border-radius: 4px; padding: 0px 5px;"
         " margin: 2px 1px; background: rgba(128, 128, 128, 0.07); }"
         "#crumbs QToolButton:hover { background: rgba(47, 111, 196, 0.16); border-color: rgba(47, 111, 196, 0.6); }"
         "#crumbs QToolButton:pressed { background: rgba(47, 111, 196, 0.3); }"),
    # A sunken white field; inside it grey keys lit from the top left.
    "Retro": ("#crumbs { background: #ffffff; border: 2px inset #808080; border-radius: 0px; }"
              "#crumbs QToolButton { border: 2px outset #dfdfdf; border-radius: 0px; padding: 0px 5px; margin: 1px 1px;"
              " background: #d4d0c8; color: #000000; }"
              "#crumbs QToolButton:hover { background: #e0ddd6; }"
              "#crumbs QToolButton:pressed { border: 2px inset #808080; background: #c8c4bc; padding: 1px 4px 0px 6px; }"),
}

def _retro_too(styles: dict) -> None:
    """Retro Light is Retro; Retro Dark the same keys in charcoal."""
    from .theme import retro_dark

    styles["Retro Light"] = styles["Retro"]
    styles["Retro Dark"] = retro_dark(styles["Retro"])


_retro_too(CRUMB_CSS)
_CHEVRON_CSS = ("#crumbs QToolButton[chevron=\"true\"] { border: none; background: transparent; color: rgba(128, 128, 128, 0.95);"
                " padding: 0px; margin: 2px 0px; min-width: 14px; max-width: 16px; }"
                "#crumbs QToolButton[chevron=\"true\"]:hover { color: palette(highlight); }"
                "#crumbs QToolButton[helper=\"true\"] { border: none; background: transparent; padding: 0px; margin: 0px 1px; border-radius: 4px; }"
                "#crumbs QToolButton[helper=\"true\"]:hover { background: rgba(128, 128, 128, 0.2); }")


class _WheelScroll(QScrollArea):
    """The wheel moves the strip sideways."""

    def wheelEvent(self, event) -> None:
        bar = self.horizontalScrollBar()
        bar.setValue(bar.value() - event.angleDelta().y() - event.angleDelta().x())
        event.accept()


def expand(text: str) -> str:
    """~ and %NAME% (or $NAME) expanded; quotes around a pasted path removed."""
    text = text.strip().strip('"')
    # A folder may be named "$HOME" or "%TEMP%" itself: What exists as typed is taken as typed.
    if os.path.exists(text):
        return text
    return os.path.expandvars(os.path.expanduser(text))


class AddressBar(QStackedWidget):
    returnPressed = Signal()
    go = Signal(str)
    refresh = Signal()
    # Something dropped on a segment: mime data, the folder, the modifiers.
    dropped = Signal(object, str, object)

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.edit = QLineEdit()
        self.edit.returnPressed.connect(self._entered)
        self.edit.installEventFilter(self)
        self.edit.setClearButtonEnabled(True)

        self.crumbs = _Crumbs()
        self._row = QHBoxLayout(self.crumbs)
        self._row.setContentsMargins(2, 0, 2, 0)
        self._row.setSpacing(0)
        self.crumbs.clicked_empty.connect(self.start_editing)
        self.crumbs.setObjectName("crumbs")
        self.crumbs.setAttribute(Qt.WA_StyledBackground, True)
        # As Windows Explorer draws it: One quiet frame; inside it flat names that light softly under the pointer, small grey chevrons between.
        self.set_look("")
        self.crumbs.setContextMenuPolicy(Qt.CustomContextMenu)
        self.crumbs.customContextMenuRequested.connect(self._menu)
        self.addWidget(self.crumbs)
        self.addWidget(self.edit)
        self.setFixedHeight(self.edit.sizeHint().height() + 2)
        self._make_icon = None
        self._path = ""
        self._full = ""
        self.show_file = False
        self.overflow = "scroll"  # or "collapse" (Settings > Layout)
        self.show_file_changed = None  # called with the new choice
        self._visited: list[str] = []  # places shown, newest first (the ⌄ list)
        self._segments: list[list[QToolButton]] = []
        self._more: QToolButton | None = None

    def set_look(self, theme: str, palette=None) -> None:
        """The crumbs in the theme's manner: Retro's are raised grey keys that sink when pressed; the others, soft modern buttons. With a palette (the window's), its colors are written into the sheet, which would otherwise read the palette this part had when it was made."""
        css = CRUMB_CSS.get(theme, CRUMB_CSS[""]) + _CHEVRON_CSS
        if palette is not None:
            import re

            from PySide6.QtGui import QPalette

            roles = {"base": QPalette.Base, "highlight": QPalette.Highlight, "window": QPalette.Window, "text": QPalette.Text, "mid": QPalette.Mid,
                     "button": QPalette.Button}
            css = re.sub(r"palette\((\w+)\)", lambda m: palette.color(roles[m.group(1)]).name() if m.group(1) in roles else m.group(0), css)
        self.crumbs.setStyleSheet(css)

    # The QLineEdit-like interface FileView uses.
    def setText(self, path: str) -> None:
        self._full = path
        # As Explorer does: A chosen file shows its folder (the path one copies), unless the file itself is asked for (Show file name).
        if path and not self.show_file and Path(path).is_file():
            path = str(Path(path).parent)
        self._path = path
        if path:
            self._visited = [path] + [p for p in self._visited if p != path]
            del self._visited[15:]
        self.edit.setText(QDir.toNativeSeparators(path))
        self._build()
        self.setCurrentWidget(self.crumbs)

    def text(self) -> str:
        return expand(self.edit.text())

    def selectAll(self) -> None:
        self.start_editing()

    def setFocus(self, *args) -> None:
        self.start_editing()

    # Settings > Location bar (set by the tab): complete, delay (ms), choices.
    complete_on = True
    complete_delay = 150
    complete_max = 12
    leave = Signal()  # Ctrl+L again or Esc: back to the list

    def _ensure_completer(self) -> None:
        """Folder names complete while typing; made the first time the path is edited, so opening a tab stays quick."""
        if not self.complete_on or getattr(self, "_completer", None) is not None:
            return
        from .location import PathCompleter

        self._completer = PathCompleter(self.edit, self.complete_delay, self.complete_max)

    def start_editing(self) -> None:
        self._ensure_completer()
        self.setCurrentWidget(self.edit)
        self.edit.setFocus()
        self.edit.selectAll()

    def toggle_editing(self) -> None:
        """Ctrl+L: into the bar, and out again when it is already in use."""
        if self.currentWidget() is self.edit and self.edit.hasFocus():
            self.setText(self._full)
            self.leave.emit()
        else:
            self.start_editing()

    def _entered(self) -> None:
        self.returnPressed.emit()

    def _menu(self, pos) -> None:
        m = QMenu(self)
        native = QDir.toNativeSeparators(self._path)
        m.addAction("Copying path", lambda: QGuiApplication.clipboard().setText(native))
        m.addAction("Path editing\tF6", self.start_editing)
        m.addSeparator()
        whole = m.addAction("Showing file name")
        whole.setCheckable(True)
        whole.setChecked(self.show_file)
        whole.setToolTip("Chosen file in address bar, not only its folder")
        whole.toggled.connect(self._toggle_file)
        m.exec(self.crumbs.mapToGlobal(pos))

    def _toggle_file(self, on: bool) -> None:
        self.show_file = on
        self.setText(self._full)
        if self.show_file_changed:
            self.show_file_changed(on)

    def eventFilter(self, obj, event) -> bool:
        if obj is self.edit and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self.setText(self._full)
            self.leave.emit()
            return True
        if obj is self.edit and event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Tab, Qt.Key_Backtab) \
                and self._full and Path(self._full).is_file():
            # A file chosen: Tab cycles what the box holds, ready to copy: its folder, its full path, its name with the extension.
            full = QDir.toNativeSeparators(self._full)
            forms = [QDir.toNativeSeparators(str(Path(self._full).parent)), full, Path(self._full).name]
            now = self.edit.text()
            k = forms.index(now) if now in forms else 0
            step = -1 if event.key() == Qt.Key_Backtab else 1
            self.edit.setText(forms[(k + step) % len(forms)])
            self.edit.selectAll()
            return True
        if obj is self.edit and event.type() == QEvent.FocusOut and not (self.edit.completer() and self.edit.completer().popup().isVisible()):
            self.setCurrentWidget(self.crumbs)
        return False

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._fit()

    def _clear(self) -> None:
        while self._row.count():
            w = self._row.takeAt(0).widget()
            if w:
                w.hide()
                w.deleteLater()  # not detached first: a detached widget is a stray window until deleted
        self._segments = []

    def _build(self) -> None:
        self._clear()
        p = Path(self._path) if self._path else None
        if p is None:
            return
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QLabel

        icon = QLabel()
        from .iconpack import provider

        icon.setPixmap(provider().icon(QFileInfo(self._path)).pixmap(16, 16))
        icon.setContentsMargins(6, 0, 2, 0)
        self._row.addWidget(icon)
        self._more = QToolButton()
        self._more.setText("«")
        self._more.setAutoRaise(True)
        self._more.setToolTip("Folders further up")
        self._more.clicked.connect(self._show_hidden)
        self._row.addWidget(self._more)
        parts = [p] + list(p.parents)
        parts.reverse()
        # A place opened as the cascade's root: The crumbs start at it.
        base = Path(self.base) if getattr(self, "base", None) else None
        if base is not None and base in parts:
            parts = parts[parts.index(base):]
        # Scroll (the default): every folder stays, in a strip that scrolls (wheel or its thin bar), the last one in view; Collapse: the first ones fold into «, as Explorer does.
        row = self._row
        if self.overflow == "scroll":
            from PySide6.QtWidgets import QScrollArea

            strip = QWidget()
            strip.setStyleSheet("background: transparent;")
            row = QHBoxLayout(strip)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(0)
            area = _WheelScroll()
            area.setWidget(strip)
            area.setWidgetResizable(True)
            area.setFrameShape(QScrollArea.NoFrame)
            area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            area.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            area.setStyleSheet("QScrollArea { background: transparent; } QScrollBar:horizontal { height: 3px; background: transparent; }"
                               " QScrollBar::handle:horizontal { background: rgba(128,128,128,0.55); border-radius: 1px; min-width: 20px; }"
                               " QScrollBar::add-line, QScrollBar::sub-line { width: 0px; }")
            self._row.addWidget(area, 1)
            self._more.setVisible(False)
        for folder in parts:
            name = place_name(str(folder))
            b = _Segment(str(folder), self)
            b.setText(shown_label(name))
            b.setCursor(Qt.PointingHandCursor)
            b.setToolTip(f"Go to {QDir.toNativeSeparators(str(folder))}")
            b.setProperty("last", folder == parts[-1])
            b.clicked.connect(lambda _=False, f=str(folder): self.go.emit(f))
            row.addWidget(b)
            pair = [b]
            if folder.is_dir():
                c = QToolButton()
                if self._make_icon:
                    c.setIcon(self._make_icon("crumb"))
                    c.setIconSize(QSize(14, 14))  # 10 was all but invisible
                else:
                    c.setText("›")
                c.setAutoRaise(True)
                c.setCursor(Qt.PointingHandCursor)
                c.setProperty("chevron", True)
                c.setToolTip(f"Folders in {name}")
                c.clicked.connect(lambda _=False, f=folder, c=c: self._list(f, c, turn=True))
                row.addWidget(c)
                pair.append(c)
            self._segments.append(pair)
        if self.overflow == "scroll":
            row.addStretch()
            # The last folder in view whenever the strip's length is known.
            bar = area.horizontalScrollBar()
            bar.rangeChanged.connect(lambda _lo, hi, bar=bar: bar.setValue(hi))
        else:
            self._row.addStretch()
        for text, tip, fn in (("history", "Places visited", self._show_visited), ("refresh", "Refresh (F5)", self.refresh.emit)):
            b = QToolButton()
            if self._make_icon:
                b.setIcon(self._make_icon(text))
            else:
                b.setText({"history": "⌄", "refresh": "⟳"}[text])
            b.setToolTip(tip)
            # Smaller than the crumbs: helpers, not places.
            b.setFixedSize(22, 20)
            b.setIconSize(QSize(12, 12))
            b.setProperty("helper", True)
            b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(fn)
            self._row.addWidget(b)
        self._fit()

    def set_icons(self, make) -> None:
        self._make_icon = make
        self._build()

    def _show_visited(self) -> None:
        m = QMenu(self)
        for path in self._visited:
            m.addAction(QDir.toNativeSeparators(path), lambda p=path: self.go.emit(p))
        from PySide6.QtCore import QPoint

        m.exec(self.mapToGlobal(QPoint(self.width() - m.sizeHint().width(), self.height())))

    def _fit(self) -> None:
        """Hides the first segments until the rest fit; « lists them."""
        if not self._segments or self._more is None or self.overflow == "scroll":
            return
        room = self.width() - 110
        widths = [sum(w.sizeHint().width() for w in pair) for pair in self._segments]
        shown = len(widths)
        while shown > 1 and sum(widths[len(widths) - shown:]) > room:
            shown -= 1
        first = len(widths) - shown
        for k, pair in enumerate(self._segments):
            for w in pair:
                w.setVisible(k >= first)
        self._more.setVisible(first > 0)

    def _show_hidden(self) -> None:
        m = QMenu(self)
        for pair in self._segments:
            seg = pair[0]
            if not seg.isVisible():
                m.addAction(seg.text(), lambda f=seg.folder: self.go.emit(f))
        m.exec(self._more.mapToGlobal(self._more.rect().bottomLeft()))

    def _list(self, folder: Path, anchor: QToolButton, turn: bool = False) -> None:
        if turn:
            # Turned down while its list is open.
            if self._make_icon:
                anchor.setIcon(self._make_icon("arrow down"))
            else:
                anchor.setText("⌄")
        menu = QMenu(self)
        try:
            subs = sorted((d for d in folder.iterdir() if d.is_dir()), key=lambda d: d.name.lower())
        except OSError:
            subs = []
        for d in subs[:200]:
            menu.addAction(d.name, lambda d=d: self.go.emit(str(d)))
        if not subs:
            menu.addAction("No folder").setEnabled(False)
        menu.exec(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        if turn:
            try:
                if self._make_icon:
                    anchor.setIcon(self._make_icon("crumb"))
                else:
                    anchor.setText("›")
            except RuntimeError:  # rebuilt while the list was open
                pass
