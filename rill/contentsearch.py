"""Search inside files (Ctrl+Shift+F; Settings > Search): the text is looked for in the files of a folder and everything under it, by the file types asked for, skipping folders and types named in Settings, and files larger than a size. Archives are searched through a temporary expansion: each member of the chosen types is unpacked alone into a temporary folder (with the guards of shared_archive), read, and removed with it. A search can be saved under a name and run again.

The modes are those of the filter bar: plain, wildcard (* and ?), regular expression."""

from __future__ import annotations

import fnmatch
import os
import re
import threading
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import shared_archive

MAX_HITS = 5000
LINE_CUT = 300


@dataclass
class Hit:
    path: str  # the file, or the archive
    line: int
    text: str
    member: str = ""  # the name inside the archive ("" for a plain file)

    def where(self) -> str:
        return f"{self.path}!{self.member}" if self.member else self.path


@dataclass
class Spec:
    """One search: what a saved search keeps."""

    text: str = ""
    folder: str = ""
    mode: str = "plain"  # plain, wildcard, regex
    case: bool = False
    types: list = field(default_factory=lambda: ["txt", "md", "py", "csv", "json", "html", "log"])  # extensions without a dot; ["*"] is any
    archives: bool = True
    skip_folders: list = field(default_factory=lambda: [".git", "node_modules", "__pycache__"])
    skip_types: list = field(default_factory=list)
    max_mb: int = 20

    def as_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> "Spec":
        known = {k: d[k] for k in cls.__dataclass_fields__ if k in d}
        return cls(**known)


def line_matcher(text: str, mode: str = "plain", case: bool = False):
    """line -> bool; None for an empty text; an invalid regular expression matches nothing (the caller may check valid())."""
    if not text:
        return None
    if mode == "regex":
        try:
            rx = re.compile(text, 0 if case else re.IGNORECASE)
        except re.error:
            return lambda line: False
        return lambda line: rx.search(line) is not None
    t = text if case else text.lower()
    if mode == "wildcard":
        pat = t if any(c in t for c in "*?[") else f"*{t}*"
        return lambda line: fnmatch.fnmatchcase(line if case else line.lower(), pat)
    return lambda line: t in (line if case else line.lower())


def valid(text: str, mode: str) -> bool:
    if mode != "regex" or not text:
        return True
    try:
        re.compile(text)
    except re.error:
        return False
    return True


def _ext(name: str) -> str:
    return Path(name).suffix.lower().lstrip(".")


def wanted_type(name: str, types: list, skip_types: list) -> bool:
    ext = _ext(name)
    if ext in {s.lower().lstrip(".") for s in skip_types}:
        return False
    wanted = {s.lower().lstrip(".") for s in types}
    return "*" in wanted or ext in wanted


def _lines_of(path: Path, match, limit_mb: int) -> list[tuple[int, str]]:
    try:
        if path.stat().st_size > limit_mb << 20:
            return []
        with open(path, "rb") as f:
            raw = f.read(limit_mb << 20)
    except OSError:
        return []
    if b"\x00" in raw[:4096]:
        return []  # a binary file
    out = []
    for n, line in enumerate(raw.decode("utf-8", errors="replace").splitlines(), 1):
        if match(line):
            out.append((n, line.strip()[:LINE_CUT]))
    return out


def search(spec: Spec, stop: threading.Event | None = None, on_file=None):
    """Yields Hit for each matching line; stops after MAX_HITS or when `stop` is set. on_file(path) is called for each file looked at (a status line)."""
    match = line_matcher(spec.text, spec.mode, spec.case)
    root = Path(spec.folder)
    if match is None or not root.is_dir():
        return
    skip = {s.lower() for s in spec.skip_folders}
    count = 0
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d.lower() not in skip and not os.path.islink(os.path.join(dirpath, d))]
        for name in sorted(filenames):
            if stop is not None and stop.is_set():
                return
            full = Path(dirpath) / name
            if full.is_symlink():
                continue
            if on_file:
                on_file(str(full))
            if spec.archives and shared_archive.is_archive(full):
                for hit in _in_archive(full, spec, match, stop):
                    yield hit
                    count += 1
                    if count >= MAX_HITS:
                        return
                continue
            if not wanted_type(name, spec.types, spec.skip_types):
                continue
            for n, text in _lines_of(full, match, spec.max_mb):
                yield Hit(str(full), n, text)
                count += 1
                if count >= MAX_HITS:
                    return


def _in_archive(path: Path, spec: Spec, match, stop):
    """The members of an archive of the chosen types, each unpacked alone into a temporary folder that goes with the Browse."""
    try:
        with shared_archive.Browse(path) as br:
            for e in br.entries:
                if e.is_dir or e.link or e.size > spec.max_mb << 20:
                    continue
                if stop is not None and stop.is_set():
                    return
                if not wanted_type(e.name, spec.types, spec.skip_types):
                    continue
                try:
                    member = br.open(e.name)
                except shared_archive.ArchiveError:
                    continue
                for n, text in _lines_of(member, match, spec.max_mb):
                    yield Hit(str(path), n, text, e.name)
    except (shared_archive.ArchiveError, OSError):
        return


# Saved searches: {name: Spec dict} kept in the setting saved_searches.
def save_search(store: dict, name: str, spec: Spec) -> dict:
    out = dict(store or {})
    if name.strip():
        out[name.strip()] = spec.as_dict()
    return out


def delete_search(store: dict, name: str) -> dict:
    return {k: v for k, v in (store or {}).items() if k != name}


def load_search(store: dict, name: str) -> Spec | None:
    d = (store or {}).get(name)
    return Spec.from_dict(d) if isinstance(d, dict) else None


# The window.
from PySide6.QtCore import QObject, Qt, QThread, Signal  # noqa: E402
from PySide6.QtWidgets import (  # noqa: E402
    QCheckBox,
    QComboBox,
    QDialog,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QPushButton,
    QTreeWidget,
    QTreeWidgetItem,
    QVBoxLayout,
)

from .i18n import t  # noqa: E402


class _Worker(QThread):
    hit = Signal(object)
    looking = Signal(str)

    def __init__(self, spec: Spec) -> None:
        super().__init__()
        self.spec, self.stop_flag = spec, threading.Event()

    def run(self) -> None:
        for h in search(self.spec, self.stop_flag, self.looking.emit):
            self.hit.emit(h)

    def stop(self) -> None:
        self.stop_flag.set()


class ContentSearchDialog(QDialog):
    """The folder, the text with its mode, the types; results as a list (file, line, text), a double click shows the file; saved searches in a list."""

    def __init__(self, folder: str, settings: dict, save, show_path=None, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Search inside files"))
        self.resize(720, 460)
        self._settings, self._save, self._show = settings, save, show_path
        self.worker: _Worker | None = None
        lay = QVBoxLayout(self)
        top = QHBoxLayout()
        self.saved = QComboBox()
        self.saved.setMinimumWidth(140)
        self.saved.activated.connect(self._load)
        self.save_btn = QPushButton(t("Save search"))
        self.save_btn.clicked.connect(self._save_current)
        self.del_btn = QPushButton(t("Delete saved search"))
        self.del_btn.clicked.connect(self._delete_current)
        for w in (QLabel(t("Saved searches")), self.saved, self.save_btn, self.del_btn):
            top.addWidget(w)
        top.addStretch(1)
        lay.addLayout(top)
        row = QHBoxLayout()
        self.folder = QLineEdit(folder)
        self.text = QLineEdit()
        self.text.setPlaceholderText(t("Text"))
        self.text.returnPressed.connect(self.start)
        self.mode = QComboBox()
        for label, value in (("Plain", "plain"), ("Wildcard", "wildcard"), ("Regular expression", "regex")):
            self.mode.addItem(t(label), value)
        self.case = QCheckBox(t("Case"))
        for w in (self.folder, self.text, self.mode, self.case):
            row.addWidget(w, 2 if w in (self.folder, self.text) else 0)
        lay.addLayout(row)
        row2 = QHBoxLayout()
        self.types = QLineEdit(" ".join(settings.get("search_types") or Spec().types))
        self.types.setToolTip(t("Content file types"))
        self.archives = QCheckBox(t("Search inside archives"))
        self.archives.setChecked(bool(settings.get("search_archives", True)))
        self.go = QPushButton(t("Search"))
        self.go.clicked.connect(self.start)
        self.stop_btn = QPushButton(t("Stop"))
        self.stop_btn.clicked.connect(self.stop)
        self.stop_btn.setEnabled(False)
        for w in (QLabel(t("Content file types")), self.types, self.archives, self.go, self.stop_btn):
            row2.addWidget(w, 1 if w is self.types else 0)
        lay.addLayout(row2)
        self.results = QTreeWidget()
        self.results.setHeaderLabels([t("File"), t("Line"), t("Text")])
        self.results.setRootIsDecorated(False)
        self.results.setColumnWidth(0, 320)
        self.results.itemDoubleClicked.connect(self._open)
        lay.addWidget(self.results, 1)
        self.status = QLabel("")
        lay.addWidget(self.status)
        self._fill_saved()

    def spec(self) -> Spec:
        s = self._settings
        return Spec(self.text.text(), self.folder.text().strip(), self.mode.currentData(), self.case.isChecked(),
                    self.types.text().replace(",", " ").split(), self.archives.isChecked(),
                    list(s.get("search_skip_folders") or Spec().skip_folders), list(s.get("search_skip_types") or []), int(s.get("search_max_mb", 20)))

    def _fill_saved(self) -> None:
        self.saved.clear()
        self.saved.addItem("")
        for name in sorted(self._settings.get("saved_searches") or {}):
            self.saved.addItem(name)

    def _load(self, _i: int) -> None:
        spec = load_search(self._settings.get("saved_searches"), self.saved.currentText())
        if spec is None:
            return
        self.text.setText(spec.text)
        self.folder.setText(spec.folder)
        self.mode.setCurrentIndex(max(0, self.mode.findData(spec.mode)))
        self.case.setChecked(spec.case)
        self.types.setText(" ".join(spec.types))
        self.archives.setChecked(spec.archives)

    def _save_current(self) -> None:
        name, ok = QInputDialog.getText(self, t("Save search"), t("Name"), text=self.saved.currentText())
        if ok and name.strip():
            store = save_search(self._settings.get("saved_searches"), name, self.spec())
            self._settings["saved_searches"] = store
            self._save("saved_searches", store)
            self._fill_saved()
            self.saved.setCurrentText(name.strip())

    def _delete_current(self) -> None:
        name = self.saved.currentText()
        if name:
            store = delete_search(self._settings.get("saved_searches"), name)
            self._settings["saved_searches"] = store
            self._save("saved_searches", store)
            self._fill_saved()

    def start(self) -> None:
        self.stop()
        if not valid(self.text.text(), self.mode.currentData()):
            self.status.setText(t("Not a valid regular expression"))
            return
        self.results.clear()
        self.worker = _Worker(self.spec())
        self.worker.hit.connect(self._add)
        self.worker.looking.connect(lambda p: self.status.setText(p))
        self.worker.finished.connect(self._done)
        self.go.setEnabled(False)
        self.stop_btn.setEnabled(True)
        self.worker.start()

    def stop(self) -> None:
        if self.worker is not None and self.worker.isRunning():
            self.worker.stop()
            self.worker.wait(5000)

    def _add(self, h: Hit) -> None:
        item = QTreeWidgetItem([h.where(), str(h.line), h.text])
        item.setData(0, Qt.UserRole, h.path)
        self.results.addTopLevelItem(item)

    def _done(self) -> None:
        self.go.setEnabled(True)
        self.stop_btn.setEnabled(False)
        self.status.setText(t("{n} found").replace("{n}", str(self.results.topLevelItemCount())))

    def _open(self, item) -> None:
        if self._show:
            self._show(item.data(0, Qt.UserRole))

    def done(self, r) -> None:
        self.stop()
        super().done(r)
