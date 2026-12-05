import sys

from PySide6.QtCore import QDir
from PySide6.QtWidgets import QApplication


def _names(m, root):
    return [m.fileName(m.index(r, 0, root)) for r in range(m.rowCount(root))]


def test_sort_by_pattern_and_bookmark(tmp_path):
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.file_view import _DirectoryArrowDelegate
    from rill.filemodel import PATTERN, FileModel, natural

    assert natural("file2") < natural("file10")
    for n in ("report_v10.txt", "report_v2.txt", "notes.txt", "a_v1.txt"):
        (tmp_path / n).write_text("x")
    m = FileModel()
    m.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot)
    m.setRootPath(str(tmp_path))
    for _ in range(400):
        app.processEvents()
        if m.rowCount(m.index(str(tmp_path))) == 4:
            break
    PATTERN[0] = r"_v(\d+)"
    m.sort_by("regex")
    root = m.index(str(tmp_path))
    assert _names(m, root) == ["a_v1.txt", "report_v2.txt", "report_v10.txt", "notes.txt"]
    import os

    _DirectoryArrowDelegate.badge_names = {os.path.normcase(os.path.normpath(str(tmp_path / "notes.txt"))): ["Red"]}
    m.sort_by("bookmark")
    assert _names(m, m.index(str(tmp_path)))[0] == "notes.txt"
    assert m.filePath(m.index(str(tmp_path / "notes.txt"))).endswith("notes.txt")
    _DirectoryArrowDelegate.badge_names = {}
    PATTERN[0] = ""


def test_hiding_by_name_and_type(tmp_path):
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.filemodel import FileModel

    for n in ("keep.txt", "debug.log", "Report.pdf", "tempfile.txt"):
        (tmp_path / n).write_text("x")
    m = FileModel()
    m.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot)
    m.setRootPath(str(tmp_path))
    for _ in range(400):
        app.processEvents()
        if m.rowCount(m.index(str(tmp_path))) == 4:
            break
    m.set_hiding(["*.log", "report", "temp*"], False)
    assert _names(m, m.index(str(tmp_path))) == ["keep.txt"] or sorted(_names(m, m.index(str(tmp_path)))) == ["keep.txt"]
    m.set_hiding(["*.log", "report", "temp*"], True)  # Hidden item shown: back
    assert len(_names(m, m.index(str(tmp_path)))) == 4
    m.set_hiding([], False)
