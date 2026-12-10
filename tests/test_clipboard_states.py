"""The clipboard mark has a picture for each thing the program does with files: copy in (arrow down), copy out (arrow up), move to the Recycle Bin (an arrow up into a bin), erase (into a bin with its lid open), a delete on a server (a cross)."""
import sys

from PySide6.QtGui import QColor, QImage, QPainter
from PySide6.QtCore import QRectF


def _picture(kind: str, corner: bool, phase: float = 0.4) -> bytes:
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    from rill import opmark

    img = QImage(96, 96, QImage.Format_ARGB32)
    img.fill(0)
    p = QPainter(img)
    opmark.draw(p, QRectF(0, 0, 96, 96), kind, phase, QColor("black"), corner=corner)
    p.end()
    return bytes(img.constBits())


def test_every_state_has_its_own_picture() -> None:
    from rill import opmark

    for corner in (False, True):
        shots = {k: _picture(k, corner) for k in opmark.KINDS}
        assert all(any(b for b in v) for v in shots.values()), corner
        assert len(set(shots.values())) == len(opmark.KINDS), corner  # no two alike


def test_the_bin_states_move_and_differ_by_the_lid() -> None:
    assert _picture("trash", True, 0.1) != _picture("trash", True, 0.9)
    assert _picture("erase", True, 0.1) != _picture("erase", True, 0.9)
    assert _picture("trash", True) != _picture("erase", True)


def test_a_delete_flashes_its_state_on_the_clipboard(tmp_path) -> None:
    import time

    from PySide6.QtCore import QStandardPaths
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    T.save_settings({"session": None, "at_start": "home", "confirm_delete": False, "confirm_permanent": False})
    f = tmp_path / "a.txt"
    f.write_text("x")
    g = tmp_path / "b.txt"
    g.write_text("y")
    w = MainWindow(str(tmp_path))
    w.show()
    end = time.time() + 0.6
    while time.time() < end:
        app.processEvents()
    v = w._active_view()
    v._delete(str(g), permanent=True)
    assert not g.exists()
    assert v.status._operation_kind() == "erase"
    v.status._flash = None
    v._delete_many([str(f)], True)
    assert v.status._operation_kind() == "erase"
    w._settings["confirm_close"] = False
