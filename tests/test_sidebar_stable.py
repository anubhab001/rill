"""Folding or expanding the Library section changes the Place pane once: no flicker, no jump up and down, and the same state comes back to the same sizes."""
import sys
import time

from PySide6.QtCore import QEvent, QObject, QStandardPaths


def _window(tmp_path):
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "a").mkdir()
    T.save_settings({"theme": "Basic Light", "session": None, "at_start": "home"})
    T.apply_theme(app, "Basic Light")
    w = MainWindow(str(tmp_path / "a"))
    w._settings["confirm_close"] = False
    w.resize(1100, 760)
    w.show()
    pump(app, 0.8)
    return app, w


def pump(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


class Rec(QObject):
    def __init__(self):
        super().__init__()
        self.log = {}

    def eventFilter(self, obj, event):  # noqa: N802
        if event.type() in (QEvent.Resize, QEvent.Move) and hasattr(obj, "name"):
            self.log.setdefault(obj.name, []).append((obj.y(), obj.height()))
        return False


def _heights(sb):
    return [s.height() for s in sb.sections() if s.isVisibleTo(sb)]


def _no_reversal(seq):
    """The values change in one direction only (a jump up and down shows as a reversal)."""
    steps = [b - a for a, b in zip(seq, seq[1:]) if b != a]
    return all(x > 0 for x in steps) or all(x < 0 for x in steps)


def test_folding_library_changes_the_pane_once(tmp_path) -> None:
    app, w = _window(tmp_path)
    sb = w.sidebar
    lib = sb.favorites
    before = _heights(sb)
    rec = Rec()
    for s in sb.sections():
        s.installEventFilter(rec)
    lib.set_folded(True, tell=True)
    pump(app, 0.4)
    folded = _heights(sb)
    assert sum(folded) <= sum(before) + 8 and sum(folded) >= sum(before) - 8, "the pane keeps its height"
    for name, seq in rec.log.items():
        assert _no_reversal([h for _y, h in seq]), (name, seq)
    rec.log.clear()
    lib.set_folded(False, tell=True)
    pump(app, 0.4)
    assert _heights(sb) == before, (before, _heights(sb))
    for name, seq in rec.log.items():
        assert _no_reversal([h for _y, h in seq]), (name, seq)


def test_expanding_a_library_item_does_not_jump(tmp_path) -> None:
    app, w = _window(tmp_path)
    sb = w.sidebar
    tree = sb.favorites.list
    item = tree.topLevelItem(0)
    before = _heights(sb)
    rec = Rec()
    for s in sb.sections():
        s.installEventFilter(rec)
    item.setExpanded(True)
    pump(app, 0.5)
    for name, seq in rec.log.items():
        assert _no_reversal([h for _y, h in seq]), (name, seq)
    item.setExpanded(False)
    pump(app, 0.5)
    assert _heights(sb) == before
    for name, seq in rec.log.items():
        assert _no_reversal([h for _y, h in seq[:1]]), (name, seq)
