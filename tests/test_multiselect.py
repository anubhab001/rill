"""Choosing many: Ctrl+click, Shift+click, Shift+arrows, Ctrl+A, boxes; and the label of a drag."""

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from rill import draghint
from tests.ui30 import close_window, open_window, settle


def names(v):
    return sorted(p.replace("\\", "/").split("/")[-1] for p in v.chosen_paths())


def test_the_ways_of_choosing_many(tmp_path):
    for n in "abcde":
        (tmp_path / f"{n}.txt").write_text(n)
    app, w = open_window(tmp_path)
    try:
        v = w._active_view()
        lst = next(l for l in v._lists() if l.rootIndex().isValid() and v.model.filePath(l.rootIndex()).replace("\\", "/") == str(tmp_path).replace("\\", "/"))
        at = lambda n: lst.visualRect(v.model.index(str(tmp_path / n))).center()
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, Qt.NoModifier, at("a.txt"))
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, Qt.ControlModifier, at("c.txt"))
        assert names(v) == ["a.txt", "c.txt"]
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, Qt.NoModifier, at("b.txt"))
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, Qt.ShiftModifier, at("d.txt"))
        assert names(v) == ["b.txt", "c.txt", "d.txt"]
        QTest.keyClick(lst, Qt.Key_Down, Qt.ShiftModifier)
        settle(app, 5)
        assert names(v) == ["b.txt", "c.txt", "d.txt", "e.txt"]
        v.choose_all_shown()
        assert len(names(v)) == 5
    finally:
        close_window(w)


def test_the_drag_label_says_what_dropping_does():
    assert draghint.words(True, False, True) != draghint.words(True, False, False)
    assert draghint.words(False, True, True) != draghint.words(False, False, True)
    assert len({draghint.words(True, False, True), draghint.words(True, False, False), draghint.words(False, True, True), draghint.words(False, False, True)}) == 4
