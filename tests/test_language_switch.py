"""A language change retranslates every visible text at once (no hover needed): after Bengali and back to English, no Bengali letter remains in a visible widget, and the other way round no English heading of the Place pane."""
import re
import sys

from PySide6.QtCore import QStandardPaths

BN = re.compile("[ঀ-৿]")


def _window(tmp_path):
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "a").mkdir()
    T.save_settings({"theme": "Basic Light", "session": None, "at_start": "home", "language": "en-US"})
    T.apply_theme(app, "Basic Light")
    w = MainWindow(str(tmp_path / "a"))
    w.show()
    w._settings["confirm_close"] = False
    app.processEvents()
    return app, w


def _texts(app):
    """(widget class, kind, text) of every visible widget, menu bar and toolbar action."""
    from PySide6.QtWidgets import QAbstractButton, QComboBox, QGroupBox, QLabel, QLineEdit, QMenuBar, QTabBar, QToolBar

    out = []
    for w in app.allWidgets():
        if not w.isVisible() or w.property("no_tr"):
            continue
        name = type(w).__name__
        if w.toolTip():
            out.append((name, "tip", w.toolTip()))
        if w.isWindow() and w.windowTitle():
            out.append((name, "title", w.windowTitle()))
        if isinstance(w, (QLabel, QAbstractButton)) and w.text():
            out.append((name, "text", w.text()))
        if isinstance(w, QGroupBox):
            out.append((name, "text", w.title()))
        if isinstance(w, QLineEdit):
            out.append((name, "placeholder", w.placeholderText()))
        if isinstance(w, QTabBar) and not (w.parentWidget() and w.parentWidget().property("folder_tabs")):
            out += [(name, "tab", w.tabText(i)) for i in range(w.count())]
        if isinstance(w, QComboBox) and not w.isEditable():
            out += [(name, "item", w.itemText(i)) for i in range(w.count())]
        if isinstance(w, (QMenuBar, QToolBar)):
            for a in w.actions():
                if a.property("no_tr"):
                    continue
                out.append((name, "action", a.text()))
                if a.toolTip() and a.toolTip() != a.text():
                    out.append((name, "action tip", a.toolTip()))
    return out


def _bengali(app):
    return [(n, k, t) for n, k, t in _texts(app) if BN.search(t)]


def test_back_to_english_leaves_no_bengali(tmp_path) -> None:
    app, w = _window(tmp_path)
    assert _bengali(app) == []
    w._set_language("bn")
    app.processEvents()
    assert _bengali(app), "Bengali shows"
    w._set_language("en-US")
    app.processEvents()
    left = _bengali(app)
    assert left == [], left


def test_place_headings_follow_the_language_at_once(tmp_path) -> None:
    app, w = _window(tmp_path)
    w._set_language("bn")
    app.processEvents()
    heads = [s.title.text() for s in w.sidebar.sections()]
    assert heads and all(BN.search(h) for h in heads if h.strip("▸▾ ") not in ("",)), heads
    w._set_language("en-US")
    app.processEvents()
    heads = [s.title.text() for s in w.sidebar.sections()]
    assert not any(BN.search(h) for h in heads), heads
    assert any("Library" in h for h in heads)


def test_every_window_and_the_settings_dialog_path(tmp_path) -> None:
    from rill.options import _Dialog

    app, w = _window(tmp_path)
    (tmp_path / "b").mkdir()
    w2 = type(w)(str(tmp_path / "b"))
    w2.show()
    w2._settings["confirm_close"] = False
    app.processEvents()
    d = _Dialog("Test", w._settings, lambda *a, **k: None, ["language"], w)
    d._set("language", "bn")
    app.processEvents()
    assert all(BN.search(s.title.text()) for win in (w, w2) for s in win.sidebar.sections()), "every window's headings"
    d._set("language", "en-US")
    app.processEvents()
    for win in (w, w2):
        assert not any(BN.search(s.title.text()) for s in win.sidebar.sections())
    assert _bengali(app) == []
