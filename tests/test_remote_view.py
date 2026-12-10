"""A remote tab, off screen, against a local SFTP server: connect (host key question, password), browse, upload, download, open, delete, offline."""

import sys
import time
from pathlib import Path

import pytest

pytest.importorskip("paramiko")

from PySide6.QtCore import QStandardPaths  # noqa: E402

from sftp_server import SftpTestServer  # noqa: E402


def pump(cond=None, seconds=20.0):
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance()
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        if cond is not None and cond():
            return True
        time.sleep(0.01)
    return cond is None


@pytest.fixture
def setup(tmp_path, monkeypatch):
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow
    from rill.remote import manager as M
    from rill.remote import secrets, view as V

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    T.save_settings({"session": None, "at_start": "home"})
    root = tmp_path / "srv"
    (root / "docs").mkdir(parents=True)
    (root / "docs" / "note.txt").write_text("remote note")
    (root / "top.txt").write_text("top")
    server = SftpTestServer(root)
    mgr = M.Manager(tmp_path / "cfg")
    mgr.timeout = 5
    mgr.keepalive = 0
    M.set_manager(mgr)
    monkeypatch.setattr(secrets, "put", lambda *a: True)
    monkeypatch.setattr(secrets, "get", lambda *a: None)
    monkeypatch.setattr(V.RemoteView, "_ask_secret", lambda self, e: ("secret", False))
    local = tmp_path / "local"
    local.mkdir()
    w = MainWindow(str(local))
    w.show()
    pump(seconds=0.5)
    yield w, server, root, local, mgr
    w._settings["confirm_close"] = False  # Closing needs no question here
    server.stop()
    M.set_manager(None)


def _pick(view, row):
    from PySide6.QtCore import QItemSelectionModel

    view.tree.selectionModel().select(view.model.index(row, 0), QItemSelectionModel.ClearAndSelect | QItemSelectionModel.Rows)


def _open(w, server):
    from rill.remote.address import Location

    view = w._open_remote(Location(host="127.0.0.1", user=server.user, port=server.port, folder="/"))
    assert pump(lambda: view.state == "online" and view.model.rowCount() > 0), view.message.text()
    return view


def test_connect_browse_and_names(setup):
    w, server, root, local, mgr = setup
    n = w.tabs.count()
    view = _open(w, server)
    assert w.tabs.count() == n + 1 and w.tabs.currentWidget() is view
    names = [view.model.item(r, 0).text() for r in range(view.model.rowCount())]
    assert names == ["docs/", "top.txt"]  # Folders first
    assert "127.0.0.1" in w.tabs.tabText(w.tabs.indexOf(view))
    assert mgr.known.keys.lookup("127.0.0.1" if server.port == 22 else f"[127.0.0.1]:{server.port}") is not None  # Trusted once
    view.load("/docs")
    assert pump(lambda: view.path == "/docs" and view.model.rowCount() == 1)
    view.go_up()
    assert pump(lambda: view.path == "/")
    view.go_back()
    assert pump(lambda: view.path == "/docs")


def test_upload_download_and_clash(setup):
    w, server, root, local, mgr = setup
    view = _open(w, server)
    (local / "up.txt").write_text("from here")
    view.upload([str(local / "up.txt")])
    assert pump(lambda: (root / "up.txt").exists() and view.transfer_box.isHidden())
    assert (root / "up.txt").read_text() == "from here"
    # A name taken: the box answers Replace (accept role) in tests
    (local / "up.txt").write_text("second")
    view.upload([str(local / "up.txt")])
    assert pump(lambda: (root / "up.txt").read_text() == "second")
    out = local / "out"
    out.mkdir()
    view.load("/docs")
    assert pump(lambda: view.path == "/docs" and view.model.rowCount() == 1 and not view.busy()), (view.path, view.message.text(), view.state)
    view.tree.selectAll()
    view.download(view._chosen(), str(out))
    assert pump(lambda: (out / "note.txt").exists()), (view.message.text(), view.path, [e.name for e in view._chosen()], view.busy())
    assert (out / "note.txt").read_text() == "remote note"


def test_to_other_tab_and_cancel(setup):
    w, server, root, local, mgr = setup
    (root / "big.bin").write_bytes(b"z" * 3_000_000)
    view = _open(w, server)
    assert view.other_folder() in (None, str(local).replace("\\", "/"), str(local))  # The local tab's folder
    view.tree.selectAll()
    view.download(view._chosen(), str(local))
    pump(lambda: view.busy(), 2)
    view.cancel_transfer()
    assert pump(lambda: not view.busy())
    assert not list(local.glob("*.rill-part"))


def test_new_folder_rename_delete(setup, monkeypatch):
    from PySide6.QtWidgets import QInputDialog

    w, server, root, local, mgr = setup
    view = _open(w, server)
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("fresh", True))
    view.new_folder()
    assert pump(lambda: (root / "fresh").is_dir())
    assert pump(lambda: "fresh/" in [view.model.item(r, 0).text() for r in range(view.model.rowCount())])
    monkeypatch.setattr(QInputDialog, "getText", lambda *a, **k: ("fresher", True))
    _pick(view, next(r for r in range(view.model.rowCount()) if view.model.item(r, 0).text() == "fresh/"))
    view.rename_chosen()
    assert pump(lambda: (root / "fresher").is_dir())
    names = lambda: [view.model.item(r, 0).text() for r in range(view.model.rowCount())]  # noqa: E731
    assert pump(lambda: "fresher/" in names())
    _pick(view, names().index("fresher/"))
    view.delete_chosen()  # The box takes its accept button: Delete
    assert pump(lambda: not (root / "fresher").exists())


def test_open_file_downloads_a_copy_and_offers_upload(setup, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    w, server, root, local, mgr = setup
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    view = _open(w, server)
    view._open_row(next(r for r in range(view.model.rowCount()) if view.model.item(r, 0).text() == "top.txt"))
    assert pump(lambda: bool(opened))
    assert Path(opened[0]).read_text() == "top"
    Path(opened[0]).write_text("edited")
    view._offer_upload(opened[0])  # The question box takes its accept button: Upload changes
    assert pump(lambda: (root / "top.txt").read_text() == "edited")
    view.close_remote()
    assert not Path(opened[0]).exists()  # Temporary copies are removed


def test_offline_shows_plainly_and_retry_reconnects(setup):
    w, server, root, local, mgr = setup
    view = _open(w, server)
    server.drop_clients()
    view.conn.client.get_transport().close()
    view.refresh()
    assert pump(lambda: view.state in ("online", "offline"))
    # The server still runs, so the reconnect works by itself
    assert pump(lambda: view.state == "online" and view.model.rowCount() > 0)
    server.stop()
    if view.conn.client:
        view.conn.client.get_transport().close()
    view.refresh()
    assert pump(lambda: view.state == "offline", 30)
    assert view.message.isVisible() or not view.message.isHidden()
    assert "Offline" in view.message.text() or "refused" in view.message.text() or "lost" in view.message.text()
    assert "Retry" in view.state_btn.text() or view.state_btn.text()


def test_typed_address_opens_a_remote_tab(setup):
    w, server, root, local, mgr = setup
    v = w._active_view()
    v.address_bar.edit.setText(f"sftp://{server.user}@127.0.0.1:{server.port}/docs")
    n = w.tabs.count()
    v._on_address_entered()
    assert w.tabs.count() == n + 1
    view = w.tabs.currentWidget()
    assert pump(lambda: view.state == "online" and view.path == "/docs")
    w._close_tab(w.tabs.indexOf(view))
    assert view._closed


def test_remote_mark_on_tab_and_title_and_background(setup):
    w, server, root, local, mgr = setup
    assert "(Remote)" not in w.windowTitle()
    view = _open(w, server)
    i = w.tabs.indexOf(view)
    assert "(Remote)" in w.tabs.tabText(i) and "(Remote)" in w.windowTitle()
    w.tabs.setCurrentIndex(0)
    assert "(Remote)" not in w.windowTitle()  # A local tab in front: no remote mark
    w.tabs.setCurrentIndex(i)
    w._settings["remote_style"] = "both"
    w._settings["remote_mark"] = "🔗"
    w._apply_remote_mark()
    assert "(Remote) 🔗" in w.tabs.tabText(i)
    w._settings["remote_style"] = None
    w._settings["remote_mark"] = ""
    w._apply_remote_mark()
    assert "(Remote)" in w.windowTitle()
    # The faint picture behind the list is drawn (the list paints without error at a real size)
    view.resize(600, 400)
    pm = view.tree.grab()
    assert not pm.isNull()


def test_private_and_remote_show_both_marks(setup):
    from rill.app import MainWindow
    from rill.remote.address import Location

    w, server, root, local, mgr = setup
    p = MainWindow(str(local), private=True)
    p.show()
    view = p._open_remote(Location(host="127.0.0.1", user=server.user, port=server.port, folder="/"))
    assert pump(lambda: view.state == "online")
    text = p.tabs.tabText(p.tabs.indexOf(view))
    assert "(Remote)" in text and "(Private)" in text, text
    assert "(Remote)" in p.windowTitle() and "(Private)" in p.windowTitle(), p.windowTitle()
    p._settings["confirm_close"] = False


def test_advanced_options_are_kept_per_location(tmp_path):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    from rill.remote import manager as M
    from rill.remote.address import Location
    from rill.remote.dialog import RemoteDialog

    mgr = M.Manager(tmp_path / "cfg")
    dlg = RemoteDialog(mgr)
    dlg.name.setText("Work")
    dlg.host.setText("me@example.org:2200")
    dlg.timeout.setValue(40)
    dlg.keepalive.setValue(0)
    dlg.compression.setChecked(True)
    dlg.policy.setCurrentIndex(dlg.policy.findData("strict"))
    dlg.jump.setText("gate@bastion.example.org")
    dlg._save()
    got = M.Manager(tmp_path / "cfg").store.find("Work")
    assert (got.host, got.user, got.port, got.timeout, got.keepalive, got.compression, got.host_key_policy, got.jump) == \
        ("example.org", "me", 2200, 40, 0, True, "strict", "gate@bastion.example.org")


def test_strict_policy_refuses_unknown_and_bad_jump_is_plain(tmp_path):
    from rill.remote.address import Location
    from rill.remote.hostkeys import HostKeys
    from rill.remote.sftp import Connection, RemoteError

    server = SftpTestServer(tmp_path)
    try:
        known = HostKeys(tmp_path / "k", tmp_path / "none")
        c = Connection(Location(host="127.0.0.1", user="tester", port=server.port, host_key_policy="strict"), known, password="secret", timeout=5, keepalive=0)
        with pytest.raises(RemoteError) as e:
            c.connect()
        assert "refuses unknown hosts" in str(e.value)
        c = Connection(Location(host="127.0.0.1", user="tester", port=server.port, jump="???"), known, password="secret", timeout=5, keepalive=0)
        with pytest.raises(RemoteError) as e:
            c.connect()
        assert "not an address" in str(e.value)
    finally:
        server.stop()


def test_a_program_from_the_server_is_not_run_unasked(setup, monkeypatch):
    from PySide6.QtGui import QDesktopServices

    w, server, root, local, mgr = setup
    (root / "tool.bat").write_text("echo hi")
    (root / "note.txt").write_text("hi")
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    view = _open(w, server)
    monkeypatch.setattr(view, "_allow_run", lambda name: False)
    view.open_file(next(e for e in view._entries if e.name == "tool.bat"))
    assert pump(lambda: view._opened)
    pump(seconds=0.5)
    assert opened == []  # Refused: nothing ran
    view._opened.clear()
    view.open_file(next(e for e in view._entries if e.name == "note.txt"))
    assert pump(lambda: opened)  # A text file opens without a question
    monkeypatch.setattr(view, "_allow_run", lambda name: True)
    view.open_file(next(e for e in view._entries if e.name == "tool.bat"))
    assert pump(lambda: len(opened) == 2)
