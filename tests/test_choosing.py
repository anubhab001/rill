import sys
import time

from PySide6.QtCore import QStandardPaths


def test_choose_all_where_and_counts(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    for name in ("a.txt", "b.txt", "c.txt"):
        (tmp_path / name).write_text(name)
    (tmp_path / "sub").mkdir()
    w = MainWindow(str(tmp_path))
    w.show()
    for _ in range(40):
        app.processEvents()
        time.sleep(0.02)
    v = w._active_view()
    v.navigate(str(tmp_path / "a.txt"))
    for _ in range(40):
        app.processEvents()
        time.sleep(0.02)
    assert v.chosen_paths() == [str(tmp_path / "a.txt").replace("\\", "/")]
    v.choose_where(str(tmp_path / "b.txt").replace("\\", "/"), "after")
    names = sorted(p.split("/")[-1] for p in v.chosen_paths())
    assert names == ["b.txt", "c.txt"]
    assert "2 selected (2 TXT)" in v.status_label.toolTip() or "2 selected" in v.status_label.toolTip()
    w._closing = True
    w.close()


def test_rightmost_tab_closes() -> None:
    from PySide6.QtWidgets import QApplication, QTabBar

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    w = MainWindow()
    w.show()
    w._open_new_tab(str(__import__("pathlib").Path.home()))
    for _ in range(20):
        app.processEvents()
    assert w._n_tabs() == 2
    from PySide6.QtWidgets import QToolButton

    # The tab's own buttons: Move out, then Close.
    w.tabs.tabBar().tabButton(1, QTabBar.RightSide).findChildren(QToolButton)[1].click()
    for _ in range(20):
        app.processEvents()
    assert w._n_tabs() == 1
    w._closing = True
    w.close()






def test_choosing_folders_opens_no_branch(tmp_path) -> None:
    """Branches are parked: two folders chosen (Ctrl+click, or with Alt) only choose them, for copying and the like."""
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    for name in ("one", "two"):
        (tmp_path / name).mkdir()
    w = MainWindow(str(tmp_path))
    for _ in range(20):
        app.processEvents()
    v = w._active_view()
    v.chosen_paths = lambda: [str(tmp_path / "one"), str(tmp_path / "two")]
    for armed in (False, True):
        v._split_armed = armed
        v._split_for_choice()
        assert getattr(v, "_auto_branches", {}) == {} and v._branches == []


def test_down_only_when_up_left_a_folder(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "a" / "b").mkdir(parents=True)
    w = MainWindow(str(tmp_path / "a" / "b"))
    for _ in range(20):
        app.processEvents()
    v = w._active_view()
    w._update_nav_actions()
    assert not w.down_action.isEnabled()  # nothing to go back down into yet
    v.navigate_up()
    for _ in range(10):
        app.processEvents()
    w._update_nav_actions()
    assert w.down_action.isEnabled()
    v.navigate_down()
    for _ in range(10):
        app.processEvents()
    w._update_nav_actions()
    assert not w.down_action.isEnabled()


def test_closing_a_busy_tab_keeps_copies_going(tmp_path) -> None:
    import shiboken6
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    for name in ("one", "two"):
        (tmp_path / name).mkdir()

    def pump(seconds=0.3):
        t0 = time.time()
        while time.time() - t0 < seconds:
            app.processEvents()
            time.sleep(0.02)

    for _ in (0,):
        w = MainWindow(str(tmp_path / "one"))
        w.show()
        w._open_new_tab(str(tmp_path / "two"))
        pump()
        view = w.tabs.widget(1)
        running = {"on": True}
        view.busy = lambda: running["on"]  # a copy still running
        stopped = []
        view.stop_work = lambda: stopped.append(1)
        w._close_tab(1)
        pump()
        assert w._n_tabs() == 1
        assert not stopped and view.status._window is not None and view.status._window.isVisible()  # goes on in a window of its own
        running["on"] = False
        view.status._window.reject()  # the copy ended; its window closed
        pump(1.5)
        assert stopped and (not shiboken6.isValid(view) or view not in w.__dict__.get("_apart", []))
        w._closing = True
        w.close()


def test_closing_a_busy_split_keeps_copies_going(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    w = MainWindow(str(tmp_path))
    w.show()
    for _ in range(20):
        app.processEvents()
    w._split_tab()
    for _ in range(20):
        app.processEvents()
    view = w._active_view() if getattr(w._active_view(), "twin", None) else w.tabs.widget(0)
    host = view if getattr(view, "twin", None) else getattr(view, "host", view)
    twin = host.twin
    twin.busy = lambda: True
    stopped = []
    twin.stop_work = lambda: stopped.append(1)
    host.unsplit()
    for _ in range(20):
        app.processEvents()
    assert host.twin is None and not stopped and twin in w.__dict__.get("_apart", []) and twin.status._window is not None


def test_section_dragged_out_and_back(tmp_path) -> None:
    from PySide6.QtCore import QEvent, QPointF
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow
    from PySide6.QtCore import Qt

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    w = MainWindow(str(tmp_path))
    w.resize(1000, 700)
    w.show()
    for _ in range(30):
        app.processEvents()
    pane = w.sidebar
    sec = pane.favorites
    title = sec.title

    def mouse(widget, kind, global_point, button=Qt.LeftButton):
        local = widget.mapFromGlobal(global_point)
        ev = QMouseEvent(kind, QPointF(local), QPointF(global_point), button, button if kind != QEvent.MouseButtonRelease else Qt.NoButton, Qt.NoModifier)
        app.sendEvent(widget, ev)

    start = title.mapToGlobal(title.rect().center())
    outside = w.mapToGlobal(w.rect().center()) + __import__("PySide6.QtCore", fromlist=["QPoint"]).QPoint(200, 0)
    mouse(title, QEvent.MouseButtonPress, start)
    mouse(title, QEvent.MouseButtonRelease, outside)
    for _ in range(10):
        app.processEvents()
    assert pane.indexOf(sec) < 0  # out of the pane, as a panel
    panel = sec.parentWidget()
    head = panel.title
    p0 = head.mapToGlobal(head.rect().center())
    back = pane.mapToGlobal(pane.rect().center())
    mouse(head, QEvent.MouseButtonPress, p0)
    mouse(head, QEvent.MouseButtonRelease, back)
    for _ in range(10):
        app.processEvents()
    assert pane.indexOf(sec) >= 0  # back in the pane


def test_close_next_and_previous_tabs(tmp_path):
    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    w = MainWindow(str(tmp_path), rooted=True)
    for _ in range(4):
        w._open_new_tab(str(tmp_path))
    middle = w.tabs.widget(2)
    w._close_side(2, after=True)
    assert w._n_tabs() == 3 and w.tabs.widget(2) is middle
    w._close_side(2, after=False)
    assert w._n_tabs() == 1 and w.tabs.widget(0) is middle
    w.close()


def test_new_tab_place(tmp_path):
    from PySide6.QtCore import QDir, QStandardPaths
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    from rill import theme
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    w = MainWindow(str(tmp_path), rooted=True)
    w._settings["new_tab_opens"] = "same"
    assert w._new_tab_place() == w._active_view().current_folder_path()
    w._settings["new_tab_opens"] = "home"
    assert w._new_tab_place() == QDir.homePath()
    w._settings.update({"new_tab_opens": "folder", "new_tab_folder": str(tmp_path)})
    assert w._new_tab_place() == str(tmp_path)
    w.close()
    assert theme.load_settings().get("closed_windows"), "closed window remembered for after a restart"

