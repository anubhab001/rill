"""The filter bar (Ctrl+I): A strip above the list that narrows the names as one types, in the manner of Dolphin's. Three modes (Settings > Filter): Plain (the text is somewhere in the name), Wildcard (* any run, ? one character) and Regular expression; a case switch; the strip turns red while a regular expression is not valid. It builds the same Query as Search, so the window narrows the columns the same way, and Esc closes it and shows everything."""

from __future__ import annotations

import re

from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QLineEdit, QToolButton, QWidget

from .i18n import t
from .search import Query

MODES = (("Plain", "plain"), ("Wildcard", "wildcard"), ("Regular expression", "regex"))
_MATCH = {"plain": "contains", "wildcard": "wildcard", "regex": "regex"}


def make_query(text: str, mode: str = "plain", case: bool = False) -> Query:
    """The Query of the typed text in a mode; spaces count in a filter (unlike Search)."""
    return Query(text=text, case=case, match=_MATCH.get(mode, "contains"), ignore_spaces=False)


def is_valid(text: str, mode: str) -> bool:
    """False only for a regular expression that does not compile."""
    if mode != "regex" or not text:
        return True
    try:
        re.compile(text)
    except re.error:
        return False
    return True


class FilterBar(QWidget):
    changed = Signal(object)  # a Query (an empty text: show everything)
    closed = Signal()

    def __init__(self, mode: str = "plain", case: bool = False, delay_ms: int = 120, parent=None) -> None:
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.edit = QLineEdit()
        self.edit.setPlaceholderText(t("Filter"))
        self.edit.setClearButtonEnabled(True)
        self.mode = QComboBox()
        for label, value in MODES:
            self.mode.addItem(t(label), value)
        self.mode.setCurrentIndex(max(0, self.mode.findData(mode)))
        self.case = QCheckBox(t("Case"))
        self.case.setChecked(case)
        self.close_btn = QToolButton()
        self.close_btn.setText("×")
        self.close_btn.setToolTip(t("Close filter") + " (Esc)")
        for w in (self.edit, self.mode, self.case, self.close_btn):
            lay.addWidget(w, 1 if w is self.edit else 0)
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(max(0, int(delay_ms)))
        self._timer.timeout.connect(self.apply)
        self.edit.textChanged.connect(lambda _t: self._timer.start())
        self.mode.currentIndexChanged.connect(lambda _i: self.apply())
        self.case.toggled.connect(lambda _on: self.apply())
        self.close_btn.clicked.connect(self.close_bar)
        self.setVisible(False)

    def query(self) -> Query:
        return make_query(self.edit.text(), self.mode.currentData(), self.case.isChecked())

    def apply(self) -> None:
        """Marks the field red when the expression is not valid, and sends the query."""
        ok = is_valid(self.edit.text(), self.mode.currentData())
        self.edit.setStyleSheet("" if ok else "QLineEdit { background: #ffd0d0; color: #600000; }")
        self.edit.setToolTip("" if ok else t("Not a valid regular expression"))
        self.changed.emit(self.query())

    def open_bar(self) -> None:
        self.setVisible(True)
        self.edit.setFocus()
        self.edit.selectAll()

    def close_bar(self) -> None:
        self.edit.clear()
        self.setVisible(False)
        self.changed.emit(make_query(""))
        self.closed.emit()

    def keyPressEvent(self, event) -> None:
        from PySide6.QtCore import Qt

        if event.key() == Qt.Key_Escape:
            self.close_bar()
            return
        super().keyPressEvent(event)
