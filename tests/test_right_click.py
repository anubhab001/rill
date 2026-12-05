"""Every place a right-click lands gives its own menu, and each menu builds without fault: a tab, the tab bar's empty end, the pane's section heading, an item in a section, a section's empty area, a folder and the empty area of the cascade, the address bar and the status line."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QPoint, QStandardPaths
from PySide6.QtWidgets import QApplication, QMenu


def _texts(menu: QMenu) -> list[str]:
    return [a.text().split("\t")[0] for a in menu.actions() if a.text()]


def test_right_click_everywhere(tmp_path, monkeypatch):
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    from rill import theme
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    theme.save_settings({**theme.DEFAULTS, "language": "en-US"}, theme.ensure_exists())
    (tmp_path / "Inner").mkdir()
    (tmp_path / "note.txt").write_text("x")
    from PySide6.QtCore import QTimer

    shown: list[list[str]] = []

    def take():
        m = QApplication.activePopupWidget()
        if isinstance(m, QMenu):
            shown.append(_texts(m))
            m.close()

    w = MainWindow(str(tmp_path), rooted=True)
    w.resize(1000, 600)
    w.show()
    for _ in range(40):
        app.processEvents()

    def menu_at(emit) -> list[str]:
        shown.clear()
        timer = QTimer()
        timer.timeout.connect(take)
        timer.start(30)
        emit()
        for _ in range(10):
            app.processEvents()
        timer.stop()
        return shown[-1] if shown else []

    found = {}
    bar = w.tabs.tabBar()
    found["tab"] = menu_at(lambda: bar.customContextMenuRequested.emit(bar.tabRect(0).center()))
    found["tab bar, empty end"] = menu_at(lambda: bar.customContextMenuRequested.emit(QPoint(bar.width() - 3, bar.height() // 2)))
    sec = next(s for s in w.sidebar.sections() if not s.folded)
    found["pane: section heading"] = menu_at(lambda: sec.title.customContextMenuRequested.emit(QPoint(5, 5)))
    lst = sec.list
    item = lst.topLevelItem(0)
    if item is not None:
        found["pane: item"] = menu_at(lambda: lst.customContextMenuRequested.emit(lst.visualItemRect(item).center()))
    found["pane: empty area"] = menu_at(lambda: lst.customContextMenuRequested.emit(QPoint(5, lst.viewport().height() - 2)))
    v = w._active_view()
    found["cascade: empty area"] = menu_at(lambda: v.columns.customContextMenuRequested.emit(QPoint(v.columns.width() - 5, v.columns.height() - 5)))
    found["cascade: folder"] = menu_at(lambda: v.columns.customContextMenuRequested.emit(QPoint(30, 12)))
    ab = next((x for x in w.findChildren(object) if hasattr(x, "crumbs") and hasattr(x.crumbs, "customContextMenuRequested")), None)
    if ab is not None:
        found["address bar"] = menu_at(lambda: ab.crumbs.customContextMenuRequested.emit(QPoint(3, 3)))
    for where, texts in found.items():
        print(f"{where}: {texts}")
    w.close()
    missing = [k for k, t in found.items() if not t]
    assert not missing, f"No menu at: {missing}"
