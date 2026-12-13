"""The status area under the columns: the item count and the last two operations; a row per running copy or move (progress, speed, pause, cancel); and a question bar for name clashes, confirmations, renames and new folders. With "ask in dialogs" set, questions open dialog boxes instead. The whole area can be detached into a window of its own.
"""

from __future__ import annotations

from pathlib import Path
from typing import Callable

from PySide6.QtCore import QPoint, QSize, Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from .i18n import t

SPEEDS = (("Fast", 1.0, "\U0001F40E"), ("Medium", 0.5, "\U0001F407"), ("Slow", 0.2, "\U0001F422"))  # a horse, a rabbit, a tortoise


def _button_style() -> str:
    """How the status line's buttons show: "icon", "text" or "both" (Settings: button_style)."""
    from . import theme as _theme

    return _theme.load_settings().get("button_style", "icon")


def folder_fit() -> tuple[str, int]:
    """How a long folder name fits on a copy's row, and in how many letters: One's own choice, else the theme's."""
    from . import theme as _theme

    st = _theme.load_settings()
    fit = st.get("folder_name_fit") or _theme.THEME_FOLDER_FIT.get(_theme.load_theme(), "middle")
    return fit, max(6, int(st.get("folder_name_length") or 22))


def fit_name(name: str, button=None) -> str:
    """`name` in the letters allowed: shortened in the middle (…) or at the end, in full, or a window of it that scrolls (the button's own clock moves it)."""
    fit, n = folder_fit()
    if fit == "full" or len(name) <= n:
        if button is not None and getattr(button, "_scroll", None):
            button._scroll.stop()
        return name
    if fit == "end":
        return name[:n - 1] + "…"
    if fit == "scroll" and button is not None:
        from PySide6.QtCore import QTimer

        if getattr(button, "_scroll", None) is None:
            button._scroll = QTimer(button)
            button._shift = 0

            def step(b=button):
                full = b.property("full_name") or ""
                f, m = folder_fit()
                if f != "scroll" or len(full) <= m:
                    b._scroll.stop()
                    return
                b._shift = (b._shift + 1) % (len(full) + 3)
                loop = full + "   " + full
                b.setText(loop[b._shift:b._shift + m])

            button._scroll.timeout.connect(step)
        if not button._scroll.isActive():
            button._scroll.start(220)
        loop = name + "   " + name
        return loop[button._shift:button._shift + n]
    half = (n - 1) // 2
    return name[:n - 1 - half] + "…" + name[-half:]


# How far in from the border the status line's words start (the count, a question).
STATUS_INSET = 8

class TransferRow(QWidget):
    """One copy or move: Name, progress, speed, Pause/Resume, Cancel."""

    # How a row names its work: "folders" (the file, and from which folder to which) or "short" (the file only); Layout sets it.
    detail = "folders"

    def __init__(self, transfer, title: str) -> None:
        super().__init__()
        self.transfer = transfer
        self._verb = title.split(" ", 1)[0]
        self.label = QLabel(title)
        self.label.setMinimumWidth(160)
        self.label.setTextFormat(Qt.PlainText)
        self._title = title
        from .progress import ProgressView

        self.bar = ProgressView()
        from . import theme as _theme

        self.bar.setVisible(bool(_theme.load_settings().get("progress_bar_shown", True)))
        self.speed = QToolButton()
        self.speed.setAutoRaise(True)
        self.speed.setPopupMode(QToolButton.InstantPopup)
        self.speed.setMenu(self._speed_menu())
        self._show_speed(1.0)
        # Where from and where to: Two buttons (a box with an arrow out, a box with an arrow in); a click opens the folder, the item chosen in it.
        self.from_button, self.to_button = QToolButton(), QToolButton()
        for b in (self.from_button, self.to_button):
            b.setAutoRaise(True)
            b.setCursor(Qt.PointingHandCursor)
        self.from_button.clicked.connect(lambda: self._go("from"))
        self.to_button.clicked.connect(lambda: self._go("to"))
        self.on_go = None  # set by the view: on_go(folder, item to choose or None)
        self.on_drop = None  # set by the view: on_drop(mime, folder, modifiers)
        for b in (self.from_button, self.to_button):
            b.setAcceptDrops(True)
            b.installEventFilter(self)
        self._describe(title.split(" ", 1)[1] if " " in title else "")
        self.pause = QToolButton()
        self.pause.setCheckable(True)
        self.pause.setAutoRaise(True)
        self.pause.setToolTip("Pause: This copy or move stops for now and goes on from where it was with Resume")
        self.pause.toggled.connect(self._pause)
        self.cancel = QToolButton()
        self.cancel.setAutoRaise(True)
        self.cancel.setToolTip("Cancel: This copy or move stops; what was done can then be reverted")
        self.cancel.clicked.connect(transfer.cancel)
        self._icons(None)
        # One line when there is room; the words and the bar above the controls when the window is narrow.
        from PySide6.QtWidgets import QGridLayout

        self._grid = QGridLayout(self)
        # In line with the count above it ("1 item"), not against the border.
        self._grid.setContentsMargins(STATUS_INSET, 0, 0, 0)
        self._grid.setHorizontalSpacing(6)
        self._grid.setVerticalSpacing(2)
        self._narrow = None
        self._arrange(False)

    def finish(self, text: str, on_close, on_revert=None) -> None:
        self._finished = True
        self.setVisible(True)
        """Done, but kept a while: What happened in the row's words, the cross now closing the row; with `on_revert`, a Revert button that puts everything back as it was before the copy or move."""
        if on_revert is not None:

            from .i18n import t as _t

            style = _button_style()
            self.revert = QToolButton()
            self.revert.setAutoRaise(style == "icon")
            self.revert.setText(_t("Revert"))
            if getattr(self, "_make", None) is not None:
                self.revert.setIcon(self._make("revert"))
            self.revert.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if style == "both" else (Qt.ToolButtonTextOnly if style == "text" else Qt.ToolButtonIconOnly))
            self.revert.setToolTip(_t("Revert: Everything back as it was before"))
            self.revert.setCursor(Qt.PointingHandCursor)
            self.revert.clicked.connect(on_revert)
            # In the speed control's place (hidden once the work is done).
            r, c, _rs, _cs = self._grid.getItemPosition(self._grid.indexOf(self.speed))
            self._grid.addWidget(self.revert, r, c)
        from .i18n import t as _t

        self.label.setText(_t(text) if text else f"{_t(self._verb)}: Done")
        names = [s.name for s in getattr(self.transfer, "sources", [])]
        self.label.setToolTip("\n".join([text] + names[:20] + (["..."] if len(names) > 20 else [])))
        self.from_button.setVisible(False)
        self.to_button.setVisible(False)
        self.bar.setVisible(False)
        self.speed.setVisible(False)
        self.pause.setVisible(False)
        try:
            self.cancel.clicked.disconnect()
        except (RuntimeError, TypeError):
            pass
        self.cancel.setToolTip("Close")
        self.cancel.clicked.connect(on_close)

    def _icons(self, make) -> None:
        """Pause, Resume and Cancel drawn from the window's icon set."""
        self._make = make or getattr(self, "_make", None)
        if self._make is None:
            # Not told the window's set yet: the plain set in the text's ink (icons, never words: a double bar for Pause, a cross for Cancel).
            from . import icons

            ink = icons.ink_for(self.palette())
            self._make = lambda name: icons.icon(name, ink)
        self.pause.setText("")
        self.cancel.setText("")
        self.pause.setIcon(self._make("resume" if self.pause.isChecked() else "pause"))
        self.cancel.setIcon(self._make("close"))
        self.speed.setIcon(self._make("speed"))
        self.from_button.setIcon(self._make("box out"))
        self.to_button.setIcon(self._make("box in"))
        if getattr(self, "revert", None) is not None:
            self.revert.setIcon(self._make("revert"))

    def _arrange(self, narrow: bool) -> None:
        if narrow == self._narrow:
            return
        self._narrow = narrow
        parts = (self.label, self.from_button, self.to_button, self.bar, self.speed, self.pause, self.cancel)
        for w in parts:
            self._grid.removeWidget(w)
        if narrow:
            for col, w in enumerate(parts[:3]):
                self._grid.addWidget(w, 0, col)
            self._grid.addWidget(self.bar, 1, 0, 1, 3)
            for col, w in enumerate(parts[4:], 3):
                self._grid.addWidget(w, 1, col)
            self._grid.setColumnStretch(0, 1)
            self._grid.setColumnStretch(3, 0)
        else:
            for col, w in enumerate(parts):
                self._grid.addWidget(w, 0, col)
            self._grid.setColumnStretch(0, 0)
            self._grid.setColumnStretch(3, 1)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._arrange(self.width() < 620)

    def _pause(self, on: bool) -> None:
        self.transfer.pause(on)
        self.pause.setToolTip("Resume" if on else "Pause")
        self._icons(None)

    def eventFilter(self, obj, event):
        """From and To take drops: The files go to that folder (a copy, or a move with Shift), as on a folder in the cascade."""
        from PySide6.QtCore import QEvent

        if obj in (self.from_button, self.to_button):
            if event.type() in (QEvent.DragEnter, QEvent.DragMove) and event.mimeData().hasUrls():
                event.acceptProposedAction()
                return True
            if event.type() == QEvent.Drop and self.on_drop is not None:
                from .operations import short_form

                t = self.transfer
                folder = short_form(t.sources[0].parent) if obj is self.from_button and t.sources else short_form(t.target)
                self.on_drop(event.mimeData(), str(folder), event.modifiers())
                event.acceptProposedAction()
                return True
        return super().eventFilter(obj, event)

    def paintEvent(self, event) -> None:
        """A calm backing of the window's colour under the row: Its words stay readable on a theme's picture (Panda's ink washes hid black text)."""
        from PySide6.QtGui import QColor, QPainter, QPalette

        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        c = QColor(self.palette().color(QPalette.Window))
        c.setAlpha(225)
        p.setPen(Qt.NoPen)
        p.setBrush(c)
        p.drawRoundedRect(self.rect().adjusted(2, 1, -2, -1), 5, 5)
        p.end()
        super().paintEvent(event)

    def _speed_menu(self):
        from PySide6.QtWidgets import QMenu, QSlider, QWidgetAction

        from .i18n import t as _t

        m = QMenu(self)
        for label, value, animal in SPEEDS:
            m.addAction(f"{animal}  {_t(label)}", lambda v=value: self._set_speed(v))
        m.addSeparator()
        slider = QSlider(Qt.Horizontal)
        slider.setRange(5, 100)
        slider.setValue(100)
        slider.setMinimumWidth(140)
        slider.valueChanged.connect(lambda v: self._set_speed(v / 100))
        holder = QWidgetAction(m)
        holder.setDefaultWidget(slider)
        m.addAction(holder)
        self._slider = slider
        return m

    def _set_speed(self, value: float) -> None:
        self.transfer.speed = value
        self._show_speed(value)

    def _show_speed(self, value: float) -> None:
        """The speed button: A speedometer, and the name of the speed (or its share) where words are shown."""
        from .i18n import t as _t

        name = next((_t(label) for label, v, _a in SPEEDS if abs(v - value) < 1e-6), f"{int(round(value * 100))} %")
        animal = next((a for _l, v, a in SPEEDS if abs(v - value) < 1e-6), "")
        style = _button_style()
        self.speed.setText(name if style != "icon" else "")
        self.speed.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if style == "both" else (Qt.ToolButtonTextOnly if style == "text" else Qt.ToolButtonIconOnly))
        self.speed.setToolTip(f"{_t('Speed')}: {animal} {name}\n{_t('Slower ones let others go first')}")
        if getattr(self, "_make", None) is not None:
            self.speed.setIcon(self._make("speed"))

    def _go(self, which: str) -> None:
        """From: The source folder, the item chosen (a moved one is no longer there: the folder alone). To: The target, the item chosen."""
        t = self.transfer
        sources = getattr(t, "sources", [])
        if not sources or self.on_go is None:
            return
        item = getattr(self, "_current", None) or sources[0].name
        if which == "from":
            folder = sources[0].parent
            pick = folder / item
            self.on_go(str(folder), str(pick) if pick.exists() else None)
        else:
            from .operations import short_form

            folder = Path(short_form(t.target))
            pick = folder / item
            self.on_go(str(folder), str(pick) if pick.exists() else None)

    def _describe(self, name: str) -> None:
        """The row's words: The verb and the file now in hand; where from and where to on the two buttons after it (icons, words or both, as the status line's buttons are set); full paths on hover."""
        from PySide6.QtCore import QDir

        from .i18n import t as _t
        from .operations import short_form

        t = self.transfer
        sources = getattr(t, "sources", [])
        src = Path(short_form(sources[0].parent)) if sources else None
        dst = Path(short_form(t.target)) if getattr(t, "target", None) is not None else None
        self._current = name or None
        self.label.setText(f"{_t(self._verb)} {name}" if name else _t(self._title))
        shown = self.detail == "folders" and src is not None and dst is not None
        style = _button_style()
        for b, folder, icon, word in ((self.from_button, src, "box out", "From"), (self.to_button, dst, "box in", "To")):
            b.setVisible(shown)
            if not shown:
                continue
            # The folder's own name always (it is what one needs to know, not a label), shortened in the middle when long; the icon beside it unless words only are chosen.
            b.setProperty("full_name", Path(str(folder)).name or str(folder))
            b.setText(fit_name(b.property("full_name"), b))
            b.setToolButtonStyle(Qt.ToolButtonTextOnly if style == "text" else Qt.ToolButtonTextBesideIcon)
            if getattr(self, "_make", None) is not None:
                b.setIcon(self._make(icon))
            b.setToolTip(f"{_t(word)}: {QDir.toNativeSeparators(str(folder))}")
        names = [s.name for s in sources]
        tip = [f"{_t('From')}: {QDir.toNativeSeparators(str(src))}", f"{_t('To')}: {QDir.toNativeSeparators(str(dst))}"] if src is not None else []
        if len(names) > 1:
            tip.append(", ".join(names[:12]) + (" ..." if len(names) > 12 else ""))
        self.label.setToolTip("\n".join(tip))

    def show_progress(self, done: int, total: int, name: str) -> None:
        self.bar.set_fraction(done / max(total, 1))
        self.bar.setToolTip(name)
        if name:
            self._describe(Path(name).name)


class _Grip(QWidget):
    """A thin handle above the transfer rows: Drag it up or down to show more or fewer rows at once; double-click it for a window of their own."""

    def __init__(self, area: StatusArea) -> None:
        super().__init__()
        self._area = area
        self.setFixedHeight(7)
        self.setCursor(Qt.SizeVerCursor)
        self.setToolTip("Drag for more or fewer rows; double-click for own window")
        self._start = None

    def paintEvent(self, event) -> None:
        from PySide6.QtGui import QColor, QPainter

        p = QPainter(self)
        c = QColor(128, 128, 128, 120)
        p.setPen(c)
        mid = self.height() // 2
        for dx in (-6, 0, 6):
            x = self.width() // 2 + dx
            p.drawLine(x - 2, mid, x + 2, mid)
        p.end()

    def mousePressEvent(self, event) -> None:
        self._start = (event.globalPosition().y(), self._area.rows_shown)

    def mouseMoveEvent(self, event) -> None:
        if self._start is None:
            return
        y0, rows = self._start
        # Upwards gives room (the rows sit under the grip).
        self._area.rows_shown = max(1, min(12, rows + int(round((y0 - event.globalPosition().y()) / 30))))
        self._area._fit_rows()

    def mouseReleaseEvent(self, event) -> None:
        self._start = None

    def mouseDoubleClickEvent(self, event) -> None:
        self._area.toggle_detached()


def _timing_of(self, key: str) -> int:
    from . import timing

    return timing.of(self, key)


class StatusArea(QWidget):
    _timing = _timing_of

    def showEvent(self, event) -> None:
        if not self.objectName():
            from PySide6.QtCore import Qt as _Qt

            self.setObjectName("statusArea")
            self.setAttribute(_Qt.WA_StyledBackground, True)
        super().showEvent(event)

    def __init__(self, ask_in_dialogs: Callable[[], bool] = lambda: False) -> None:
        super().__init__()
        from PySide6.QtCore import Qt as _Qt

        self.setObjectName("statusArea")  # the theme's backing finds it by name
        self.setAttribute(_Qt.WA_StyledBackground, True)
        self.setAttribute(Qt.WA_StyledBackground, True)  # a theme may give it a band
        self._dialogs = ask_in_dialogs
        self.counts = QLabel()
        self.counts.setObjectName("counts")  # its colour comes from the theme
        self.last = QLabel()
        self.last.setStyleSheet("color: gray;")
        self.before = QLabel()
        self.before.setStyleSheet("color: gray; font-size: 11px;")
        self.last_icon, self.before_icon = QLabel(), QLabel()
        self.last_icon.setVisible(False)
        self.before_icon.setVisible(False)
        self._said = ""
        self.messages: list[tuple[str, str]] = []
        for lab in (self.last, self.before):
            lab.setContextMenuPolicy(Qt.CustomContextMenu)
            lab.customContextMenuRequested.connect(lambda pos, l=lab: self._message_menu(l, pos))
        self.detach_btn = QToolButton()
        self.detach_btn.setText("⧉")
        self.detach_btn.setToolTip("Status line: In own window")
        self.detach_btn.setAutoRaise(True)
        self.detach_btn.clicked.connect(self.toggle_detached)
        self.detach_btn.installEventFilter(self)  # dragged out of the window: the status line becomes a window of its own
        self.close_btn = QToolButton()
        self.close_btn.setAutoRaise(True)
        from .i18n import t as _t

        self.close_btn.setToolTip(_t("Status line: Close (Pane > Status line > Shown brings it back)"))
        self.close_btn.clicked.connect(self.close_line)
        for b in (self.detach_btn, self.close_btn):  # hidden on hover-off keep their room: nothing shifts as they come and go
            pol = b.sizePolicy()
            pol.setRetainSizeWhenHidden(True)
            b.setSizePolicy(pol)
        self._hovered = False
        self.closed = False
        self.on_rows_grew = None  # set by the view: keeps the chosen item in sight
        self.private = False  # set by the view: a private window's close cancels (and so reverts) running work

        top = QHBoxLayout()
        top.setContentsMargins(0, 0, 0, 0)
        self.clip_btn = QToolButton()
        self.clip_btn.setText("📋")
        self.clip_btn.setToolTip("Clipboard: Earlier copies and cuts (Ctrl+Alt+`)")
        self.clip_btn.setAutoRaise(True)
        top.addWidget(self.clip_btn)
        top.addWidget(self.counts)
        # Other programs' windows, by their icons: a click (or a double click, as chosen) brings one up, as Alt+Tab does.
        self.strip = QWidget()
        self._strip_row = QHBoxLayout(self.strip)
        self._strip_row.setContentsMargins(8, 0, 0, 0)
        self._strip_row.setSpacing(1)
        top.addStretch()
        top.addWidget(self.strip)  # in the middle of the status line
        top.addStretch()
        from PySide6.QtCore import QTimer as _T

        self._strip_timer = _T(self, interval=3000)
        self._strip_timer.timeout.connect(self.fill_strip)
        self._strip_timer.start()
        _T.singleShot(500, self.fill_strip)
        msgs = QVBoxLayout()
        msgs.setSpacing(0)
        for icon_label, label in ((self.last_icon, self.last), (self.before_icon, self.before)):
            line = QHBoxLayout()
            line.setSpacing(4)
            line.addStretch()
            line.addWidget(icon_label)
            line.addWidget(label)
            msgs.addLayout(line)
        # The two message lines keep their height whether they hold text or not: the status line never grows or shrinks as messages come and go.
        from PySide6.QtGui import QFont, QFontMetrics

        small = QFont(self.font())
        small.setPixelSize(11)
        for icon, label, face in ((self.last_icon, self.last, self.font()), (self.before_icon, self.before, small)):
            label.setFixedHeight(QFontMetrics(face).height() + 1)
            icon.setFixedHeight(label.height())
            label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Fixed)
        top.addLayout(msgs)
        top.addWidget(self.detach_btn)
        top.addWidget(self.close_btn)
        self._top = top
        self.set_clipboard_side("right")
        self.show_buttons()

        # Running transfers, a few rows high; more scroll.
        self._rows_box = QWidget()
        self._rows = QVBoxLayout(self._rows_box)
        self._rows.setContentsMargins(0, 0, 0, 0)
        self._rows.setSpacing(2)
        self._scroll = QScrollArea()
        self._scroll.setWidget(self._rows_box)
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QScrollArea.NoFrame)
        self.rows_shown = 3
        self._grip = _Grip(self)
        self._grip.setVisible(False)
        self._fit_rows()
        self._scroll.setVisible(False)

        # The question bar.
        self._q = QWidget()
        q = QHBoxLayout(self._q)
        q.setContentsMargins(0, 2, 0, 2)
        self._q_text = QLabel()
        self._q_text.setContentsMargins(STATUS_INSET, 0, 0, 0)  # in line with the count above
        self._q_text.setTextFormat(Qt.RichText)
        self._q_text.setOpenExternalLinks(False)
        self._q_text.linkActivated.connect(lambda href: self.on_link and self.on_link(href))
        self.on_link = None  # set by the view: a folder path -> go there
        self._q_edit = QLineEdit()
        self._q_choice = QComboBox()
        self._q_all = QCheckBox("For all")
        self._q_ok = QPushButton("Alright")
        self._q_cancel = QPushButton("Cancel")
        for w in (self._q_text, self._q_edit, self._q_choice, self._q_all, self._q_ok, self._q_cancel):
            q.addWidget(w)
        q.setStretchFactor(self._q_edit, 1)
        q.addStretch()
        for b in (self._q_ok, self._q_cancel):
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        self._q.setVisible(False)
        self._q_ok.clicked.connect(lambda: self._answer(True))
        self._q_cancel.clicked.connect(lambda: self._answer(False))
        self._q_edit.returnPressed.connect(lambda: self._answer(True))
        self._q_edit.installEventFilter(self)
        self._on_answer = None
        self._waiting: list = []
        self._question = ""
        self._mode = "confirm"

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 2, 0, 0)
        layout.setSpacing(2)
        layout.addLayout(top)
        layout.addWidget(self._grip)
        layout.addWidget(self._scroll)
        layout.addWidget(self._q)
        self._window = None
        self._home = None
        # "always", "needed" (shows for a message, a copy or a question, and hides a few seconds after), or "never" (questions and copies only).
        self.mode = "always"
        from PySide6.QtCore import QTimer

        self._quiet = QTimer(self)
        self._quiet.setSingleShot(True)
        self._quiet.timeout.connect(self._update_shown)
        # Only as tall as what it shows; the columns get the rest.
        self.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Maximum)

    def shimmer(self) -> None:
        """Something was just copied or cut: A light over the clipboard button (a sweep, a glow or glitter, as Settings: clipboard_effect says, or the theme's own), drawn on a layer above it, so the button and its icon never move."""

        from PySide6.QtCore import QPointF, QRectF, QVariantAnimation
        from PySide6.QtGui import QColor, QLinearGradient, QPainter, QRadialGradient

        from . import theme as _theme

        btn = getattr(self, "clip_btn", None)
        if btn is None:
            return
        effect = _theme.load_settings().get("clipboard_effect", "theme")
        if effect == "theme":
            effect = {"Glass": "glitter", "Iceberg": "glitter", "Ruby": "glitter", "Neon": "glow", "Peacock": "glow",
                      "Retro Light": "none", "Retro Dark": "none"}.get(_theme.load_theme(), "shimmer")  # Retro: a plain clipboard
        if effect == "none":
            return
        layer = getattr(btn, "_shine", None)
        if layer is None:
            class _Shine(QWidget):
                value = 0.0
                kind = "shimmer"

                def paintEvent(self, _e):
                    v = self.value
                    a = 1.0 - abs(v * 2 - 1.0)
                    p = QPainter(self)
                    p.setRenderHint(QPainter.Antialiasing)
                    r = self.rect()
                    if self.kind == "glow":
                        g = QRadialGradient(QPointF(r.center()), r.width() * 0.7)
                        g.setColorAt(0, QColor(255, 215, 110, int(170 * a)))
                        g.setColorAt(1, QColor(255, 215, 110, 0))
                        p.setPen(Qt.NoPen)
                        p.setBrush(g)
                        p.drawRoundedRect(r, 5, 5)
                    elif self.kind == "glitter":
                        from .progress_themes import sparkles

                        sparkles(p, QRectF(r), v * 2.0, count=10, size=0.7)
                    else:
                        g = QLinearGradient(QPointF(0, 0), QPointF(r.width(), r.height()))
                        pos = max(0.01, min(0.99, v))
                        g.setColorAt(0, QColor(255, 210, 90, 0))
                        g.setColorAt(max(0.0, pos - 0.2), QColor(255, 210, 90, 0))
                        g.setColorAt(pos, QColor(255, 215, 110, int(215 * a)))
                        g.setColorAt(min(1.0, pos + 0.2), QColor(255, 210, 90, 0))
                        g.setColorAt(1, QColor(255, 210, 90, 0))
                        p.setPen(Qt.NoPen)
                        p.setBrush(g)
                        p.drawRoundedRect(r, 5, 5)
                    p.end()

            layer = _Shine(btn)
            layer.setAttribute(Qt.WA_TransparentForMouseEvents)
            btn._shine = layer
        layer.kind = effect
        layer.setGeometry(btn.rect())
        layer.show()
        layer.raise_()
        anim = QVariantAnimation(self)
        anim.setStartValue(0.0)
        anim.setEndValue(1.0)
        anim.setDuration(900 if effect == "shimmer" else 1200)

        def step(v):
            layer.value = v
            layer.update()

        anim.valueChanged.connect(step)
        anim.finished.connect(layer.hide)
        anim.start(QVariantAnimation.DeleteWhenStopped)

    def set_clipboard_side(self, side: str) -> None:
        """The clipboard button apart from the counts: At the right end (by the pane button) or at the left, before the counts."""
        top = self._top
        top.removeWidget(self.clip_btn)
        if side == "left":
            top.insertWidget(0, self.clip_btn)
        else:
            top.insertWidget(top.indexOf(self.detach_btn), self.clip_btn)

    def set_icons(self, make) -> None:
        """Icons from the window's set: make(name) -> QIcon."""
        self._make_icon = make
        if self.isAncestorOf(self.clip_btn):  # its own (the tab bar's has its own ink)
            self.clip_btn.setText("")
            self.clip_btn.setIcon(make("clipboard"))
            self.clip_btn.setIconSize(QSize(18, 18))
        self.detach_btn.setText("")
        self.detach_btn.setIcon(make("detach"))
        self.close_btn.setText("")
        self.close_btn.setIcon(make("close"))


    # A message's first word -> the icon shown in its place.
    VERB_ICONS = {"Delete": "delete", "Erase": "delete forever", "Copy": "copy", "Copied": "copy", "Cut": "cut", "Paste": "paste",
                  "Move": "move", "Moved": "move", "Rename": "rename", "Search": "search", "Refresh": "refresh",
                  "Undo": "undo", "Redo": "redo", "New": "folder"}

    def _show(self, icon_label, label, text: str) -> None:
        verb, _, rest = text.partition(" ")
        name = self.VERB_ICONS.get(verb)
        make = getattr(self, "_make_icon", None)
        if name and make and rest and not text.startswith("New folder:"):
            icon_label.setPixmap(make(name).pixmap(14, 14))
            icon_label.setToolTip(t(verb))
            icon_label.setVisible(True)
            label.setText(t(rest))
        else:
            icon_label.setVisible(False)
            label.setText(t(text))
        label.setToolTip(t(text))

    strip_mode = "off"  # click, double or off (off for now: TODO.md)

    def fill_strip(self) -> None:
        busy = self._rows.count() > 0  # copies and moves take the room
        if not self.isVisible() or self.strip_mode == "off" or busy:
            self.strip.setVisible(self.strip_mode != "off" and not busy)
            return
        self.strip.setVisible(True)
        from .sidebar import _top_windows, switch_to_window, window_icon, window_program

        wins = _top_windows()[:40]
        key = [h for h, _t in wins]
        if key == getattr(self, "_strip_key", None):
            return
        self._strip_key = key
        while self._strip_row.count():
            w = self._strip_row.takeAt(0).widget()
            if w is not None:
                w.deleteLater()
        # One icon per program; a program with several windows lists them.
        groups: dict = {}
        for hwnd, title in wins:
            groups.setdefault(window_program(hwnd), []).append((hwnd, title))
        from PySide6.QtWidgets import QMenu

        def act(b, items):
            def go():
                if len(items) == 1:
                    switch_to_window(items[0][0])
                    return
                m = QMenu(b)
                for h, title in items:
                    m.addAction(b.icon(), title if len(title) <= 70 else title[:67] + "...", lambda h=h: switch_to_window(h))
                m.exec(b.mapToGlobal(b.rect().topLeft()) - QPoint(0, m.sizeHint().height()))
            return go

        shown, spill = list(groups.items())[:12], list(groups.items())[12:]
        for prog, items in shown:
            icon = window_icon(items[0][0])
            if icon is None:
                continue
            b = QToolButton()
            b.setAutoRaise(True)
            b.setIcon(icon)
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(26 if len(items) > 1 else 22, 20)
            if len(items) > 1:
                b.setText(str(len(items)))
                b.setToolButtonStyle(Qt.ToolButtonIconOnly)
            tip = "\n".join(t for _h, t in items[:8]) + (f"\n... {len(items) - 8} more" if len(items) > 8 else "")
            b.setToolTip(tip)
            go = act(b, items)
            if self.strip_mode == "double":
                b.mouseDoubleClickEvent = lambda e, g=go: g()
            else:
                b.clicked.connect(lambda _=False, g=go: g())
            self._strip_row.addWidget(b)
        if spill:
            more = QToolButton()
            more.setAutoRaise(True)
            more.setText("\u00bb")
            more.setToolTip("More windows")
            more.clicked.connect(act(more, [w for _p, its in spill for w in its]))
            self._strip_row.addWidget(more)

    def say(self, text: str) -> None:
        """The newest message on top, the one before it below; a known verb (Delete, Copy, Move, ...) shows as its icon, to save room."""
        if not text:
            return
        if getattr(self, "private", False):
            # A private window leaves no history: No last operation, none before it, nothing in the message log.
            return
        if self._said:
            self._show(self.before_icon, self.before, self._said)
        self._said = text
        self._show(self.last_icon, self.last, text)
        import time

        self.messages.append((time.strftime("%H:%M:%S"), text))
        del self.messages[:-500]
        if self.mode == "needed":
            self.setVisible(True)
            self._quiet.start(self._timing("message_stay_ms"))

    def _message_menu(self, label, pos) -> None:
        from PySide6.QtGui import QGuiApplication
        from PySide6.QtWidgets import QMenu

        m = QMenu(self)
        m.addAction("Copying message", lambda: QGuiApplication.clipboard().setText(label.toolTip() or label.text()))
        m.addAction("Message history...", self._history_window)
        m.addAction("Clearing", self._clear_messages)
        m.exec(label.mapToGlobal(pos))

    def _clear_messages(self) -> None:
        self._said = ""
        self.messages.clear()
        for icon_label, label in ((self.last_icon, self.last), (self.before_icon, self.before)):
            icon_label.setVisible(False)
            label.setText("")

    def _history_window(self) -> None:
        from PySide6.QtWidgets import QListWidget

        dlg = QDialog(self.window())
        dlg.setWindowTitle("Message history")
        dlg.resize(520, 360)
        lst = QListWidget()
        for when, text in reversed(self.messages):
            lst.addItem(f"{when}   {text}")
        QVBoxLayout(dlg).addWidget(lst)
        dlg.show()

    def set_mode(self, mode: str) -> None:
        self.mode = mode
        self._update_shown()

    def _busy(self) -> bool:
        return self._rows.count() > 0 or self._q.isVisibleTo(self)

    def close_line(self) -> None:
        """Close: The status line hides, its copies and moves going on (Pane > Status line > Shown brings it back). A private window keeps nothing, so there the running work is cancelled, and so put back as it was."""
        if self.private or getattr(self.window(), "private", False):
            for k in range(self._rows.count()):
                row = self._rows.itemAt(k).widget()
                if row is not None and hasattr(row, "transfer"):
                    try:
                        row.transfer.cancel()
                    except Exception:  # noqa: BLE001 - finished meanwhile
                        pass
        self.closed = True
        if self._window is not None:
            self.toggle_detached()
        self.setVisible(False)

    def hide_line(self) -> None:
        """Hidden for room (View > Status line): its copies and moves go on."""
        self.closed = True
        self.setVisible(False)

    def reopen(self) -> None:
        self.closed = False
        self._update_shown()

    def show_buttons(self) -> None:
        """Its own buttons (own window, close): always, only while the pointer is over the line (the default), or never (Settings: status_buttons)."""
        from . import theme as _theme

        how = _theme.load_settings().get("status_buttons", "hover")
        on = how == "always" or (how == "hover" and self._hovered)
        for b in (self.detach_btn, self.close_btn):
            b.setVisible(on)

    def enterEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._hovered = True
        self.show_buttons()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:  # noqa: N802 - Qt override
        self._hovered = False
        self.show_buttons()
        super().leaveEvent(event)

    def eventFilter(self, obj, event):
        """Escape in the question's field cancels it; the detach button dragged out of the window, as a section of Place is, makes the status line a window of its own where the button was let go. (Two filters of this name, the second hid the first.)"""
        from PySide6.QtCore import QEvent

        if obj is getattr(self, "_q_edit", None) and event.type() == QEvent.KeyPress and event.key() == Qt.Key_Escape:
            self._answer(False)
            return True

        if obj is getattr(self, "detach_btn", None):
            if event.type() == QEvent.MouseButtonPress:
                self._drag_from = event.globalPosition().toPoint()
            elif event.type() == QEvent.MouseMove and getattr(self, "_drag_from", None) is not None:
                if (event.globalPosition().toPoint() - self._drag_from).manhattanLength() > 24 and self._window is None:
                    self._drag_from = None
                    self.toggle_detached()
                    if self._window is not None:
                        self._window.move(event.globalPosition().toPoint() - self._window.rect().center())
                    return True
            elif event.type() == QEvent.MouseButtonRelease:
                self._drag_from = None
        return super().eventFilter(obj, event)

    def _update_shown(self) -> None:
        if self._window is not None:
            return
        if getattr(self, "closed", False):
            # Closed: Copies go on unseen; a question (a name taken) still brings the line back until it is answered.
            self.setVisible(self._q.isVisibleTo(self))
            return
        if self.mode == "always":
            self.setVisible(True)
        elif self.mode == "needed":
            self.setVisible(self._busy() or self._quiet.isActive())
        elif self.mode == "questions":
            self.setVisible(self._q.isVisibleTo(self))  # progress hidden: items just appear; a question still shows
        else:
            self.setVisible(self._busy())


    def _fit_rows(self) -> None:
        """Up to `rows_shown` rows show (the grip changes it); more scroll.
        In a window of its own the rows take all the room there is."""
        n = self._rows.count()
        # Rows may be one line or two (narrow windows): their real heights.
        heights = [self._rows.itemAt(k).widget().sizeHint().height() + self._rows.spacing() for k in range(n)
                   if self._rows.itemAt(k).widget() is not None]
        if getattr(self, "_window", None) is not None:
            self._scroll.setMinimumHeight(sum(heights[:2]))
            self._scroll.setMaximumHeight(16777215)
        else:
            self._scroll.setFixedHeight(sum(heights[: self.rows_shown]))
        self._scroll.setVisible(n > 0)
        if hasattr(self, "_grip"):
            self._grip.setVisible(n > 0 and getattr(self, "_window", None) is None)

    def _operation_kind(self) -> str | None:
        """What the running copies and moves show on the clipboard: a down arrow for work coming in, an up arrow for work going out, a cross for a delete (rill/opmark.py)."""
        rows = [self._rows.itemAt(k).widget() for k in range(self._rows.count())]
        rows = [r for r in rows if r is not None]
        if not rows:
            import time

            flash = getattr(self, "_flash", None)
            return flash[0] if flash and time.monotonic() < flash[1] else None
        kinds = [getattr(r.transfer, "kind", None) for r in rows]
        if "delete" in kinds:
            return "delete"
        if "up" in kinds or "move" in kinds or any(getattr(r.transfer, "move", False) for r in rows):
            return "up"
        return "down"

    def flash_mark(self, kind: str, seconds: float = 1.4) -> None:
        """The clipboard shows `kind` for a moment (a delete has no row of its own to show it while it lasts)."""
        import time

        self._flash = (kind, time.monotonic() + seconds)
        self._operation_start()

    def _operation_tick(self) -> None:
        layer = getattr(self.clip_btn, "_ops", None)
        kind = self._operation_kind()
        if layer is None or kind is None:
            self._ops_clock.stop()
            if layer is not None:
                layer.hide()
            return
        layer.kind = kind
        layer.phase = (layer.phase + 0.1) % 1.0
        layer.update()

    def _operation_start(self) -> None:
        """While copies or moves run, an arrow travels over the clipboard button; the clock runs only then (nothing at rest)."""
        from PySide6.QtCore import QRectF, QTimer as _T
        from PySide6.QtGui import QPainter

        from . import opmark

        btn = getattr(self, "clip_btn", None)
        if btn is None:
            return
        layer = getattr(btn, "_ops", None)
        if layer is None:
            class _Ops(QWidget):
                kind = "down"
                phase = 0.0

                def paintEvent(self, _e):
                    p = QPainter(self)
                    opmark.draw(p, QRectF(self.rect()), self.kind, self.phase, self.palette().text().color(), corner=True)
                    p.end()

            layer = _Ops(btn)
            layer.setAttribute(Qt.WA_TransparentForMouseEvents)
            btn._ops = layer
            self._ops_clock = _T(self, interval=120)
            self._ops_clock.timeout.connect(self._operation_tick)
        layer.setGeometry(btn.rect())
        layer.show()
        layer.raise_()
        if not self._ops_clock.isActive():
            self._ops_clock.start()

    def _busy_shimmer(self) -> None:
        """While a copy or move runs, the clipboard shimmers now and then."""
        if self._rows.count() > 0:
            self.shimmer()
        else:
            self._shimmer_clock.stop()

    def add_transfer(self, transfer, title: str) -> TransferRow:
        return self.add_row(TransferRow(transfer, title))

    def add_row(self, row):
        """A row of work in the line: a copy or move (add_transfer), or the row of a transfer made by another part of the program. The row has `transfer` (its kind and counts), `bar` and `_icons`."""
        from PySide6.QtCore import QTimer as _T

        if not hasattr(self, "_shimmer_clock"):
            self._shimmer_clock = _T(self, interval=2000)
            self._shimmer_clock.timeout.connect(self._busy_shimmer)
        if not self._shimmer_clock.isActive():
            self._shimmer_clock.start()
            self.shimmer()
        self._operation_start()
        if getattr(self, "_make_icon", None):
            row._icons(self._make_icon)
        self._rows.addWidget(row)
        from . import theme as _theme

        if _theme.load_settings().get("row_appear", "fade") == "fade":
            from PySide6.QtCore import QPropertyAnimation
            from PySide6.QtWidgets import QGraphicsOpacityEffect

            effect = QGraphicsOpacityEffect(row)
            row.setGraphicsEffect(effect)
            anim = QPropertyAnimation(effect, b"opacity", row)
            anim.setDuration(self._timing("row_fade_ms") or 1)
            anim.setStartValue(0.0)
            anim.setEndValue(1.0)
            anim.finished.connect(lambda r=row: r.setGraphicsEffect(None))
            anim.start()
            row._appear = anim
        if self.on_rows_grew is not None:
            from PySide6.QtCore import QTimer as _T

            _T.singleShot(50, self.on_rows_grew)  # the chosen item kept in view above the rows
        row.bar.fraction_changed = self._club_update
        self._club_update()
        self._fit_rows()
        self._update_shown()
        return row

    def _club_update(self) -> None:
        """Settings: transfer_club. With two or more at work, one row sums them up (2 copies, 1 move, one bar for all); a click on it shows or hides the separate rows."""
        from . import theme as _theme
        from .i18n import t as _t
        from .progress import ProgressView

        rows = [self._rows.itemAt(k).widget() for k in range(self._rows.count())]
        rows = [r for r in rows if isinstance(r, TransferRow) and not getattr(r, "_finished", False)]
        on = bool(_theme.load_settings().get("transfer_club", False)) and len(rows) >= 2
        club = getattr(self, "_club", None)
        if not on:
            if club is not None:
                club.setVisible(False)
                for r in rows:
                    r.setVisible(True)
            return
        if club is None:
            club = QPushButton()
            club.setFlat(True)
            club.setStyleSheet("QPushButton { text-align: left; padding-left: %dpx; }" % STATUS_INSET)
            club.bar = ProgressView()
            from PySide6.QtWidgets import QHBoxLayout as _H

            box = QWidget()
            lay = _H(box)
            lay.setContentsMargins(0, 0, 0, 0)
            lay.setSpacing(6)
            lay.addWidget(club)
            lay.addWidget(club.bar, 1)
            self._rows.insertWidget(0, box)
            club.holder = box
            self._club_open = False
            club.clicked.connect(lambda: (setattr(self, "_club_open", not self._club_open), self._club_update()))
            self._club = club
        moves = sum(1 for r in rows if getattr(r.transfer, "move", False))
        copies = len(rows) - moves
        parts = ([f"{copies} " + _t("copy" if copies == 1 else "copies")] if copies else []) + ([f"{moves} " + _t("move" if moves == 1 else "moves")] if moves else [])
        done = sum(getattr(r.transfer, "_done", 0) for r in rows)
        total = sum(max(1, getattr(r.transfer, "_total", 1)) for r in rows)
        club.setText(("▾ " if self._club_open else "▸ ") + _t(f"{len(rows)} at work") + ": " + ", ".join(parts))
        club.bar.set_fraction(done / max(1, total))
        club.holder.setVisible(True)
        for r in rows:
            r.setVisible(self._club_open)

    def remove_transfer(self, row: TransferRow) -> None:
        self._rows.removeWidget(row)
        row.deleteLater()  # not detached first: a detached widget is a stray window until deleted
        self._fit_rows()
        self._update_shown()


    def _more(self) -> str:
        """Where the shown question stands, when others wait behind it: "(1 of 3)"."""
        n = len(self._waiting)
        return f"   (1 of {n + 1})" if n else ""

    @staticmethod
    def _with_all(choices) -> list:
        """Each choice for this item, then each for all of them: Replace, Skip, Keep both, ..., Replace all, Skip all, Keep both for all."""
        mine = [(label, (key, False)) for label, key in choices]
        every = [(f"{label} all" if " " not in label else f"{label} for all", (key, True)) for label, key in choices]
        return mine + every

    def ask(self, text: str, on_answer, *, choices=None, edit: str | None = None, for_all: bool = False, ok: str = "Alright", tip: str = "", rich: bool = False,
            ok_icon: str = "check", extra=None, cancel_default: bool = False) -> None:
        """Asks in the bar (or a dialog); on_answer(value, for_all) gets the typed text, the chosen key, or True; None when cancelled. With `for_all`, the list itself offers each choice for all (no box to tick)."""
        if choices and for_all:
            choices = self._with_all(choices)
        # In the language in use (the code asks in English).
        text, ok = t(text), t(ok)
        # A name may hold & < > (a file "a&b.txt", a property's value): The text is plain unless the caller made it rich (a link in it); the bar shows it escaped, a dialog as plain text.
        if rich:
            from PySide6.QtGui import QTextDocumentFragment

            plain = QTextDocumentFragment.fromHtml(text).toPlainText()
        else:
            from html import escape as _esc

            plain, text = text, _esc(text, quote=False)
        if choices:
            choices = [(t(c[0]),) + tuple(c[1:]) for c in choices]
        if self._dialogs():
            if edit is not None:
                value, accepted = QInputDialog.getText(self, ok, plain, text=edit)
                on_answer(value if accepted else None, False)
            elif choices:
                labels = [c[0] for c in choices]
                value, accepted = QInputDialog.getItem(self, ok, plain, labels, 0, False)
                picked = dict(choices)[value] if accepted else None
                if isinstance(picked, tuple):
                    on_answer(picked[0], picked[1])
                else:
                    on_answer(picked, False)
            else:
                box = QMessageBox(QMessageBox.Question, ok, plain, QMessageBox.Ok | QMessageBox.Cancel, self)
                if cancel_default:
                    box.setDefaultButton(QMessageBox.Cancel)
                box.setTextFormat(Qt.PlainText)
                b = box.exec()
                on_answer(True if b == QMessageBox.Ok else None, False)
            return
        if self._on_answer is not None:
            # Kept as asked (the "for all" choices are added again when shown).
            self._waiting.append((text, on_answer, [c for c in choices if not isinstance(c[1], tuple)] if choices else choices, edit, for_all, ok, tip))
            self._q_text.setText(self._question + self._more())
            return
        self._question = text
        self._q_text.setText(text + self._more())
        # The main button's icon (a tick, or the cross for Close), and any further buttons (label, key, icon): each answers with its key.
        self._ok_icon = ok_icon
        for b in getattr(self, "_q_extras", []):
            b.deleteLater()  # not detached first: a detached widget is a stray window until deleted
        self._q_extras = []
        for label, key, icon_name in extra or []:
            b = QPushButton(t(label))
            b._icon_name = b._word = None
            b._icon_name, b._word = icon_name, t(label)
            b.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
            b.clicked.connect(lambda _c=False, k=key: self._answer_with(k))
            self._q.layout().insertWidget(self._q.layout().indexOf(self._q_cancel), b)
            self._q_extras.append(b)
        from . import sounds
        from . import theme as _th

        if _th.load_settings().get("sounds"):
            sounds.play("ask")
        # The whole of what was shortened (a long name, the folder's path).
        self._q_text.setToolTip(tip)
        self._mode = "edit" if edit is not None else ("choice" if choices else "confirm")
        self._q_edit.setVisible(edit is not None)
        if edit is not None:
            self._q_edit.setText(edit)
            self._q_edit.setFocus()
            dot = edit.rfind(".")
            self._q_edit.setSelection(0, dot if dot > 0 else len(edit))
        self._q_choice.setVisible(bool(choices))
        self._q_choice.clear()
        # Each choice with an icon too (Settings: button_style: icon, text or both); its words always in the tooltip.
        make = getattr(self, "_make_icon", None)
        style = self.button_style if make is not None else "text"
        has_all = any(isinstance(c[1], tuple) and len(c[1]) > 1 and c[1][1] for c in choices or [])
        for label, key in choices or []:
            name = self.CHOICE_ICONS.get(key[0] if isinstance(key, tuple) and key else (key if isinstance(key, str) else ""))
            if name and style in ("icon", "both"):
                # A choice for all: Its own icon, then the mark for all beside it.
                every = isinstance(key, tuple) and len(key) > 1 and key[1]
                icon = self._pair_icon(make(name), make("all") if every else None) if has_all else make(name)
                self._q_choice.addItem(icon, label, key)
            else:
                self._q_choice.addItem(label, key)
            self._q_choice.setItemData(self._q_choice.count() - 1, label, Qt.ToolTipRole)
        # One width for the list, its longest choice's: It does not change size from one question to the next, nor push the buttons.
        if choices:
            fm = self._q_choice.fontMetrics()
            words = max(fm.horizontalAdvance(str(c[0])) for c in choices)
            self._q_choice.setIconSize(QSize(44, 20) if has_all else QSize(20, 20))
            self._q_choice.setFixedWidth(words + ((84 if has_all else 58) if style != "text" else 38))
        # The list, Alright and Cancel one height, so they read as one row.
        for w in (self._q_choice, self._q_ok, self._q_cancel, self._q_edit):
            w.setFixedHeight(26)
        self._q_all.setVisible(False)
        self._q_all.setChecked(False)
        self._style_buttons(ok)
        self._on_answer = on_answer
        self._q.setVisible(True)
        self._q_ok.setDefault(not cancel_default)
        self._q_cancel.setDefault(cancel_default)
        if cancel_default:  # a question about rights: Enter cancels
            self._q_cancel.setFocus()
        self._update_shown()

    button_style = "icon"  # icon, text or both (Settings: button_style)
    # The icon for a choice, by its key (a name clash; closing a window).
    CHOICE_ICONS = {"replace": "replace", "skip": "skip", "both": "copy", "newer": "newer", "larger": "size",
                    "close": "close", "always": "close"}

    button_colors = "colorful"  # colorful (a green tick, a red cross) or theme (Settings: button_colors)

    def _tinted(self, icon, hue: str):
        """The theme's icon in a green or a red that reads on the theme: a deeper one on a light window, a lighter one on a dark one."""
        from PySide6.QtGui import QColor, QIcon, QPainter, QPalette

        dark = self.palette().color(QPalette.Window).lightness() < 110
        color = QColor({("green", False): "#2f8f52", ("green", True): "#62d08e",
                        ("red", False): "#c4423a", ("red", True): "#ff7a6e"}[(hue, dark)])
        pix = icon.pixmap(24, 24)
        p = QPainter(pix)
        p.setCompositionMode(QPainter.CompositionMode_SourceIn)  # the shape kept, its colour changed
        p.fillRect(pix.rect(), color)
        p.end()
        return QIcon(pix)

    @staticmethod
    def _pair_icon(first, second):
        """Two icons side by side in one (a choice and the mark for all);
        a single one keeps the same width, so the words line up."""
        from PySide6.QtGui import QIcon, QPainter, QPixmap

        pix = QPixmap(44, 20)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.drawPixmap(0, 0, first.pixmap(20, 20))
        if second is not None:
            p.drawPixmap(23, 0, second.pixmap(20, 20))
        p.end()
        return QIcon(pix)

    def _style_buttons(self, ok: str) -> None:
        """Alright and Cancel as icons (a tick, a cross), as words, or both;
        the word is always in the tooltip."""
        make = getattr(self, "_make_icon", None)
        extras = [(b, b._word, b._icon_name) for b in getattr(self, "_q_extras", [])]
        ok_name = getattr(self, "_ok_icon", "check")
        # Cancel is a cross, unless the answer itself is Close (a cross): then a return arrow (the window stays).
        for b, word, name in [(self._q_ok, ok, ok_name), *extras, (self._q_cancel, "Cancel", "back" if ok_name == "close" else "close")]:
            b.setToolTip(word)
            icon_too = self.button_style in ("icon", "both") and make is not None
            icon = make(name) if icon_too else __import__("PySide6.QtGui", fromlist=["QIcon"]).QIcon()
            if icon_too and self.button_colors == "colorful":
                icon = self._tinted(icon, "red" if b is self._q_cancel else "green")
            b.setIcon(icon)
            b.setText("" if icon_too and self.button_style == "icon" else word)
            # Icons alone: One square size for both, whatever the question.
            if icon_too and self.button_style == "icon":
                b.setFixedSize(34, 26)
            else:
                b.setMinimumSize(0, 0)
                b.setMaximumSize(16777215, 16777215)

    def _answer_with(self, key) -> None:
        """A further button: Its key is the answer."""
        cb = self._on_answer
        self._on_answer = lambda value, _all, cb=cb, key=key: cb(key, False) if (value is not None and cb) else (cb and cb(None, False))
        self._answer(True)

    def _answer(self, accepted: bool) -> None:
        cb, self._on_answer = self._on_answer, None
        self._q.setVisible(False)
        self._update_shown()
        if self._waiting:
            from PySide6.QtCore import QTimer

            text, on_answer, choices, edit, for_all, ok, tip = self._waiting.pop(0)
            # Kept already escaped (or rich): Not escaped a second time.
            QTimer.singleShot(0, lambda: self.ask(text, on_answer, choices=choices, edit=edit, for_all=for_all, ok=ok, tip=tip, rich=True))
        if cb is None:
            return
        if not accepted:
            cb(None, False)
        elif self._mode == "edit":
            cb(self._q_edit.text(), False)
        elif self._mode == "choice":
            picked = self._q_choice.currentData()
            if isinstance(picked, tuple):
                cb(picked[0], picked[1])
            else:
                cb(picked, False)
        else:
            cb(True, False)


    def toggle_detached(self, headless: bool = False) -> None:
        """The status line out into a window of its own (with a title bar, or without one), and back. Seamless: The window opens where the line was, at its size, and grows to its own; going back, it shrinks onto the line's place before it rejoins the window."""
        from PySide6.QtCore import QEasingCurve, QPropertyAnimation, QRect

        if self._window is None:
            parent = self.parentWidget()
            self._home = (parent, parent.layout().indexOf(self))
            start = QRect(self.mapToGlobal(self.rect().topLeft()), self.size())
            self._home_rect = start
            self._window = QDialog(self.window())
            if headless:
                self._window.setWindowFlags(self._window.windowFlags() | Qt.FramelessWindowHint)
            self._window.setWindowTitle("Status")
            lay = QVBoxLayout(self._window)
            lay.setContentsMargins(4, 4, 4, 4)
            lay.addWidget(self)
            self._window.finished.connect(lambda _r: self.toggle_detached() if self._window else None)
            self._window.setGeometry(start)
            self._window.show()
            end = QRect(start.x(), start.y() - 140, max(560, start.width() // 2), start.height() + 140)
            screen = self._window.screen().availableGeometry() if self._window.screen() else None
            if screen is not None and not screen.contains(end):
                end.moveTop(max(screen.top(), min(end.top(), screen.bottom() - end.height())))
            self._grow = QPropertyAnimation(self._window, b"geometry", self._window)
            self._grow.setDuration(self._timing("window_grow_ms") or 1)
            self._grow.setStartValue(start)
            self._grow.setEndValue(end)
            self._grow.setEasingCurve(QEasingCurve.OutCubic)
            self._grow.start()
            self._fit_rows()
        else:
            w, self._window = self._window, None
            parent, index = self._home
            target = getattr(self, "_home_rect", None)

            def rejoin():
                parent.layout().insertWidget(index, self)
                w.hide()
                w.deleteLater()
                self._fit_rows()

            if target is None or not w.isVisible():
                rejoin()
                return
            self._shrink = QPropertyAnimation(w, b"geometry", w)
            self._shrink.setDuration(self._timing("window_grow_ms") or 1)
            self._shrink.setStartValue(w.geometry())
            self._shrink.setEndValue(target)
            self._shrink.setEasingCurve(QEasingCurve.InCubic)
            self._shrink.finished.connect(rejoin)
            self._shrink.start()
