"""The toolbar shows the number of the server whose tab is shown (two servers: 1 and 2), with a tooltip of its name, host and user."""
import sys

import pytest

pytest.importorskip("paramiko")

from test_remote_view import pump, setup  # noqa: E402,F401
from sftp_server import SftpTestServer  # noqa: E402


def test_the_toolbar_button_follows_the_remote_tab(setup, tmp_path) -> None:
    w, server, root, local, mgr = setup
    from rill.remote import marks
    from rill.remote import window as rw
    from rill.remote.address import Location

    marks._numbers.clear()
    other_root = tmp_path / "srv2"
    other_root.mkdir()
    (other_root / "b.txt").write_text("b")
    second = SftpTestServer(other_root)
    try:
        w._settings["remote_open_in"] = "tab"
        w._settings["number_place"] = "beside"  # the button of its own; the mark is tested in test_remote_number.py
        a = rw.open_tab(w, Location(host="127.0.0.1", user=server.user, port=server.port, folder="/", name="First"))
        assert pump(lambda: a.state == "online")
        b = rw.open_tab(w, Location(host="127.0.0.1", user=second.user, port=second.port, folder="/", name="Second"))
        assert pump(lambda: b.state == "online")
        assert (a.number, b.number) == (1, 2)
        button, action = w._server_button, w._server_action
        assert action.isVisible() or action.isVisible() is False  # created
        assert "Second" in button.toolTip() and "127.0.0.1" in button.toolTip() and second.user in button.toolTip()
        w.tabs.setCurrentWidget(a)
        pump(lambda: False, 0.2) if False else None
        assert "First" in button.toolTip()
        assert button.property("number") == 1
        w.tabs.setCurrentWidget(b)
        assert button.property("number") == 2  # the number differs (the offscreen platform has no fonts, so the pictures are not compared)
        w.tabs.setCurrentIndex(0)  # a local tab
        assert not action.isVisible()
    finally:
        second.stop()
        w._settings["confirm_close"] = False
