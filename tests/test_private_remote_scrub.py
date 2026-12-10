"""A private window strips metadata from what it downloads from a server and from what it uploads (the originals stay as they are)."""
import pytest

pytest.importorskip("paramiko")

from test_remote_view import pump, setup  # noqa: E402,F401
from test_scrub import _jpeg  # noqa: E402


def _private_view(setup):
    from rill.app import MainWindow
    from rill.remote.address import Location

    w, server, root, local, mgr = setup
    p = MainWindow(str(local), private=True)
    p.show()
    view = p._open_remote(Location(host="127.0.0.1", user=server.user, port=server.port, folder="/"))
    assert pump(lambda: view.state == "online")
    return p, view, root, local


def test_download_and_upload_in_a_private_window(setup) -> None:
    p, view, root, local = _private_view(setup)
    try:
        _jpeg(root / "shot.jpg")
        view.load("/")
        assert pump(lambda: any(e.name == "shot.jpg" for e in view._entries))
        out = local / "out"
        out.mkdir()
        view.download([e for e in view._entries if e.name == "shot.jpg"], str(out))
        assert pump(lambda: (out / "shot.jpg").exists() and b"GPSDATA" not in (out / "shot.jpg").read_bytes()), "not scrubbed"
        assert b"GPSDATA" in (root / "shot.jpg").read_bytes()  # the file on the server is as it was
        mine = local / "mine.jpg"
        before = _jpeg(mine)
        view.upload([str(mine)])
        assert pump(lambda: (root / "mine.jpg").exists() and b"GPSDATA" not in (root / "mine.jpg").read_bytes()), "not scrubbed"
        assert mine.read_bytes() == before  # the original here is untouched
    finally:
        p._settings["confirm_close"] = False
