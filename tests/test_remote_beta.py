"""What a user meets in the remote parts (beta of 2026-11-29): buttons with icons, folder icons, a name column that stretches, a note that fades, a plain sentence when the server cannot be reached, a connection window that says what is missing."""

import socket
import sys

import pytest

pytest.importorskip("paramiko")

from test_remote_view import _open, pump, setup  # noqa: E402,F401


def test_the_tab_has_icons_a_stretching_name_column_and_notes_that_fade(setup):
    from PySide6.QtWidgets import QHeaderView

    w, server, root, local, mgr = setup
    view = _open(w, server)
    assert not view.back_btn.icon().isNull() and not view.up_btn.icon().isNull() and not view.refresh_btn.icon().isNull()
    assert view.back_btn.text() == "" and view.refresh_btn.text() == ""  # no "<", "^" or "R"
    assert view.tree.header().sectionResizeMode(0) == QHeaderView.Stretch
    assert not view.model.item(0, 0).icon().isNull()  # a folder or file icon in front of each name
    view.say("1 item uploaded")
    assert view._fade.isActive() and view.message.isVisibleTo(view)
    view._clear_note()
    assert not view.message.isVisibleTo(view)
    view._offline("The server is gone")  # a problem stays: the fade does not touch it
    view._clear_note()
    assert view.message.isVisibleTo(view) and not view._fade.isActive()


def test_a_server_that_is_not_there_is_told_in_a_sentence(setup, monkeypatch):
    from rill.remote.address import Location
    from rill.remote.sftp import Connection, RemoteError

    w, server, root, local, mgr = setup
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens here
    conn = Connection(Location(host="127.0.0.1", user="x", port=port), mgr.known, password="p", timeout=3)
    with pytest.raises(RemoteError) as e:
        conn.connect()
    assert "Cannot connect to 127.0.0.1" in str(e.value) and "Errno" not in str(e.value) and "Is the server running" in str(e.value)


def test_the_connection_window_says_what_is_missing(setup):
    from rill.remote.dialog import RemoteDialog

    w, server, root, local, mgr = setup
    dlg = RemoteDialog(mgr, w)
    assert dlg.list.count() == 1 and "No saved location" in dlg.list.item(0).text()  # a hint, not a blank box
    dlg._connect()
    assert dlg.note.text() == "A host is needed" and dlg.isEnabled()
    dlg._remove()
    assert dlg.note.text() == "Choose a saved location to remove"
    dlg.host.setText("127.0.0.1")
    dlg.port.setValue(server.port)
    dlg._save()
    assert dlg.list.count() == 1 and "No saved location" not in dlg.list.item(0).text()
    dlg._remove()
    assert "Removed" in dlg.note.text()
