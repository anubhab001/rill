"""Remote windows and the mark: a window of its own for a location, the clipboard mark with the server's number and its moving arrows, and copies between a local view and a remote one and between two remote ones (off screen, against local SFTP servers)."""

import sys

import pytest

pytest.importorskip("paramiko")

from test_remote_view import pump, setup, _open  # noqa: E402,F401
from sftp_server import SftpTestServer  # noqa: E402


def _mime_of(view, names):
    from rill.remote import between

    return between.mime_for(view, names)


def _names(view):
    return [view.model.item(r, 0).text() for r in range(view.model.rowCount())]


def test_the_mark_renders_at_every_size_with_number_and_arrows():
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    from rill.remote import marks

    marks._numbers.clear()
    assert marks.number("a") == 1 and marks.number("b") == 2 and marks.number("a") == 1
    for size in (16, 24, 32, 64, 128):
        for num in (None, 1, 42, 99):
            for arrow in (None, "up", "down"):
                pm = marks.icon(size=size, num=num, arrow=arrow, phase=0.3).pixmap(size * 4, size)
                img = pm.toImage()
                assert img.height() >= size and any(img.pixelColor(x, y).alpha() for x in range(0, img.width(), 2) for y in range(0, img.height(), 2))
    # the number widens the picture; the arrow moves with the phase
    assert marks.icon(size=32, num=99).pixmap(200, 32).width() > marks.icon(size=32).pixmap(200, 32).width()
    a = marks.icon(size=32, arrow="up", phase=0.1).pixmap(32, 32).toImage()
    b = marks.icon(size=32, arrow="up", phase=0.7).pixmap(32, 32).toImage()
    assert a != b
    assert marks.number(str(1)) != 0
    assert "7" in marks.labelled("x", lambda k, d=None: "both" if k == "remote_style" else None, "title", num=7)


def test_a_window_for_a_location_with_its_marks(setup):
    w, server, root, local, mgr = setup
    from rill.remote import window as rw
    from rill.remote.address import Location

    w._settings["remote_open_in"] = "window"
    view = rw.open_here(w, Location(host="127.0.0.1", user=server.user, port=server.port, folder="/"))
    win = view.window()
    assert win is not w and win._remote_window
    assert pump(lambda: view.state == "online" and view.model.rowCount() > 0)
    assert win._n_tabs() == 1 and view.number in win.windowTitle().split() or str(view.number) in win.windowTitle()
    assert "Remote" in win.windowTitle() and "4px" in win.styleSheet()
    assert not win.windowIcon().isNull()
    assert "Remote" not in w.windowTitle()
    # a second remote in the same window, same server: the same number
    again = rw.open_tab(win, Location(host="127.0.0.1", user=server.user, port=server.port, folder="/docs"))
    assert again.number == view.number
    win._settings["confirm_close"] = False
    win.close()


def test_two_servers_two_numbers_and_arrows_during_a_transfer(setup, tmp_path):
    w, server, root, local, mgr = setup
    root2 = tmp_path / "srv2"
    root2.mkdir()
    server2 = SftpTestServer(root2)
    try:
        a = _open(w, server)
        from rill.remote.address import Location

        b = w._open_remote(Location(host="127.0.0.1", user=server2.user, port=server2.port, folder="/"))
        assert pump(lambda: b.state == "online")
        assert a.number != b.number
        (root / "big.bin").write_bytes(b"z" * 2_000_000)
        a.refresh()
        assert pump(lambda: "big.bin" in _names(a))
        a.tree.selectAll()
        out = local / "o"
        out.mkdir()
        a.download([e for e in a._entries if e.name == "big.bin"], str(out))
        pump(lambda: a.transfer_dir == "down", 3)
        assert pump(lambda: (out / "big.bin").exists() and a.transfer_dir is None)
        assert not a._spin.isActive()
    finally:
        server2.stop()


def test_copy_and_move_between_views(setup, tmp_path):
    from rill.remote import between
    from rill.remote.address import Location

    w, server, root, local, mgr = setup
    root2 = tmp_path / "srv2"
    root2.mkdir()
    server2 = SftpTestServer(root2)
    try:
        a = _open(w, server)
        b = w._open_remote(Location(host="127.0.0.1", user=server2.user, port=server2.port, folder="/"))
        assert pump(lambda: b.state == "online")
        # remote -> remote through this machine: a copy, then a move
        entries = [e for e in a._entries if e.name == "top.txt"]
        between.to_remote(a, entries, b, "/", False)
        assert pump(lambda: (root2 / "top.txt").exists() and b.transfer_box.isHidden())
        assert (root / "top.txt").exists()
        (root2 / "top.txt").unlink()
        between.to_remote(a, entries, b, "/", True)
        assert pump(lambda: (root2 / "top.txt").exists() and not (root / "top.txt").exists())
        # remote -> local, as a drag would carry it
        mime = _mime_of(b, ["top.txt"])
        assert between.source_of(mime)[0] is b
        b.refresh()
        assert pump(lambda: "top.txt" in _names(b))
        out = local / "got"
        out.mkdir()
        assert between.dropped_on_local(_mime_of(b, ["top.txt"]), str(out), True)
        assert pump(lambda: (out / "top.txt").exists() and not (root2 / "top.txt").exists())
        # local -> remote, moved: the local file goes after it arrived
        (local / "l.txt").write_text("l")
        b.upload([str(local / "l.txt")], move=True)
        assert pump(lambda: (root2 / "l.txt").exists() and not (local / "l.txt").exists())
    finally:
        server2.stop()


def test_operation_marks_are_one_set_for_local_and_remote():
    from PySide6.QtCore import QRectF
    from PySide6.QtGui import QColor, QImage, QPainter

    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    from rill import opmark

    def render(kind, phase):
        img = QImage(48, 48, QImage.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        opmark.draw(p, QRectF(0, 0, 48, 48), kind, phase, QColor("black"))
        p.end()
        return img

    seen = [render(k, 0.4) for k in opmark.KINDS]
    assert all(any(i.pixelColor(x, y).alpha() for x in range(48) for y in range(48)) for i in seen)
    assert all(seen[a] != seen[b] for a in range(len(seen)) for b in range(a + 1, len(seen)))
    assert render("down", 0.1) != render("down", 0.6)


def test_the_local_clipboard_shows_the_operation(setup):
    w, server, root, local, mgr = setup
    big = local / "big.bin"
    big.write_bytes(b"x" * 8_000_000)
    dest = local / "d"
    dest.mkdir()
    view = w._active_view()
    view._transfer_paths([str(big)], str(dest), False)
    status = view.status
    assert pump(lambda: getattr(status.clip_btn, "_ops", None) is not None, 5)
    assert status._ops_clock.isActive() or (dest / "big.bin").exists()
    assert pump(lambda: (dest / "big.bin").exists() and not status._ops_clock.isActive(), 20)  # nothing runs at rest
