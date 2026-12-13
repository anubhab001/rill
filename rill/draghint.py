"""While items are dragged out of a list, a small label at the pointer says what letting go will do: inside Rill the item moves or copies into the folder or tab under the pointer; over another program it is offered as files (that program decides, usually a copy); over nothing the drag ends and nothing happens. The label follows the pointer and goes with the drag."""

from __future__ import annotations

from PySide6.QtCore import QPoint, QTimer, Qt
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QApplication, QLabel

from .i18n import t


def words(over_rill: bool, over_other: bool, move: bool) -> str:
    """The sentence for what is under the pointer: (in Rill, in another program) or neither."""
    if over_rill:
        return t("Drop to move here") if move else t("Drop to copy here")
    if over_other:
        return t("Drop outside: the program under the pointer takes the files")
    return t("Drop outside: nothing happens")


class Hint:
    """Made at the start of a drag, closed at its end."""

    def __init__(self, drag, move: bool) -> None:
        self.move = move
        self.label = QLabel(None, Qt.ToolTip | Qt.FramelessWindowHint | Qt.WindowDoesNotAcceptFocus)
        self.label.setAttribute(Qt.WA_ShowWithoutActivating)
        self.label.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.label.setStyleSheet("QLabel { background: palette(window); color: palette(text); border: 1px solid palette(mid); padding: 2px 6px; }")
        self.drag = drag
        self.timer = QTimer(self.label)
        self.timer.setInterval(40)
        self.timer.timeout.connect(self.follow)
        self.timer.start()
        self.follow()
        self.label.show()

    def follow(self) -> None:
        pos = QCursor.pos()
        over = QApplication.widgetAt(pos)
        in_rill = over is not None
        other = not in_rill and self.drag.target() is not None
        self.label.setText(words(in_rill, other, self.move))
        self.label.adjustSize()
        self.label.move(pos + QPoint(18, 22))

    def close(self) -> None:
        self.timer.stop()
        self.label.hide()
        self.label.deleteLater()
