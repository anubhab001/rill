"""The information panel: what it knows of a file, a folder, a picture and an archive, and that it follows the choice."""

import zipfile

from PySide6.QtGui import QImage

from rill import infopanel
from tests.ui30 import close_window, open_window, settle


def rows(path):
    return dict(infopanel.describe(str(path)))


def test_a_file_a_folder_a_picture_and_an_archive(tmp_path):
    f = tmp_path / "note.txt"
    f.write_text("hello\nworld")
    r = rows(f)
    assert r["Name"] == "note.txt" and "B" in r["Size"] and r["Where"] == str(tmp_path) and "Modified" in r
    d = tmp_path / "d"
    d.mkdir()
    (d / "x").write_text("1")
    assert rows(d)["Items"] == "1" and rows(d)["Type"] == "Folder" and "Size" not in rows(d)
    img = tmp_path / "p.png"
    im = QImage(30, 20, QImage.Format_RGB32)
    im.fill(0xFF0000)
    assert im.save(str(img))
    assert rows(img)["Dimensions"] == "30 × 20"
    z = tmp_path / "z.zip"
    with zipfile.ZipFile(z, "w") as zf:
        zf.writestr("a.txt", "1")
        zf.writestr("b/c.txt", "2")
    assert rows(z)["Members"] == "2"
    assert rows(tmp_path / "missing")["Name"] == "missing"


def test_a_text_file_shows_its_first_part(tmp_path):
    f = tmp_path / "big.txt"
    f.write_text("a" * 5000)
    assert len(infopanel.preview_text(str(f))) == infopanel.TEXT_BYTES
    assert infopanel.preview_text(str(tmp_path / "x.bin")) == ""


def test_the_panel_follows_the_choice_and_works_out_a_checksum(tmp_path):
    import hashlib

    from rill.infopanel import InfoPanel

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    f = tmp_path / "a.txt"
    f.write_text("abc")
    p = InfoPanel(False, 16)
    p.show_path(str(f))
    assert p.form.rowCount() >= 4 and p.sum_label.text() == "" and not p.empty.isVisibleTo(p)
    p.work_out_checksum()
    assert p.sum_label.text().endswith(hashlib.sha256(b"abc").hexdigest())
    p.show_path("")
    assert p.empty.isVisibleTo(p) and p.form.rowCount() == 0
    auto = InfoPanel(True, 1)
    auto.show_path(str(f))
    assert "SHA-256" in auto.sum_label.text()


def test_the_panel_in_a_window(tmp_path):
    (tmp_path / "a.txt").write_text("x")
    app, w = open_window(tmp_path)
    try:
        v = w._active_view()
        v.toggle_info(True)
        v.navigate(str(tmp_path / "a.txt"))
        settle(app, 20)
        assert v._info.isVisible() and v._info.form.rowCount() >= 4
        v.toggle_info()
        assert not v._info.isVisible()
    finally:
        close_window(w)
