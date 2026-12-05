"""Ctrl+wheel scales the whole tab (both halves of a split); Ctrl+Shift+wheel every tab of the window."""

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication


def test_zoom_tab_and_window(tmp_path):
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    from rill import theme
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    theme.save_settings({**theme.DEFAULTS, "icon_size": 24}, theme.ensure_exists())
    w = MainWindow(str(tmp_path), rooted=True)
    w._open_new_tab(str(tmp_path))
    w.tabs.setCurrentIndex(0)
    v = w._active_view()
    w._split_tab()
    app.processEvents()
    twin = v.twin
    assert twin is not None
    v.zoom(1, cascade=v.columns)  # Ctrl+wheel up over one half
    assert v.columns.icon_px == twin.columns.icon_px == 32
    other = w.tabs.widget(1)
    assert other.columns.icon_px == 24  # another tab keeps its own
    v.zoom_window(1)
    assert all(x.columns.icon_px == 48 for x in w._each_view())
    assert theme.load_settings().get("icon_size") == 24  # a wheel does not change the default
    w.close()
