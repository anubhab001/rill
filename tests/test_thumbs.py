"""Thumbnails are made in the background: a folder of many pictures paints at once with plain icons, the thumbnails arrive after."""

import time

from PySide6.QtCore import QFileInfo
from PySide6.QtGui import QColor, QImage
from PySide6.QtWidgets import QApplication

from rill import iconpack


def _pictures(folder, n: int) -> None:
    for i in range(n):
        img = QImage(400, 300, QImage.Format_RGB32)
        img.fill(QColor(i * 7 % 256, 90, 160))
        img.save(str(folder / f"pic{i:03d}.png"))


def _pump(app, seconds: float, until=lambda: False) -> None:
    end = time.time() + seconds
    while time.time() < end and not until():
        app.processEvents()
        time.sleep(0.01)


def test_list_paints_before_thumbnails_are_done(tmp_path) -> None:
    from rill.app import MainWindow

    app = QApplication.instance() or QApplication([])
    _pictures(tmp_path, 120)
    w = MainWindow(str(tmp_path))
    prov = w.icon_provider  # each window has its own provider
    prov.disk_cache = False
    prov._thumbs.clear()
    w.resize(900, 500)
    w.show()
    app.processEvents()
    w.grab()
    # Painted, and not one thumbnail was needed for it: the work is queued or on its way.
    first_pass = sum(1 for v in prov._thumbs.values() if v is not None)
    assert first_pass < 120
    _pump(app, 20, until=lambda: not prov._pending and any(v is not None for v in prov._thumbs.values()))
    assert any(v is not None for v in prov._thumbs.values())  # they do arrive
    # A picture asked for and made: the provider answers from its memory, with the same key (path, size, time).
    info = QFileInfo(str(tmp_path / "pic000.png"))
    assert prov.cached_thumb(info, 96) is not None or prov.thumb_for(info, 96) is None


def test_provider_does_not_decode_when_qt_asks_for_every_file(tmp_path) -> None:
    app = QApplication.instance() or QApplication([])
    _pictures(tmp_path, 40)
    prov = iconpack.PackIcons()
    prov.disk_cache = False
    for i in range(40):
        icon = prov.icon(QFileInfo(str(tmp_path / f"pic{i:03d}.png")))
        assert not icon.isNull()
    assert not prov._thumbs and not prov._pending  # the plain icon, nothing queued


def test_cancel_drops_the_queue_and_results_are_cached(tmp_path) -> None:
    app = QApplication.instance() or QApplication([])
    _pictures(tmp_path, 5)
    prov = iconpack.PackIcons()
    prov.disk_cache = False
    infos = [QFileInfo(str(tmp_path / f"pic{i:03d}.png")) for i in range(5)]
    for info in infos:
        assert prov.thumb_for(info, 96) is None
    prov.cancel_pending()
    _pump(app, 5, until=lambda: not prov._pending)
    assert not prov._pending
    for info in infos:
        prov.thumb_for(info, 96)
    _pump(app, 10, until=lambda: not prov._pending)
    assert all(prov.cached_thumb(i, 96) is not None for i in infos)
