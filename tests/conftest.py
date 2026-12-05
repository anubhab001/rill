"""Shared for every test: Windows a test leaves open are closed after it, so they do not pile up (a theme change restyles every open window, and with dozens left over it took minutes); tests never show windows on the screen (off-screen platform)."""

import os

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


@pytest.fixture(autouse=True)
def _silent(monkeypatch):
    """No sound from a test: Windows plays them through the speakers even off screen."""
    from rill import sounds

    monkeypatch.setattr(sounds, "play", lambda *a, **k: None)


@pytest.fixture(autouse=True)
def _dialogs_answer_themselves(monkeypatch):
    """A dialog box in a test takes its accept button at once (a modal box off screen waits for ever)."""
    from PySide6.QtWidgets import QMessageBox

    def answer(box):
        ok = next((b for b in box.buttons() if box.buttonRole(b) == QMessageBox.AcceptRole), None)
        if ok is not None:
            ok.click()
        return 0

    monkeypatch.setattr(QMessageBox, "exec", answer)


@pytest.fixture(autouse=True)
def _close_windows_after():
    yield
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return
    app = QApplication.instance()
    if app is None:
        return
    from rill.app import MainWindow

    for w in [x for x in app.topLevelWidgets() if isinstance(x, MainWindow)]:
        w._closing = True
        w.close()  # closing deletes it (a deleteLater as well deleted it twice and crashed at the end)
    from PySide6.QtCore import QCoreApplication, QEvent

    for _ in range(3):
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)  # deletions run only in an event loop otherwise


def _flush_qt():
    """At the end, the application ended as the app itself ends it (rill.app.shut_down), before Python's own shutdown."""
    try:
        from PySide6.QtWidgets import QApplication
    except ImportError:
        return
    app = QApplication.instance()
    if app is not None:
        from rill.app import shut_down

        shut_down(app)


@pytest.hookimpl(trylast=True)
def pytest_sessionfinish(session, exitstatus):
    _flush_qt()
