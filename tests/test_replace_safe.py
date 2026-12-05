"""Replacing keeps the old item until the new one is complete."""

import sys
import time
from pathlib import Path

from PySide6.QtWidgets import QApplication

from rill.operations import Transfer
from rill.web import name_for


def _run(t: Transfer) -> None:
    app = QApplication.instance() or QApplication(sys.argv)
    t.start()
    while t.isRunning():
        app.processEvents()
        time.sleep(0.01)
    app.processEvents()


def test_replace_swaps_content(tmp_path: Path) -> None:
    src_dir, dst_dir = tmp_path / "a", tmp_path / "b"
    src_dir.mkdir()
    dst_dir.mkdir()
    (src_dir / "f.txt").write_text("new")
    (dst_dir / "f.txt").write_text("old")
    t = Transfer([str(src_dir / "f.txt")], str(dst_dir), move=False)
    t.clash_choice = "replace"
    _run(t)
    assert (dst_dir / "f.txt").read_text() == "new"
    assert not any(p.name.startswith(".replaced-") for p in dst_dir.iterdir())


def test_failed_replace_keeps_old(tmp_path: Path, monkeypatch) -> None:
    src_dir, dst_dir = tmp_path / "a", tmp_path / "b"
    src_dir.mkdir()
    dst_dir.mkdir()
    (src_dir / "f.txt").write_text("new")
    (dst_dir / "f.txt").write_text("old")
    t = Transfer([str(src_dir / "f.txt")], str(dst_dir), move=False)
    t.clash_choice = "replace"

    def boom(*_a, **_k):
        raise OSError("disk full")

    monkeypatch.setattr(t, "_copy_tree", boom)
    _run(t)
    assert (dst_dir / "f.txt").read_text() == "old"


def test_download_names_stay_inside() -> None:
    assert name_for("https://x/a/..%2F..%2Fevil.bat") == "evil.bat"
    assert name_for("https://x/a/..%5C..%5Cevil.bat") == "evil.bat"
    assert name_for("https://x/") == "download"
