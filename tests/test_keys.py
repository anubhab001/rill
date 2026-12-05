"""Keys: every key Help lists is registered, every registered key is listed, none is claimed twice in one context (a key claimed twice works nowhere), menus and tooltips show the keys that work, and no key destroys data without a question."""
import collections
import sys

import pytest
from PySide6.QtCore import QStandardPaths


def _norm(k: str) -> str:
    from PySide6.QtGui import QKeySequence

    return QKeySequence(k.replace("Enter", "Return")).toString().replace("Return", "Enter")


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
    app.processEvents()
    yield w
    w._closing = True
    w.close()


def _registered(root, raw=False):
    """(key, scope) for each registration under `root`: scope is the widget class that owns it (window-wide ones are 'window')."""
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QAction, QShortcut

    rows = []
    for s in root.findChildren(QShortcut):
        if not s.isEnabled():
            continue
        scope = "window" if s.context() == Qt.WindowShortcut else type(s.parent()).__name__
        rows.append(((s.key().toString() if raw else _norm(s.key().toString())), scope))
    for a in root.findChildren(QAction):
        for k in a.shortcuts():
            rows.append(((k.toString() if raw else _norm(k.toString())), "window" if a.shortcutContext() == Qt.WindowShortcut else "action"))
    return rows


def test_no_key_twice_in_one_context(window) -> None:
    rows = _registered(window, raw=True)
    window_keys = [k for k, scope in rows if scope == "window"]
    assert {k: n for k, n in collections.Counter(window_keys).items() if n > 1} == {}
    by_scope = collections.defaultdict(list)
    for k, scope in rows:
        if scope != "window":
            by_scope[scope].append(k)
    for scope, keys in by_scope.items():
        assert {k: n for k, n in collections.Counter(keys).items() if n > 1} == {}, scope
        # A tab's key is also active under the window's keys: a clash cancels both
        assert set(keys) & set(window_keys) == set(), (scope, set(keys) & set(window_keys))


def test_help_keys_registered_and_every_key_listed(window) -> None:
    from PySide6.QtGui import QKeySequence

    from rill.keys import KEYS

    reg = {k for k, _ in _registered(window)}
    skip = ("Letter", "Up", "Down", "Home", "End", "Left", "Right", "Enter", "Tab", "Shift+Tab", "Esc", "Space", "Ctrl+Wheel")
    listed, missing = set(), []
    for group, rows in KEYS:
        for keys, _what in rows:
            for k in (x.strip() for x in keys.split(", ")):
                listed.add(_norm(k))
                if group not in ("Moving", "Files", "Tab and window", "View") or k in skip or "..." in k or "Arrow" in k or k[:1].isdigit() or k.endswith("Letter") or "Wheel" in k:
                    continue
                if _norm(k) not in reg:
                    missing.append(k)
    assert missing == []
    # Digits and arrows are listed as ranges
    unlisted = [k for k in reg if k not in listed and not k.startswith(("Ctrl+Alt+", "Ctrl+1", "Ctrl+2", "Ctrl+3", "Ctrl+4", "Ctrl+5", "Ctrl+6", "Ctrl+7", "Ctrl+8", "Ctrl+9"))]
    assert unlisted == [], unlisted


def test_menus_show_working_keys(window) -> None:
    from PySide6.QtWidgets import QMenu

    reg = {k for k, _ in _registered(window)}
    shown = []
    for menu in window.menuBar().findChildren(QMenu):
        for a in menu.actions():
            head, tab, keys = a.text().partition("\t")
            if tab:
                shown.append((head, keys))
                assert _norm(keys) in reg, (head, keys)
            for k in a.shortcuts():
                assert _norm(k.toString()) in reg
    assert len(shown) >= 8


def test_toolbar_tooltips_show_keys(window) -> None:
    for a in (window.back_action, window.forward_action, window.up_action, window.bookmark_action):
        assert a.shortcut().toString() in a.toolTip(), a.text()


def test_delete_keys_ask_first(window, tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    from rill.file_view import FileView

    f = tmp_path / "keep.txt"
    f.write_text("x")
    view = window.tabs.currentWidget()
    assert isinstance(view, FileView)
    view.navigate(str(tmp_path))
    QApplication.processEvents()
    view.choose_paths([str(f)]) if hasattr(view, "choose_paths") else None
    view.chosen_paths = lambda: [str(f)]
    view._delete_current(permanent=True)  # Shift+Delete
    QApplication.processEvents()
    assert f.exists()  # asked, not done


def test_terminal_keeps_ctrl_letters_for_the_shell() -> None:
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    from rill.terminal import _Screen

    screen = _Screen()

    def override(key, mods):
        e = QKeyEvent(QEvent.ShortcutOverride, key, mods)
        e.ignore()
        screen.event(e)
        return e.isAccepted()

    assert override(Qt.Key_D, Qt.ControlModifier) and override(Qt.Key_W, Qt.ControlModifier)  # end of input, delete a word
    assert override(Qt.Key_C, Qt.ControlModifier | Qt.ShiftModifier)  # copy
    assert not override(Qt.Key_Left, Qt.AltModifier)  # the window's Back still works
    assert not override(Qt.Key_N, Qt.ControlModifier | Qt.AltModifier)
