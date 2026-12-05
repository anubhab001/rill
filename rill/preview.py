"""A look at a file without opening it (Space): Pictures large, PDFs page by page (← → or the buttons), text files as text. Also page counts and first pages as thumbnails for PDFs."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QSize, Qt
from PySide6.QtGui import QImage, QKeySequence, QPixmap, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QPlainTextEdit,
    QPushButton,
    QStackedWidget,
    QVBoxLayout,
)

PICTURES = ("png", "jpg", "jpeg", "gif", "bmp", "webp", "ico", "svg")
TEXTS = ("txt", "md", "csv", "log", "py", "json", "yaml", "yml", "tex", "bib", "ini", "cfg", "xml", "html", "css", "js", "c", "h", "cpp", "rs", "go", "sh")
DOCUMENTS = ("pdf",)
# Which reader shows which types (Settings > Behavior > File preview: one's own lists replace these), and what other files get: nothing, or a window saying No preview.
READERS = {"picture": PICTURES, "text": TEXTS, "document": DOCUMENTS}
OTHER = ["say"]


def reader_for(ext: str) -> str | None:
    ext = ext.lower().lstrip(".")
    return next((r for r, exts in READERS.items() if ext in exts), None)


def set_readers(settings: dict) -> None:
    """From the settings: preview_picture, preview_text, preview_document (extensions, space separated) and preview_other (nothing or say)."""
    for r, default in (("picture", PICTURES), ("text", TEXTS), ("document", DOCUMENTS)):
        own = settings.get(f"preview_{r}")
        READERS[r] = tuple(own.replace(",", " ").lower().split()) if isinstance(own, str) and own.strip() else default
    OTHER[0] = settings.get("preview_other") or "say"

_pages: dict[tuple, int] = {}


def _pdf(path: str):
    from PySide6.QtPdf import QPdfDocument

    doc = QPdfDocument()
    doc.load(path)
    return doc


def pdf_pages(path: str) -> int | None:
    """A PDF's page count (kept until the file changes), or None."""
    p = Path(path)
    try:
        key = (str(p), p.stat().st_mtime, p.stat().st_size)
    except OSError:
        return None
    if key not in _pages:
        doc = _pdf(path)
        n = doc.pageCount()
        doc.close()
        _pages[key] = n if n > 0 else None
    return _pages[key]


def pdf_page_image(path: str, page: int, size: QSize) -> QImage | None:
    """One page of a PDF drawn to fit `size`."""
    doc = _pdf(path)
    if doc.pageCount() <= page:
        return None
    ps = doc.pagePointSize(page)
    fitted = QSize(int(ps.width()), int(ps.height())).scaled(size, Qt.KeepAspectRatio)
    img = doc.render(page, fitted)
    doc.close()
    # PDFium draws on transparency: Put the page on white paper.
    from PySide6.QtGui import QPainter

    paper = QImage(img.size(), QImage.Format_RGB32)
    paper.fill(Qt.white)
    painter = QPainter(paper)
    painter.drawImage(0, 0, img)
    painter.end()
    return paper


class PreviewWindow(QDialog):
    """The look itself: one file, or the files of its folder in turn (Up and Down go to the neighbours)."""

    def __init__(self, path: str, neighbours: list[str] | None = None, parent=None) -> None:
        super().__init__(parent)
        self.resize(820, 640)
        self._files = neighbours or [path]
        self._at = self._files.index(path) if path in self._files else 0
        self._page = 0
        self.view = QLabel()
        self.view.setAlignment(Qt.AlignCenter)
        self.view.setMinimumSize(200, 200)
        self.text = QPlainTextEdit()
        self.text.setReadOnly(True)
        self.stack = QStackedWidget()
        self.stack.addWidget(self.view)
        self.stack.addWidget(self.text)
        self.prev_btn, self.next_btn = QPushButton("◀"), QPushButton("▶")
        self.prev_btn.setToolTip("Previous page (←)")
        self.next_btn.setToolTip("Next page (→)")
        self.prev_btn.clicked.connect(lambda: self._turn(-1))
        self.next_btn.clicked.connect(lambda: self._turn(1))
        self.where = QLabel()
        bar = QHBoxLayout()
        bar.addWidget(self.prev_btn)
        bar.addWidget(self.where, 1, Qt.AlignCenter)
        bar.addWidget(self.next_btn)
        lay = QVBoxLayout(self)
        lay.addWidget(self.stack, 1)
        lay.addLayout(bar)
        for keys, fn in (("Left", lambda: self._turn(-1)), ("Right", lambda: self._turn(1)), ("Up", lambda: self._step(-1)),
                         ("Down", lambda: self._step(1)), ("Space", self.accept), ("Escape", self.accept)):
            QShortcut(QKeySequence(keys), self, activated=fn)
        # The file shown is watched: replaced by a copy, or changed by another program, it is shown again; gone, the title says so.
        from PySide6.QtCore import QFileSystemWatcher, QTimer

        self._watch = QFileSystemWatcher(self)
        self._again = QTimer(self, singleShot=True, interval=300)  # a copy writes in bursts: shown once it settles
        self._again.timeout.connect(self._reshow)
        self._watch.fileChanged.connect(lambda _p: self._again.start())
        self._show()

    def _reshow(self) -> None:
        if Path(self._path()).exists():
            self._show()
        else:
            self.setWindowTitle(Path(self._path()).name + " (gone)")

    def _path(self) -> str:
        return self._files[self._at]

    def _step(self, k: int) -> None:
        self._at = max(0, min(len(self._files) - 1, self._at + k))
        self._page = 0
        self._show()

    def _turn(self, k: int) -> None:
        n = pdf_pages(self._path()) if Path(self._path()).suffix.lower() == ".pdf" else None
        if n:
            self._page = max(0, min(n - 1, self._page + k))
            self._show()

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        self._show()

    def _show(self) -> None:
        p = Path(self._path())
        if hasattr(self, "_watch"):
            gone = self._watch.files()
            if gone:
                self._watch.removePaths(gone)
            if p.exists():
                self._watch.addPath(str(p))
        ext = p.suffix.lower().lstrip(".")
        self.setWindowTitle(p.name)
        room = self.view.size() if self.view.width() > 50 else QSize(780, 560)
        paged = False
        kind = reader_for(ext)
        if kind == "picture":
            pix = QPixmap(str(p))
            self.view.setPixmap(pix.scaled(room, Qt.KeepAspectRatio, Qt.SmoothTransformation) if not pix.isNull() else QPixmap())
            self.stack.setCurrentWidget(self.view)
            from .i18n import digits

            self.where.setText(digits(f"{pix.width()} × {pix.height()}") if not pix.isNull() else "")
        elif kind == "document":
            n = pdf_pages(str(p)) or 0
            img = pdf_page_image(str(p), self._page, room) if n else None
            self.view.setPixmap(QPixmap.fromImage(img) if img is not None else QPixmap())
            self.stack.setCurrentWidget(self.view)
            self.where.setText(f"Page {self._page + 1} of {n}" if n else "No pages")
            paged = n > 1
        elif kind == "text":
            try:
                raw = p.read_bytes()[:800_000]
                enc = "utf-16" if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else "utf-8-sig"
                self.text.setPlainText(raw.decode(enc, errors="replace")[:400_000])
            except PermissionError:
                self.text.setPlainText("No access: Windows keeps this file to itself (in use, or protected).")
            except OSError as exc:
                self.text.setPlainText(f"Not readable: {exc.strerror or exc}")
            self.stack.setCurrentWidget(self.text)
            self.where.setText("")
        else:
            self.view.setPixmap(QPixmap())
            from .i18n import t as _t

            self.view.setText(_t("No preview"))
            self.stack.setCurrentWidget(self.view)
            self.where.setText("")
        self.prev_btn.setVisible(paged)
        self.next_btn.setVisible(paged)


def document_author(path: str) -> str:
    """The author an Office (docx, xlsx, pptx) or OpenDocument (odt, ods, odp) file records in its properties; "" when none."""
    import re
    import zipfile

    low = path.lower()
    try:
        with zipfile.ZipFile(path) as z:
            if low.endswith((".docx", ".xlsx", ".pptx")):
                xml = z.read("docProps/core.xml").decode("utf-8", "replace")
                m = re.search(r"<dc:creator>(.*?)</dc:creator>", xml, re.DOTALL)
            elif low.endswith((".odt", ".ods", ".odp")):
                xml = z.read("meta.xml").decode("utf-8", "replace")
                m = re.search(r"<(?:meta:initial-creator|dc:creator)>(.*?)</", xml, re.DOTALL)
            else:
                return ""
    except (OSError, KeyError, zipfile.BadZipFile):
        return ""
    return m.group(1).strip() if m else ""

