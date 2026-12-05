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
