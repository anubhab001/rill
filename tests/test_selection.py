"""Selection mode: check boxes show by the setting, Ctrl+Space starts the mode, a click on an item turns it, Enter does too, Esc leaves."""

from PySide6.QtCore import QPoint, QRect, Qt
from PySide6.QtTest import QTest

from rill import selection
from tests.ui30 import close_window, open_window, settle


def test_when_the_box_shows_and_what_a_click_turns():
    row = QRect(0, 0, 200, 24)
    box = selection.box_rect(row)
    assert row.contains(box) and box.width() == selection.BOX
    assert selection.box_rect(row, rtl=True).left() > row.width() // 2
    selection.State.mode, selection.State.boxes = False, "hover"
    assert selection.shown(True, False) and selection.shown(False, True) and not selection.shown(False, False)
    selection.State.boxes = "never"
    assert not selection.shown(True, True)
    selection.State.boxes = "always"
    assert selection.shown(False, False)
    selection.State.boxes = "hover"
    assert selection.clicks_box(row, box.center(), False, True, False) and not selection.clicks_box(row, QPoint(150, 10), False, True, False)
    selection.State.mode = True
    try:
        assert selection.clicks_box(row, QPoint(150, 10), False, False, False)
    finally:
        selection.State.mode = False


def test_the_mode_in_a_window(tmp_path):
    for n in ("a.txt", "b.txt", "c.txt"):
        (tmp_path / n).write_text(n)
    app, w = open_window(tmp_path)
    try:
        v = w._active_view()
        lst = next(l for l in v._lists() if l.rootIndex().isValid() and v.model.filePath(l.rootIndex()).replace("\\", "/") == str(tmp_path).replace("\\", "/"))
        v.toggle_selection_mode()
        assert selection.State.mode
        for name in ("a.txt", "c.txt"):
            idx = v.model.index(str(tmp_path / name))
            QTest.mouseClick(lst.viewport(), Qt.LeftButton, Qt.NoModifier, lst.visualRect(idx).center())
            settle(app, 5)
        assert sorted(p.replace("\\", "/").split("/")[-1] for p in v.chosen_paths()) == ["a.txt", "c.txt"]
        idx = v.model.index(str(tmp_path / "a.txt"))
        QTest.mouseClick(lst.viewport(), Qt.LeftButton, Qt.NoModifier, lst.visualRect(idx).center())
        assert sorted(p.replace("\\", "/").split("/")[-1] for p in v.chosen_paths()) == ["c.txt"]
        v.clear_choice()  # Esc: the mode ends first
        assert not selection.State.mode and len(v.chosen_paths()) == 1
    finally:
        selection.State.mode = False
        close_window(w)
