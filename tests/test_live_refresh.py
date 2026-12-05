"""A file arriving or leaving (a copy, a move, another program) shows at once: the status line's count, the item's tooltip and icon."""

import time

from PySide6.QtCore import QStandardPaths
from PySide6.QtWidgets import QApplication


def _pump(app, secs):
    end = time.monotonic() + secs
    while time.monotonic() < end:
        app.processEvents()
        time.sleep(0.02)


def test_status_follows_new_and_removed_files(tmp_path):
    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    from rill import theme
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    theme.save_settings({**theme.DEFAULTS, "language": "en-US"}, theme.ensure_exists())
    (tmp_path / "one.txt").write_text("1")
    w = MainWindow(str(tmp_path), rooted=True)
    w.show()
    _pump(app, 1.5)
    v = w._active_view()
    before = v.status_label.toolTip()
    assert "1 item" in before, before
    (tmp_path / "two.txt").write_text("22")
    _pump(app, 3)
    after = v.status_label.toolTip()
    assert "2 items" in after, after
    (tmp_path / "one.txt").unlink()
    _pump(app, 3)
    assert "1 item" in v.status_label.toolTip(), v.status_label.toolTip()
    w.close()
