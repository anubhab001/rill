"""Location bar: completion of folders, Ctrl+L toggling, Esc going back."""

import os

from rill import location
from tests.ui30 import close_window, open_window, settle


def test_folders_complete_from_what_is_typed(tmp_path):
    for n in ("Alpha", "alps", "Beta", ".hidden"):
        (tmp_path / n).mkdir()
    (tmp_path / "alpha.txt").write_text("x")
    base = str(tmp_path) + os.sep
    got = location.complete(base + "al")
    assert [os.path.basename(g.rstrip(os.sep + "/")) for g in got] == (["Alpha", "alps"] if os.name == "nt" else ["alps"])
    assert all(g.endswith(os.sep) for g in got) and all(g.startswith(base) for g in got)
    allof = [os.path.basename(g.rstrip(os.sep + "/")) for g in location.complete(base)]
    assert allof == ["Alpha", "alps", "Beta"]  # no files, no hidden names until a dot is typed
    assert [os.path.basename(g.rstrip(os.sep + "/")) for g in location.complete(base + ".")] == [".hidden"]
    assert len(location.complete(base, limit=2)) == 2
    assert location.complete("") == [] and location.complete("ssh://host/x") == [] and location.complete(base + "zzz") == []


def test_ctrl_l_goes_in_and_out(tmp_path):
    app, w = open_window(tmp_path)
    try:
        v = w._active_view()
        bar = v.address_bar
        left = []
        bar.leave.connect(lambda: left.append(1))
        bar.toggle_editing()
        assert bar.currentWidget() is bar.edit
        bar.edit.setFocus()
        settle(app)
        bar.toggle_editing()
        assert bar.currentWidget() is bar.crumbs and left == [1]
        assert bar._completer.limit == 12 and bar._completer.timer.interval() >= 0
    finally:
        close_window(w)


def test_esc_goes_back_to_the_list(tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtTest import QTest
    from PySide6.QtWidgets import QApplication

    from rill.addressbar import AddressBar

    QApplication.instance() or QApplication([])
    bar = AddressBar()
    bar.setText(str(tmp_path))
    left = []
    bar.leave.connect(lambda: left.append(1))
    bar.start_editing()
    QTest.keyClick(bar.edit, Qt.Key_Escape)
    assert bar.currentWidget() is bar.crumbs and left == [1]
