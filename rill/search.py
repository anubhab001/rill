"""Search (Ctrl+F, or the magnifier): A small window that opens under the magnifier and goes away when clicked outside, leaving the search in force (the magnifier stays lit; Clear ends it). Names are matched as typed:

- Case: Ignored, or matched exactly.
- Match: Contains, Starts with, Wildcards (* any run, ? one character),
  or a regular expression (Python's).
- Spaces ignored: "baa dum" finds "baadum" (and the other way round).
- Show: All matches, only the first, or only the last (in each column).
"""

from __future__ import annotations

import fnmatch
import re
from dataclasses import dataclass

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLineEdit,
    QPushButton,
)


@dataclass
class Query:
    text: str = ""
    case: bool = False
    match: str = "contains"  # contains, start, wildcard, regex
    ignore_spaces: bool = True
    show: str = "all"  # all, first, last
    # More filters (0 / empty: none): size at least and at most (bytes), modified within the last N days, types (extensions, e.g. "pdf jpg").
    min_size: int = 0
    max_size: int = 0
    within_days: int = 0
    types: str = ""
    checksum: str = ""  # a SHA-256, SHA-512, SHA-1 or MD5 the file must have
    bookmark: str = ""  # "", "yes" or "no"
    badge: str = ""  # "", "any" (some badge), "none", or a badge's name
    family: bool = False  # bookmark and badge looked for on the parent folders too

    def active(self) -> bool:
        return bool(self.text.strip()) or bool(self.min_size or self.max_size or self.within_days or self.types.strip()
                                                or self.checksum.strip() or self.bookmark or self.badge)


def item_matcher(q: Query):
    """A function path -> bool for the whole query: the name, and the size, date and type filters (None: everything matches). Shared by Search and Renaming."""
    import os
    import time
    from pathlib import Path

    if not q.active():
        return None
    by_name = matcher(q) if q.text.strip() else None
    # A value typed in any language ("(Unspecified)", "(অনির্দিষ্ট)", with or without its brackets) matches the value, not a name: items written without a date (in a private window).
    from .i18n import every_text

    typed = q.text.strip().lower()
    unspecified = typed and typed.strip("()") in {v.strip("()") for v in every_text("unspecified")}
    if unspecified:
        from .operations import is_unspecified

        by_name = None
    exts = {e.lower().lstrip(".") for e in q.types.replace(",", " ").split()}

    def ok(path: str) -> bool:
        p = Path(path)
        if by_name is not None and not by_name(p.name):
            return False
        if exts and p.suffix.lower().lstrip(".") not in exts:
            return False
        if unspecified:
            try:
                if not is_unspecified(os.stat(path).st_mtime):
                    return False
            except OSError:
                return False
        if q.min_size or q.max_size or q.within_days:
            try:
                st = os.stat(path)
            except OSError:
                return False
            if q.min_size and st.st_size < q.min_size:
                return False
            if q.max_size and st.st_size > q.max_size:
                return False
            if q.within_days and time.time() - st.st_mtime > q.within_days * 86400:
                return False
        line = [path] + ([str(a) for a in Path(path).parents] if q.family else [])
        if q.bookmark:
            from .file_view import is_bookmarked

            if (q.bookmark == "yes") != any(is_bookmarked(x) for x in line):
                return False
        if q.badge:
            from .file_view import badge_of

            b = [n for x in line for n in badge_of(x)]
            if (q.badge == "any" and not b) or (q.badge == "none" and b) or (q.badge not in ("any", "none") and q.badge not in b):
                return False
        if q.checksum.strip():
            from .tools import matches

            if not matches(path, q.checksum):
                return False
        return True

    return ok


def matcher(q: Query):
    """A function name -> bool for the query (None: everything matches;
    an invalid regular expression matches nothing)."""
    if not q.text.strip():
        return None
    text = q.text.strip()
    # Several names, separated by commas (each with its extension or without): Any of them matches. A regular expression is taken whole.
    if q.match != "regex" and "," in text:
        from dataclasses import replace

        parts = [matcher(replace(q, text=t)) for t in text.split(",") if t.strip()]
        return lambda name: any(f(name) for f in parts)

    def norm(s: str) -> str:
        if q.ignore_spaces and q.match != "regex":
            s = s.replace(" ", "")
        return s if q.case else s.lower()

    t = norm(text)
    if q.match == "start":
        return lambda name: norm(name).startswith(t)
    if q.match == "wildcard":
        pattern = t if any(c in t for c in "*?[") else f"*{t}*"
        return lambda name: fnmatch.fnmatchcase(norm(name), pattern)
    if q.match == "regex":
        try:
            rx = re.compile(text, 0 if q.case else re.IGNORECASE)
        except re.error:
            return lambda name: False
        return lambda name: rx.search(name) is not None
    return lambda name: t in norm(name)


class SearchPopup(QFrame):
    """The search window; `changed` carries the Query as it is edited."""

    changed = Signal(object)
    choose_shown = Signal()
    hide_matching = Signal(list)  # wildcard patterns to hide from now on
    edit_hiding = Signal()
    folder_chosen = Signal(str)  # the folder bar of a permanent search window

    def __init__(self, query: Query, parent=None, permanent: bool = False) -> None:
        # Temporary: A popup gone on a click elsewhere. Permanent: A window of its own (title bar, its folder above), open until closed.
        super().__init__(parent, Qt.Window if permanent else Qt.Popup)
        self.permanent = permanent
        self.setFrameShape(QFrame.StyledPanel)
        self.setObjectName("searchPopup")  # solid, as menus are (theme.py)
        self.query = query
        self.box = QLineEdit(query.text)
        self.box.setPlaceholderText("Name")
        self.box.setClearButtonEnabled(True)
        self.box.setMinimumWidth(260)
        self.case = QCheckBox("Match case")
        self.case.setChecked(query.case)
        self.spaces = QCheckBox("Ignore space")
        self.spaces.setChecked(query.ignore_spaces)
        self.match = QComboBox()
        for label, key in (("Contains", "contains"), ("Starts with", "start"), ("Wildcards (* ?)", "wildcard"), ("Regular expression", "regex")):
            self.match.addItem(label, key)
        self.match.setCurrentIndex(max(0, self.match.findData(query.match)))
        self.show_ = QComboBox()
        for label, key in (("Every match", "all"), ("First match", "first"), ("Last match", "last")):
            self.show_.addItem(label, key)
        self.show_.setCurrentIndex(max(0, self.show_.findData(query.show)))
        from PySide6.QtWidgets import QSpinBox

        self.min_kb, self.max_kb, self.days = QSpinBox(), QSpinBox(), QSpinBox()
        for box, v, suffix in ((self.min_kb, query.min_size // 1024, " KB"), (self.max_kb, query.max_size // 1024, " KB"), (self.days, query.within_days, " days")):
            box.setRange(0, 10_000_000)
            box.setValue(v)
            box.setSuffix(suffix)
            box.setSpecialValueText("any")
        self.types = QLineEdit(query.types)
        self.types.setPlaceholderText("pdf, jpg")
        self.checksum = QLineEdit(query.checksum)
        self.checksum.setPlaceholderText("SHA-256, SHA-512, SHA-1 or MD5 (any)")
        from .file_view import _DirectoryArrowDelegate

        self.bookmark = QComboBox()
        for label, key in (("Any", ""), ("Bookmarked", "yes"), ("Not bookmarked", "no")):
            self.bookmark.addItem(label, key)
        self.bookmark.setCurrentIndex(max(0, self.bookmark.findData(query.bookmark)))
        self.badge = QComboBox()
        for label, key in [("Any", ""), ("With a badge", "any"), ("Without a badge", "none")] + [
                (n, n) for n in sorted({m for ns in _DirectoryArrowDelegate.badge_names.values() for m in ns})]:
            self.badge.addItem(label, key)
        self.badge.setCurrentIndex(max(0, self.badge.findData(query.badge)))
        self.family = QCheckBox("Including parent folder")
        self.family.setChecked(query.family)
        choose = QPushButton("Choose shown")
        choose.setToolTip("Choose shown: Every item Search left in view (Ctrl+A)")
        choose.clicked.connect(lambda: (self.choose_shown.emit(), self._done()))
        hide = QPushButton("Hide matching")
        hide.setToolTip("Hide matching: Items with this name or these types, from now on (Hidden item shows them)")
        hide.clicked.connect(self._hide_matching)
        hiding = QPushButton("Hiding...")
        hiding.setToolTip("Hiding: Names and types hidden, one per line")
        hiding.clicked.connect(lambda: (self._done(), self.edit_hiding.emit()))
        clear = QPushButton("Clear")
        clear.clicked.connect(lambda: (self.box.clear(), self.min_kb.setValue(0), self.max_kb.setValue(0), self.days.setValue(0), self.types.clear(),
                                       self.checksum.clear(), self.bookmark.setCurrentIndex(0), self.badge.setCurrentIndex(0)))
        form = QFormLayout(self)
        form.setContentsMargins(10, 8, 10, 8)
        self.folder = None
        if permanent:
            self.setWindowTitle("Search - Rill")
            self.folder = QLineEdit()
            self.folder.setToolTip("Folder: The one searched (Enter goes there)")
            self.folder.returnPressed.connect(lambda: self.folder_chosen.emit(self.folder.text().strip()))
            form.addRow("Folder", self.folder)
        form.addRow(self.box)
        row = QHBoxLayout()
        row.addWidget(self.case)
        row.addWidget(self.spaces)
        row.addStretch()
        row.addWidget(choose)
        row.addWidget(clear)
        form.addRow(row)
        row2 = QHBoxLayout()
        row2.addStretch()
        row2.addWidget(hide)
        row2.addWidget(hiding)
        form.addRow(row2)
        form.addRow("Match", self.match)
        form.addRow("Show", self.show_)
        form.addRow("Size at least", self.min_kb)
        form.addRow("Size at most", self.max_kb)
        form.addRow("Modified within", self.days)
        form.addRow("Extension", self.types)
        form.addRow("Checksum", self.checksum)
        form.addRow("Bookmark", self.bookmark)
        form.addRow("Badge", self.badge)
        form.addRow("", self.family)
        for w in (self.box.textChanged, self.case.toggled, self.spaces.toggled, self.match.currentIndexChanged, self.show_.currentIndexChanged,
                  self.min_kb.valueChanged, self.max_kb.valueChanged, self.days.valueChanged, self.types.textChanged,
                  self.checksum.textChanged, self.bookmark.currentIndexChanged, self.badge.currentIndexChanged,
                  self.family.toggled):
            w.connect(lambda *_: self._emit())
        self.box.returnPressed.connect(self._done)

    def _done(self) -> None:
        """A popup closes once used; a permanent window stays."""
        if not self.permanent:
            self.close()

    def set_folder(self, path: str) -> None:
        if self.folder is not None and not self.folder.hasFocus():
            from PySide6.QtCore import QDir

            self.folder.setText(QDir.toNativeSeparators(path))

    def _hide_matching(self) -> None:
        """The name as typed (wildcards kept; a plain name hides that name with any extension) and each type (*.log)."""
        pats = []
        name = self.box.text().strip()
        if name:
            pats.append(name if any(c in name for c in "*?[") else name)
        pats += [f"*.{t.lstrip('.')}" for t in self.types.text().replace(",", " ").split()]
        if pats:
            self.hide_matching.emit(pats)
            self._done()

    def _emit(self) -> None:
        self.query = Query(self.box.text(), self.case.isChecked(), self.match.currentData(), self.spaces.isChecked(), self.show_.currentData(),
                           self.min_kb.value() * 1024, self.max_kb.value() * 1024, self.days.value(), self.types.text(),
                           self.checksum.text(), self.bookmark.currentData(), self.badge.currentData(), self.family.isChecked())
        self.changed.emit(self.query)

    def open_at(self, anchor) -> None:
        self.adjustSize()
        if not (self.permanent and self.isVisible()):
            self.move(anchor.mapToGlobal(anchor.rect().bottomLeft()))
        self.show()
        self.raise_()
        self.activateWindow()
        self.box.setFocus()
        self.box.selectAll()
