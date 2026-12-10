"""Opening remote tabs and windows back to back shows nothing as a small window of its own (a status line set up before it had a parent did)."""
import pytest

pytest.importorskip("paramiko")

from test_remote_view import pump, setup, _open  # noqa: E402,F401


def test_no_stray_window_while_remote_places_open(setup) -> None:
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import QApplication

    from rill.app import MainWindow
    from rill.remote import window as rw
    from rill.remote.address import Location

    w, server, root, local, mgr = setup
    seen = []

    class Spy(QObject):
        def eventFilter(self, obj, event):  # noqa: N802 - Qt override
            if event.type() == QEvent.Show and obj.isWidgetType() and obj.isWindow() and not isinstance(obj, MainWindow):
                seen.append(type(obj).__name__)
            return False

    spy = Spy()
    app = QApplication.instance()
    app.installEventFilter(spy)
    try:
        for _ in range(2):
            rw.open_tab(w, Location(host="127.0.0.1", user=server.user, port=server.port, folder="/"))
            rw.open_window(w, Location(host="127.0.0.1", user=server.user, port=server.port, folder="/"))
            pump(lambda: False, 0.4)
    finally:
        app.removeEventFilter(spy)
    assert seen == []
