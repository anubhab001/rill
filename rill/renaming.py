"""Renaming (Edit > Renaming..., or the right-click menu): Many items at once, with a preview. Find text or a regular expression (Python's) and replace it (every, first or last occurrence; case matched or not), add a prefix or a suffix, number the items, change the case; to the name, the extension or both. Items whose name would not change are left alone; a name taken twice is marked and nothing is renamed until it is resolved.
One undo puts every name back."""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QHBoxLayout,
    QLineEdit,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)


@dataclass
class Rule:
    find: str = ""
    replace: str = ""
    regex: bool = False
    case: bool = False
    which: str = "all"  # all, first, last
    prefix: str = ""
    suffix: str = ""
    numbering: str = "none"  # none, before, after
    start: int = 1
    step: int = 1
    digits: int = 2
    separator: str = " "
    letters: str = "keep"  # keep, lower, upper, title
    part: str = "name"  # name, extension, both


def _replace(text: str, r: Rule) -> str:
    if not r.find:
        return text
    flags = 0 if r.case else re.IGNORECASE
    pattern = r.find if r.regex else re.escape(r.find)
    try:
        rx = re.compile(pattern, flags)
    except re.error:
        return text
    repl = r.replace if r.regex else r.replace.replace("\\", "\\\\")
    if r.which == "all":
        return rx.sub(repl, text)
    hits = list(rx.finditer(text))
    if not hits:
        return text
    m = hits[0] if r.which == "first" else hits[-1]
    return text[: m.start()] + m.expand(repl) + text[m.end():]


def _letters(text: str, how: str) -> str:
    return {"lower": text.lower(), "upper": text.upper(), "title": text.title()}.get(how, text)


def new_names(names: list[str], r: Rule) -> list[str]:
    """The names after the rule, in the same order (numbers by that order)."""
    out = []
    for k, name in enumerate(names):
        p = Path(name)
        stem, ext = (p.stem, p.suffix) if p.suffix and not name.startswith(".") else (name, "")
        if r.part in ("name", "both"):
            stem = _letters(r.prefix + _replace(stem, r) + r.suffix, r.letters)
            if r.numbering != "none":
                number = str(r.start + k * r.step).zfill(r.digits)
                stem = f"{number}{r.separator}{stem}" if r.numbering == "before" else f"{stem}{r.separator}{number}"
        if r.part in ("extension", "both") and ext:
            ext = "." + _letters(_replace(ext[1:], r), r.letters)
        out.append(stem + ext)
    return out


class RenamingDialog(QDialog):
    def __init__(self, paths: list[str], parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Renaming")
        self.setSizeGripEnabled(True)
        self.resize(640, 520)
        self.paths = paths
        self.find = QLineEdit()
        self.replace = QLineEdit()
        self.regex = QCheckBox("Regular expression")
        self.case = QCheckBox("Match case")
        self.which = QComboBox()
        for label, key in (("Every occurrence", "all"), ("First occurrence", "first"), ("Last occurrence", "last")):
            self.which.addItem(label, key)
        self.prefix = QLineEdit()
        self.suffix = QLineEdit()
        self.numbering = QComboBox()
        for label, key in (("No number", "none"), ("Number before", "before"), ("Number after", "after")):
            self.numbering.addItem(label, key)
        self.start, self.step, self.digits = QSpinBox(), QSpinBox(), QSpinBox()
        for box, lo, hi, v in ((self.start, 0, 99999, 1), (self.step, 1, 1000, 1), (self.digits, 1, 6, 2)):
            box.setRange(lo, hi)
            box.setValue(v)
        self.separator = QLineEdit(" ")
        self.separator.setMaximumWidth(50)
        self.letters = QComboBox()
        for label, key in (("Keep case", "keep"), ("lower case", "lower"), ("UPPER CASE", "upper"), ("Title Case", "title")):
            self.letters.addItem(label, key)
        self.part = QComboBox()
        for label, key in (("Name", "name"), ("Extension", "extension"), ("Name and extension", "both")):
            self.part.addItem(label, key)

        form = QFormLayout()
        form.addRow("Find", self.find)
        form.addRow("Replace with", self.replace)
        opts = QHBoxLayout()
        for w in (self.regex, self.case, self.which):
            opts.addWidget(w)
        opts.addStretch()
        form.addRow("", opts)
        form.addRow("Prefix", self.prefix)
        form.addRow("Suffix", self.suffix)
        nums = QHBoxLayout()
        for label, w in (("", self.numbering), ("from", self.start), ("step", self.step), ("digits", self.digits), ("separator", self.separator)):
            if label:
                from PySide6.QtWidgets import QLabel

                nums.addWidget(QLabel(label))
            nums.addWidget(w)
        nums.addStretch()
        form.addRow("Numbering", nums)
        form.addRow("Case", self.letters)
        form.addRow("Applies to", self.part)

        self.table = QTableWidget(0, 2)
        self.table.setHorizontalHeaderLabels(["Now", "After"])
        self.table.horizontalHeader().setStretchLastSection(True)
        self.table.setColumnWidth(0, 280)
        self.table.verticalHeader().setVisible(False)
        self.buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.buttons.button(QDialogButtonBox.Ok).setText("Rename")
        self.buttons.accepted.connect(self.accept)
        self.buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addLayout(form)
        layout.addWidget(self.table, 1)
        layout.addWidget(self.buttons)
        for w in (self.find, self.replace, self.prefix, self.suffix, self.separator):
            w.textChanged.connect(self._preview)
        for w in (self.regex, self.case):
            w.toggled.connect(self._preview)
        for w in (self.which, self.numbering, self.letters, self.part):
            w.currentIndexChanged.connect(self._preview)
        for w in (self.start, self.step, self.digits):
            w.valueChanged.connect(self._preview)
        self.changes: list[tuple[str, str]] = []
        self._preview()

    def rule(self) -> Rule:
        return Rule(self.find.text(), self.replace.text(), self.regex.isChecked(), self.case.isChecked(),
                    self.which.currentData(), self.prefix.text(), self.suffix.text(), self.numbering.currentData(),
                    self.start.value(), self.step.value(), self.digits.value(), self.separator.text(),
                    self.letters.currentData(), self.part.currentData())

    def _preview(self) -> None:
        names = [Path(p).name for p in self.paths]
        after = new_names(names, self.rule())
        self.changes = [(p, str(Path(p).with_name(n))) for p, n, old in zip(self.paths, after, names) if n != old]
        counts: dict[str, int] = {}
        for n in after:
            counts[n.lower()] = counts.get(n.lower(), 0) + 1
        self.table.setRowCount(len(names))
        clash = False
        for row, (old, new) in enumerate(zip(names, after)):
            a, b = QTableWidgetItem(old), QTableWidgetItem(new)
            for it in (a, b):
                it.setFlags(Qt.ItemIsEnabled)
            if counts[new.lower()] > 1 or not new.strip():
                b.setForeground(QColor("#d04040"))
                b.setToolTip("Taken twice, or empty")
                clash = True
            elif new != old:
                f = b.font()
                f.setBold(True)
                b.setFont(f)
            self.table.setItem(row, 0, a)
            self.table.setItem(row, 1, b)
        ok = self.buttons.button(QDialogButtonBox.Ok)
        ok.setEnabled(bool(self.changes) and not clash)
        ok.setText(f"Rename {len(self.changes)}" if self.changes else "Rename")
