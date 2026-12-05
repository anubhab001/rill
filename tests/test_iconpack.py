from PySide6.QtCore import QFileInfo

from rill import iconpack


def test_pack_pictures_and_aliases(tmp_path) -> None:
    from PySide6.QtWidgets import QApplication

    _app = QApplication.instance() or QApplication([])
    pack = iconpack.shipped() / "flat"
    p = iconpack.PackIcons()
    p.set_pack(pack)
    for name in ("a.pdf", "b.jpg", "c.unknownext"):
        (tmp_path / name).write_text("x")
    assert not p.icon(QFileInfo(str(tmp_path / "a.pdf"))).isNull()
    assert p._picture("image") is not None and p._aliases["jpg"] == "image"
    assert p.icon(QFileInfo(str(tmp_path))).cacheKey() == p._picture("folder").cacheKey()
    assert "Flat" in iconpack.packs(tmp_path)
    p.set_pack(None)
    assert p.pack() is None
