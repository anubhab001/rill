"""Location bar helpers: the folders that complete a typed path (Settings > Location bar). Ctrl+L enters the bar and, pressed again, goes back to the list; Esc goes back too. Typing offers the folders under the typed path whose names start with what follows the last separator (case ignored on Windows), a few at a time, after a short delay chosen by the theme."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from PySide6.QtCore import QObject, QStringListModel, Qt, QTimer
from PySide6.QtWidgets import QCompleter, QLineEdit


def expand(text: str) -> str:
    return os.path.expandvars(os.path.expanduser(text.strip().strip('"')))


def complete(text: str, limit: int = 12, folders_only: bool = True) -> list[str]:
    """The paths that continue `text`: for "C:/Us" the folders of C:/ starting with Us; for "C:/Users/" the folders in it. Typed separators are kept as typed. Nothing for an address with a scheme (name://) or an empty text."""
    if not text or "://" in text:
        return []
    typed = text.strip().strip('"')
    path = expand(typed)
    sep_at = max(path.rfind("/"), path.rfind("\\"))
    if sep_at < 0:
        return []
    parent, frag = path[: sep_at + 1], path[sep_at + 1:]
    typed_cut = max(typed.rfind("/"), typed.rfind("\\"))
    shown_parent = typed[: typed_cut + 1] if typed_cut >= 0 else parent
    lower = sys.platform == "win32"
    want = frag.lower() if lower else frag
    out: list[str] = []
    try:
        with os.scandir(parent or "/") as it:
            names = sorted((e for e in it), key=lambda e: e.name.lower())
            for e in names:
                if folders_only and not e.is_dir():
                    continue
                n = e.name.lower() if lower else e.name
                if n.startswith(want) and (frag or not e.name.startswith(".")):
                    out.append(shown_parent + e.name + (os.sep if e.is_dir() else ""))
                    if len(out) >= limit:
                        break
    except OSError:
        return []
    return out


class PathCompleter(QObject):
    """Offers complete() under a line edit, after a delay in milliseconds; no work while the text has not changed."""

    def __init__(self, edit: QLineEdit, delay_ms: int = 150, limit: int = 12) -> None:
        super().__init__(edit)
        self.edit, self.limit = edit, limit
        self.model = QStringListModel(self)
        self.completer = QCompleter(self.model, edit)
        self.completer.setCaseSensitivity(Qt.CaseSensitive if sys.platform != "win32" else Qt.CaseInsensitive)
        self.completer.setCompletionMode(QCompleter.PopupCompletion)
        self.completer.setFilterMode(Qt.MatchStartsWith)
        self.completer.setMaxVisibleItems(limit)
        edit.setCompleter(self.completer)
        self.timer = QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.setInterval(max(0, int(delay_ms)))
        self.timer.timeout.connect(self.refresh)
        edit.textEdited.connect(lambda _t: self.timer.start())

    def refresh(self) -> None:
        text = self.edit.text()
        self.model.setStringList(complete(text, self.limit))
        if self.model.rowCount() and self.edit.hasFocus():
            self.completer.setCompletionPrefix(text)
            self.completer.complete()
