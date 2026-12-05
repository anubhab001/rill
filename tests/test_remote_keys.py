"""The keys of a remote tab clash with no key of the window (a clash makes the press ambiguous: nothing happens)."""
import collections
import sys

import pytest
from PySide6.QtCore import QStandardPaths

pytest.importorskip("paramiko")


def _keys(root, window_wide=False):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction, QShortcut

    def wide(ctx):
        return ctx == Qt.WindowShortcut

    return ([s.key().toString() for s in root.findChildren(QShortcut) if not window_wide or wide(s.context())]
            + [k.toString() for a in root.findChildren(QAction) for k in a.shortcuts() if not window_wide or wide(a.shortcutContext())])


@pytest.fixture
def window():
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    w = MainWindow()
    w.show()
    yield w
    w._closing = True
    w.close()


def test_remote_tab_keys_clash_with_nothing(window, tmp_path) -> None:
    from rill.remote import address, manager as M, view as V

    M.set_manager(M.Manager(tmp_path / "cfg"))
    try:
        v = V.RemoteView(address.Location(host="127.0.0.1", user="u", port=1), "/")
        window.tabs.addTab(v, "r")
        own = _keys(v)
        assert {k: n for k, n in collections.Counter(own).items() if n > 1} == {}
        windowed = set(_keys(window, window_wide=True))
        assert set(own) & windowed == set(), set(own) & windowed
        v._closed = True
    finally:
        M.set_manager(None)


