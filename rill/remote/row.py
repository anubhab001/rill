"""One remote transfer as a row of the status line: the server's mark, what is moving, a bar, how far and how fast, Cancel, and how many wait behind it. It stands in the line beside the rows of copies and moves, so all work of a window is read in one place."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QHBoxLayout, QLabel, QToolButton, QWidget

from ..i18n import t, tid
from ..progress import ProgressView
from . import marks


class RemoteTransfer:
    """What the status line asks of a row's `transfer`: the kind of operation (the arrow over the clipboard) and the counts."""

    move = False

    def __init__(self, kind: str) -> None:
        self.kind = kind  # "up", "down", "move" or "delete"
        self._done, self._total = 0, 1


class RemoteRow(QWidget):
    def __init__(self, label: str, kind: str, number: int | None, on_cancel) -> None:
        super().__init__()
        self.transfer = RemoteTransfer(kind)
        self._finished = False
        self.mark = QLabel()
        self.mark.setPixmap(marks.icon(num=number, arrow=None).pixmap(40, 20))
        self.label = QLabel(label)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setMinimumWidth(120)
        self.bar = ProgressView()
        self.info = QLabel()
        self.info.setStyleSheet("color: gray;")
        self.cancel = QToolButton()
        self.cancel.setAutoRaise(True)
        self.cancel.setToolTip(tid("remote_row_cancel"))
        self.cancel.clicked.connect(on_cancel)
        self._icons(None)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 0, 0)
        lay.setSpacing(6)
        for w, stretch in ((self.mark, 0), (self.label, 0), (self.bar, 1), (self.info, 0), (self.cancel, 0)):
            lay.addWidget(w, stretch)
        self._queued = 0

    def _icons(self, make) -> None:
        self._make = make or getattr(self, "_make", None)
        if self._make is None:
            from PySide6.QtWidgets import QApplication

            from .. import icons

            ink = icons.ink_for(QApplication.palette())
            self._make = lambda name: icons.icon(name, ink)
        self.cancel.setIcon(self._make("close"))

    def set_queued(self, n: int) -> None:
        self._queued = n
        self.show_info()

    def update_progress(self, done: int, total: int, speed: int) -> None:
        from .view import human_size

        self.transfer._done, self.transfer._total = done, max(total, 1)
        self.bar.set_fraction(done / max(total, 1))
        self._text = tid("remote_row_progress", done=human_size(done), total=human_size(total), speed=human_size(speed))
        self.show_info()

    def show_info(self) -> None:
        text = getattr(self, "_text", "")
        if self._queued:
            text += ("  " if text else "") + tid("remote_row_waiting", n=self._queued)
        self.info.setText(text)
