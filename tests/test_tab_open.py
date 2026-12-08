"""Opening a tab shows no window of its own (a widget shown before it has a parent flickers as a small window), in several themes."""
import sys
import time

import pytest
from PySide6.QtCore import QEvent, QObject, QStandardPaths


@pytest.mark.parametrize("theme_name", ["Basic Light", "Peacock", "Neon"])
def test_a_new_tab_shows_no_top_level_window(tmp_path, theme_name) -> None:
    from PySide6.QtWidgets import QApplication, QWidget

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "a").mkdir()
    (tmp_path / "b").mkdir()
    T.save_settings({"theme": theme_name, "session": None, "at_start": "home"})
    T.apply_theme(app, theme_name)
    w = MainWindow(str(tmp_path / "a"))
    w.show()

    def pump(seconds=0.4):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)

    pump(0.6)
    shown = []

    class Watch(QObject):
        def eventFilter(self, obj, event):  # noqa: N802 - Qt override
            if event.type() == QEvent.Show and isinstance(obj, QWidget) and obj.isWindow() and obj is not w:
                shown.append(type(obj).__name__)
            return False

    watch = Watch()
    app.installEventFilter(watch)
    w._open_new_tab(str(tmp_path / "b"))
    pump(0.6)
    app.removeEventFilter(watch)
    w._settings["confirm_close"] = False  # closing asks nothing here
    assert shown == []


def test_the_menu_of_the_new_tab_button_does_not_come_up_after_a_click(tmp_path, monkeypatch) -> None:
    """The three choices appear after the pointer rests on the button; a click on it opens a tab and the menu must not follow it a moment later (a small window that flickered)."""
    from PySide6.QtCore import QEvent, QPoint, Qt
    from PySide6.QtGui import QMouseEvent
    from PySide6.QtWidgets import QApplication, QToolButton

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    T.save_settings({"session": None, "at_start": "home"})
    w = MainWindow(str(tmp_path))
    w._one_button = True
    asked = []
    monkeypatch.setattr(w, "_stack_menu", lambda: asked.append(1))
    monkeypatch.setattr(QToolButton, "underMouse", lambda self: True)
    button = w._new_tab_button

    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)

    w.eventFilter(button, QEvent(QEvent.Enter))
    press = QMouseEvent(QEvent.MouseButtonPress, QPoint(3, 3), Qt.LeftButton, Qt.LeftButton, Qt.NoModifier)
    w.eventFilter(button, press)
    pump(0.6)
    assert asked == []  # clicked before the pointer had rested
    w.eventFilter(button, QEvent(QEvent.Enter))
    pump(0.6)
    assert asked == [1]  # rested: the menu comes
    w._settings["confirm_close"] = False
