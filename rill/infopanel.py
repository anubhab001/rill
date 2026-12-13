"""The information panel (Settings > Information; View > Information panel): A panel beside the list that follows the chosen item with a large preview and what is known of it: name, type, size, dates, where, the dimensions of a picture, the members of an archive, the items of a folder; a checksum on request (or at once for a small file, Settings: info_checksum). Nothing is sent anywhere and nothing is kept."""

from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QImageReader, QPixmap
from PySide6.QtWidgets import QFormLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from .i18n import date_text, t

PREVIEW = 256
TEXT_BYTES = 800
TEXT_SUFFIXES = {".txt", ".md", ".py", ".csv", ".json", ".html", ".log", ".yaml", ".yml", ".ini", ".xml", ".css", ".js", ".toml", ".cfg"}


def human(n: int) -> str:
    from .file_view import _human_size

    return _human_size(n)


def describe(path: str) -> list[tuple[str, str]]:
    """(label, text) rows for a path, in the order shown. Labels are English words for t()."""
    p = Path(path)
    try:
        st = p.stat()
    except OSError:
        return [("Name", p.name or path), ("Where", str(p.parent))]
    rows: list[tuple[str, str]] = [("Name", p.name or path)]
    from PySide6.QtCore import QMimeDatabase

    if p.is_dir():
        rows.append(("Type", "Folder"))
        try:
            names = os.listdir(p)
        except OSError:
            names = []
        rows.append(("Items", str(len(names))))
    else:
        rows.append(("Type", QMimeDatabase().mimeTypeForFile(str(p)).comment() or p.suffix.lstrip(".").upper() or "File"))
        rows.append(("Size", human(st.st_size)))
        reader = QImageReader(str(p))
        if reader.canRead() and reader.size().isValid():
            rows.append(("Dimensions", f"{reader.size().width()} × {reader.size().height()}"))
        from . import shared_archive

        if shared_archive.is_archive(p):
            try:
                n = len([e for e in shared_archive.list_entries(p) if not e.is_dir])
                rows.append(("Members", str(n)))
            except shared_archive.ArchiveError:
                pass
    rows.append(("Modified", date_text(datetime.fromtimestamp(st.st_mtime))))
    created = getattr(st, "st_birthtime", None) or (st.st_ctime if os.name == "nt" else None)
    if created:
        rows.append(("Created", date_text(datetime.fromtimestamp(created))))
    rows.append(("Where", str(p.parent)))
    return rows


def preview_text(path: str) -> str:
    """The first lines of a text file (empty for anything else or on a read error)."""
    p = Path(path)
    if p.suffix.lower() not in TEXT_SUFFIXES or not p.is_file():
        return ""
    try:
        with open(p, "rb") as f:
            raw = f.read(TEXT_BYTES)
    except OSError:
        return ""
    return raw.decode("utf-8", errors="replace").replace("\x00", "")


class InfoPanel(QWidget):
    def __init__(self, checksum_auto: bool = False, checksum_mb: int = 16, parent=None) -> None:
        super().__init__(parent)
        self.checksum_auto, self.checksum_mb = checksum_auto, checksum_mb
        self._path = ""
        lay = QVBoxLayout(self)
        lay.setContentsMargins(4, 4, 4, 4)
        self.picture = QLabel()
        self.picture.setAlignment(Qt.AlignCenter)
        self.picture.setMinimumHeight(40)
        self.text = QLabel()
        self.text.setWordWrap(True)
        self.text.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.text.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self.form_host = QWidget()
        self.form = QFormLayout(self.form_host)
        self.sum_btn = QPushButton(t("Work out checksum"))
        self.sum_btn.clicked.connect(self.work_out_checksum)
        self.sum_label = QLabel()
        self.sum_label.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.sum_label.setWordWrap(True)
        self.empty = QLabel(t("Nothing chosen"))
        self.empty.setAlignment(Qt.AlignCenter)
        for w in (self.picture, self.text, self.form_host, self.sum_btn, self.sum_label, self.empty):
            lay.addWidget(w)
        lay.addStretch(1)
        self.setMinimumWidth(180)
        self.show_path("")

    def _clear_form(self) -> None:
        while self.form.rowCount():
            self.form.removeRow(0)

    def show_path(self, path: str) -> None:
        self._path = path
        self._clear_form()
        self.sum_label.clear()
        has = bool(path) and os.path.exists(path)
        self.empty.setVisible(not has)
        for w in (self.picture, self.text, self.form_host):
            w.setVisible(has)
        self.sum_btn.setVisible(has and os.path.isfile(path))
        if not has:
            return
        for label, value in describe(path):
            row = QLabel(value)
            row.setWordWrap(True)
            row.setTextInteractionFlags(Qt.TextSelectableByMouse)
            self.form.addRow(t(label), row)
        self._picture(path)
        self.text.setText(preview_text(path))
        self.text.setVisible(bool(self.text.text()))
        if self.checksum_auto and os.path.isfile(path) and os.path.getsize(path) <= self.checksum_mb << 20:
            self.work_out_checksum()

    def _picture(self, path: str) -> None:
        reader = QImageReader(path)
        reader.setAutoTransform(True)
        if os.path.isfile(path) and reader.canRead() and reader.size().isValid():
            size = reader.size().scaled(PREVIEW, PREVIEW, Qt.KeepAspectRatio)
            reader.setScaledSize(size)
            img = reader.read()
            if not img.isNull():
                self.picture.setPixmap(QPixmap.fromImage(img))
                return
        from PySide6.QtCore import QFileInfo
        from PySide6.QtWidgets import QFileIconProvider

        self.picture.setPixmap(QFileIconProvider().icon(QFileInfo(path)).pixmap(64, 64))

    def work_out_checksum(self) -> None:
        from . import tools

        path = self._path
        if not path or not os.path.isfile(path):
            return
        try:
            self.sum_label.setText("SHA-256: " + tools.digest(path))
        except OSError as exc:
            self.sum_label.setText(str(exc))
