"""A window on a folder, for the tests of Rill 30 (off screen)."""

import sys
import time

from PySide6.QtCore import QStandardPaths


def settle(app, n=30):
    for _ in range(n):
        app.processEvents()
        time.sleep(0.01)


def open_window(folder):
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    w = MainWindow(str(folder))
    w.show()
    settle(app, 40)
    return app, w


def close_window(w):
    w._closing = True
    w.close()


def visible_names(view, folder):
    """The names shown in the column of `folder`."""
    from pathlib import Path

    from PySide6.QtWidgets import QListView

    for lst in view.columns.findChildren(QListView):
        root = lst.rootIndex()
        if lst.model() is not None and root.isValid() and Path(view.model.filePath(root)) == Path(folder):
            return sorted(view.model.fileName(view.model.index(r, 0, root)) for r in range(view.model.rowCount(root)) if not lst.isRowHidden(r))
    raise AssertionError(f"no column of {folder}")
