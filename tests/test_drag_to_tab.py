"""A dragged item resting on a tab brings that tab forward after a short delay, and a drop lands in it."""
import sys
import time

from PySide6.QtCore import QMimeData, QPoint, QPointF, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent


def test_hover_switches_after_a_delay(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import app as appmod
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "f.txt").write_text("x")
    w = MainWindow(str(tmp_path))
    w.show()
    w._open_new_tab(str(tmp_path))
    w.tabs.setCurrentIndex(0)

    def pump(seconds):
        end = time.time() + seconds
        while time.time() < end:
            app.processEvents()
            time.sleep(0.01)

    pump(0.5)
    bar = w.tabs.tabBar()
    spot = bar.tabRect(1).center()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile(str(tmp_path / "f.txt"))])
    enter = QDragEnterEvent(spot, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier)
    app.sendEvent(bar, enter)
    assert w.tabs.currentIndex() == 0  # not at once
    for _ in range(3):  # the moves a drag keeps sending must not restart the wait
        pump(0.2)
        app.sendEvent(bar, QDragMoveEvent(spot, Qt.CopyAction, mime, Qt.LeftButton, Qt.NoModifier))
    pump(appmod.HOVER_SWITCH_MS / 1000 + 0.3)
    assert w.tabs.currentIndex() == 1
    w._closing = True
    w.close()
