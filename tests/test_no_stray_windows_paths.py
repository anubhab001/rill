"""Every way of opening a window or a pane shows no widget as a parentless window of its own (new tab, new window, private window, split, themes, a status line in a window of its own, dialogs)."""
import sys
import time

from PySide6.QtCore import QEvent, QObject, QStandardPaths


def test_no_parentless_window_on_any_path(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication, QDialog

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "a.txt").write_text("a")
    seen = []

    class Spy(QObject):
        def eventFilter(self, obj, event):  # noqa: N802 - Qt override
            if event.type() == QEvent.Show and obj.isWidgetType() and obj.isWindow() and not isinstance(obj, MainWindow) and obj.parentWidget() is None:
                seen.append((phase[0], type(obj).__name__, obj.windowTitle()))
            return False

    def pump(n=30):
        for _ in range(n):
            app.processEvents()
            app.sendPostedEvents(None, QEvent.DeferredDelete)
            time.sleep(0.01)

    phase = ["start"]
    spy = Spy()
    app.installEventFilter(spy)
    windows = []
    try:
        w = MainWindow(str(tmp_path))
        w.show()
        windows.append(w)
        pump(40)
        steps = [
            ("theme", lambda: w._set_theme("Glass")),
            ("theme", lambda: w._set_theme("Basic Light")),
            ("new tab", lambda: w._open_new_tab(str(tmp_path))),
            ("split", lambda: w._split_tab()),
            ("new window", lambda: windows.append(w._open_new_window())),
            ("new private window", lambda: windows.append(w._open_new_window(private=True))),
            ("status in own window", lambda: w._active_view().status.toggle_detached()),
            ("status back", lambda: w._active_view().status.toggle_detached()),
        ]
        orig = QDialog.exec
        QDialog.exec = lambda self: (self.show(), self.close(), 0)[2]
        try:
            steps += [("layout dialog", w._layout), ("transparency dialog", w._transparency)]
            for name, fn in steps:
                phase[0] = name
                fn()
                pump()
        finally:
            QDialog.exec = orig
    finally:
        app.removeEventFilter(spy)
        for win in windows:
            win._closing = True
            win.close()
    assert seen == []
