"""A remote transfer is a row of the status line (beside the rows of copies and moves): what moves, the bar, how far and how fast, Cancel, how many wait; the tab's own bar stays away."""

import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("paramiko")
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_remote_view import _open, pump, setup  # noqa: E402,F401  (the fixture and its helpers)


def _slow(monkeypatch, name="upload", pause=0.03):
    from rill.remote.sftp import Connection

    real = getattr(Connection, name)

    def wrapper(self, src, dst, progress=None, cancel=None, resume=False):
        def prog(n):
            time.sleep(pause)
            if progress:
                progress(n)

        return real(self, src, dst, prog, cancel, resume)

    monkeypatch.setattr(Connection, name, wrapper)


def test_an_upload_is_a_row_of_the_status_line_and_goes_when_done(setup, monkeypatch):
    w, server, root, local, mgr = setup
    view = _open(w, server)
    assert view.status is not None and view.status.parent() is view
    (local / "big.bin").write_bytes(bytes(range(256)) * 6000)
    (local / "next.bin").write_bytes(b"x" * 1000)
    _slow(monkeypatch)
    view.upload([str(local / "big.bin")])
    view.upload([str(local / "next.bin")])  # queued behind the first
    assert pump(lambda: view.status._rows.count() == 1 and view._row is not None and "of" in view._row.info.text(), 20), view.message.text()
    row = view._row
    assert view.transfer_box.isHidden()  # the tab's own bar is not used while the line shows it
    assert "big.bin" in row.label.text() and view.loc.host in row.label.text()
    assert row.transfer.kind == "up" and view.status._operation_kind() == "up"
    assert "/s" in row.info.text() and "waiting" in row.info.text()
    assert row.cancel.toolTip()
    if "RILL_SHOTS" in __import__("os").environ:
        pump(seconds=0.7)
        view.resize(900, 420)
        view.grab().save(str(Path(__import__("os").environ["RILL_SHOTS"]) / "remote_row.png"))
    assert pump(lambda: (root / "big.bin").exists() and (root / "next.bin").exists() and view.status._rows.count() == 0, 60)
    assert view._row is None


def test_cancel_in_the_row_stops_the_transfer(setup, monkeypatch):
    w, server, root, local, mgr = setup
    view = _open(w, server)
    (local / "big.bin").write_bytes(bytes(range(256)) * 24000)
    _slow(monkeypatch)
    view.upload([str(local / "big.bin")])
    assert pump(lambda: view._row is not None and view._row.transfer._done > 0, 20)
    view._row.cancel.click()
    assert pump(lambda: view.status._rows.count() == 0 and view._transfer is None, 20)
    assert not (root / "big.bin").exists()


def test_a_download_shows_a_down_arrow_and_a_tab_without_a_status_falls_back_to_its_bar(setup, monkeypatch):
    w, server, root, local, mgr = setup
    (root / "dl.bin").write_bytes(b"d" * 400_000)
    view = _open(w, server)
    out = local / "out"
    out.mkdir()
    entry = next(e for e in view._entries if e.name == "dl.bin")
    _slow(monkeypatch, "download")
    view.download([entry], str(out))
    assert pump(lambda: view._row is not None, 20) and view._row.transfer.kind == "down"
    assert pump(lambda: (out / "dl.bin").exists() and view._row is None, 60)
    view.status = None  # no line: the tab's own bar
    view.download([entry], str(out / "again"))
    assert pump(lambda: not view.transfer_box.isHidden() or (out / "again" / "dl.bin").exists(), 20)


def test_the_window_sets_up_the_remote_status_line_like_the_others(setup):
    w, server, root, local, mgr = setup
    view = _open(w, server)
    assert view.status in list(w._each_status())
    w._set_status_line(False)
    assert view.status.closed
    w._set_status_line(True)
    assert not view.status.closed
