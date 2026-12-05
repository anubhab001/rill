"""A transfer that loses the connection reconnects and goes on from where the file stopped."""
import pytest

pytest.importorskip("paramiko")

from test_remote_view import _open, pump, setup  # noqa: E402,F401  (the fixture and its helpers)


def _flaky(monkeypatch, name, after):
    from rill.remote.sftp import Connection

    orig = getattr(Connection, name)
    state = {"bytes": 0, "dropped": False, "resumes": []}

    def wrapper(self, src, dst, progress=None, cancel=None, resume=False):
        state["resumes"].append(resume)

        def prog(n):
            state["bytes"] += n
            if not state["dropped"] and state["bytes"] > after:
                state["dropped"] = True
                self.client.get_transport().close()  # the line is gone in the middle of the file
            if progress:
                progress(n)

        return orig(self, src, dst, prog, cancel, resume)

    monkeypatch.setattr(Connection, name, wrapper)
    return state


def test_upload_goes_on_after_the_connection_comes_back(setup, monkeypatch):
    w, server, root, local, mgr = setup
    view = _open(w, server)
    data = bytes(range(256)) * 12000  # about 3 MB
    (local / "big.bin").write_bytes(data)
    state = _flaky(monkeypatch, "upload", 600_000)
    view.upload([str(local / "big.bin")])
    assert pump(lambda: (root / "big.bin").exists() and view.transfer_box.isHidden(), 60), view.message.text()
    assert (root / "big.bin").read_bytes() == data
    assert state["dropped"] and state["resumes"][0] is False and state["resumes"][-1] is True  # the second run asked to resume
    assert not list(root.glob("*.part*"))


def test_download_goes_on_after_the_connection_comes_back(setup, monkeypatch):
    w, server, root, local, mgr = setup
    data = bytes(range(251)) * 12000
    (root / "big.bin").write_bytes(data)
    view = _open(w, server)
    out = local / "out"
    out.mkdir()
    state = _flaky(monkeypatch, "download", 600_000)
    view.load("/")
    assert pump(lambda: any(view.model.item(r, 0).text() == "big.bin" for r in range(view.model.rowCount())))
    entry = next(e for e in view._entries if e.name == "big.bin")
    view.download([entry], str(out))
    assert pump(lambda: (out / "big.bin").exists() and view.transfer_box.isHidden(), 60), view.message.text()
    assert (out / "big.bin").read_bytes() == data
    assert state["dropped"] and state["resumes"][-1] is True


def test_cancel_is_not_retried(setup, monkeypatch):
    w, server, root, local, mgr = setup
    view = _open(w, server)
    (local / "c.bin").write_bytes(b"x" * 3_000_000)
    from rill.remote.sftp import Connection

    calls = []
    orig = Connection.upload

    def wrapper(self, src, dst, progress=None, cancel=None, resume=False):
        calls.append(resume)
        cancel.set()  # the user pressed Cancel
        return orig(self, src, dst, progress, cancel, resume)

    monkeypatch.setattr(Connection, "upload", wrapper)
    view.upload([str(local / "c.bin")])
    assert pump(lambda: view.transfer_box.isHidden() and calls, 30)
    assert calls == [False] and not (root / "c.bin").exists()
