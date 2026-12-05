"""Nothing flashes up as a window of its own: A widget shown before it has a parent becomes a tiny top-level window for a moment (seen on changing the theme, as every tab is rebuilt)."""
import sys
import time

from PySide6.QtCore import QEvent, QObject, QStandardPaths


def test_no_stray_windows(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "sub").mkdir()
    (tmp_path / "a.txt").write_text("a")
    w = MainWindow(str(tmp_path))
    w.show()

    def pump(n=20):
        for _ in range(n):
            app.processEvents()
            # A deleted tab goes only when the event loop gets to it; without this each theme change leaves its old tabs alive and every later step is slower (50 seconds instead of 3).
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            time.sleep(0.01)

    pump(40)
    seen = []

    class Spy(QObject):
        def eventFilter(self, obj, event):  # noqa: N802 - Qt override
            if event.type() == QEvent.Show and obj.isWidgetType() and obj.isWindow() and obj is not w:
                seen.append(type(obj).__name__)
            return False

    spy = Spy()
    app.installEventFilter(spy)
    try:
        for name in ("Ruby", "Peacock"):
            w._set_theme(name)
            pump()
        w._open_new_tab(str(tmp_path))
        pump()
        w._split_tab()
        pump()
        w._split_tab()
        pump()
        for d in ("ttb", "ltr"):
            w._on_set_cascade_direction(d)
            pump()
    finally:
        app.removeEventFilter(spy)
        w._closing = True
        w.close()
    assert seen == []
