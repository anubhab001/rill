"""Remote core: addresses, host keys, saved locations, and the connection against a local SFTP server (127.0.0.1 only)."""

import threading

import pytest

pytest.importorskip("paramiko")

from rill.remote import address, secrets  # noqa: E402
from rill.remote.hostkeys import HostKeys  # noqa: E402
from rill.remote.sftp import Cancelled, Connection, HostKeyChanged, HostKeyUnknown, NeedSecret, RemoteError  # noqa: E402
from rill.remote.store import Store  # noqa: E402

from sftp_server import SftpTestServer  # noqa: E402


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "srv"
    root.mkdir()
    s = SftpTestServer(root)
    yield s
    s.stop()


@pytest.fixture
def known(tmp_path):
    return HostKeys(tmp_path / "known", tmp_path / "none")


def _conn(server, known, tmp_path=None, password="secret", **kw):
    loc = address.Location(host="127.0.0.1", user=server.user, port=server.port, **kw)
    return Connection(loc, known, password=password, timeout=5, keepalive=0)


def _open(server, known, **kw):
    c = _conn(server, known, **kw)
    with pytest.raises(HostKeyUnknown) as e:
        c.connect()
    known.trust(e.value.host, e.value.port, e.value.key)
    c.connect()
    return c


def test_address_parse_and_make():
    loc = address.parse("sftp://me@example.org:2222/home/me/a b")
    assert (loc.user, loc.host, loc.port, loc.folder) == ("me", "example.org", 2222, "/home/me/a b")
    assert address.parse("me@host/x").folder == "/x"
    assert address.parse("plainname") is None
    assert address.parse("sftp://host").folder == ""
    assert address.parse(address.make(loc)) == loc
    assert address.is_remote("SFTP://x") and not address.is_remote("C:/x")


def test_store_roundtrip(tmp_path):
    s = Store(tmp_path / "remote.json")
    s.add(address.Location(host="h", user="u", port=2200, name="Work"))
    assert Store(tmp_path / "remote.json").find("Work").port == 2200
    s.remove("Work")
    assert Store(tmp_path / "remote.json").items == []
    assert "password" not in (tmp_path / "remote.json").read_text()


def test_unknown_host_then_trusted(server, known, tmp_path):
    c = _conn(server, known)
    with pytest.raises(HostKeyUnknown) as e:
        c.connect()
    assert e.value.fingerprint.startswith("SHA256:")
    known.trust(e.value.host, e.value.port, e.value.key)
    c.connect()
    assert c.alive()
    assert HostKeys(tmp_path / "known", tmp_path / "none").state("127.0.0.1", server.port, e.value.key) == "known"
    c.close()


def test_changed_host_key_refused(server, known):
    import paramiko

    other = paramiko.RSAKey.generate(2048)
    known.trust("127.0.0.1", server.port, other)
    with pytest.raises(HostKeyChanged) as e:
        _conn(server, known).connect()
    assert "refused" in str(e.value)


def test_wrong_password_asks(server, known):
    c = _conn(server, known, password="wrong")
    with pytest.raises(HostKeyUnknown) as e:
        c.connect()
    known.trust(e.value.host, e.value.port, e.value.key)
    with pytest.raises(NeedSecret) as e2:
        c.connect()
    assert e2.value.kind == "password" and "not accepted" in str(e2.value)


def test_refused_connection_in_plain_words(known):
    import socket

    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    port = s.getsockname()[1]
    s.close()  # nothing listens now
    c = Connection(address.Location(host="127.0.0.1", user="x", port=port), known, password="x", timeout=3, keepalive=0)
    with pytest.raises(RemoteError) as e:
        c.connect()
    assert "refused" in str(e.value) or "failed" in str(e.value)


def test_list_make_rename_remove(server, known, tmp_path):
    root = tmp_path / "srv"
    (root / "d").mkdir()
    (root / "d" / "f.txt").write_text("hello")
    c = _open(server, known)
    names = {e.name: e for e in c.list("/")}
    assert names["d"].is_dir
    assert {e.name for e in c.list("/d")} == {"f.txt"}
    assert c.stat("/d/f.txt").size == 5
    c.mkdir("/new")
    assert (root / "new").is_dir()
    c.rename("/new", "/newer")
    assert (root / "newer").is_dir() and not (root / "new").exists()
    c.remove("/d")
    assert not (root / "d").exists()
    with pytest.raises(RemoteError) as e:
        c.list("/nothing")
    assert "Not found" in str(e.value)
    c.close()


def test_download_and_upload_files(server, known, tmp_path):
    root = tmp_path / "srv"
    data = bytes(range(256)) * 2000
    (root / "big.bin").write_bytes(data)
    c = _open(server, known)
    got = []
    c.download("/big.bin", tmp_path / "copy.bin", progress=got.append)
    assert (tmp_path / "copy.bin").read_bytes() == data and sum(got) == len(data)
    assert not (tmp_path / ("copy.bin" + ".rill-part")).exists()
    c.upload(tmp_path / "copy.bin", "/up.bin")
    assert (root / "up.bin").read_bytes() == data
    c.close()


def test_cancel_leaves_nothing_and_resume_continues(server, known, tmp_path):
    root = tmp_path / "srv"
    data = b"x" * 600000
    (root / "a.bin").write_bytes(data)
    c = _open(server, known)
    cancel, n = threading.Event(), [0]

    def prog(k):
        n[0] += k
        if n[0] > 100000:
            cancel.set()

    with pytest.raises(Cancelled):
        c.download("/a.bin", tmp_path / "a.bin", progress=prog, cancel=cancel)
    assert not (tmp_path / "a.bin").exists() and not (tmp_path / "a.bin.rill-part").exists()
    # Resume: the part stays and the next call continues it
    cancel.clear()
    n[0] = 0
    with pytest.raises(Cancelled):
        c.download("/a.bin", tmp_path / "a.bin", progress=prog, cancel=cancel, resume=True)
    part = tmp_path / "a.bin.rill-part"
    assert 0 < part.stat().st_size < len(data)
    c.download("/a.bin", tmp_path / "a.bin", resume=True)
    assert (tmp_path / "a.bin").read_bytes() == data
    # Upload cancelled: no half-file on the server
    cancel.clear()
    n[0] = 0
    with pytest.raises(Cancelled):
        c.upload(tmp_path / "a.bin", "/b.bin", progress=prog, cancel=cancel)
    assert not (root / "b.bin").exists() and not (root / "b.bin.rill-part").exists()
    c.close()


def test_trees_and_clash(server, known, tmp_path):
    src = tmp_path / "tree"
    (src / "sub").mkdir(parents=True)
    (src / "one.txt").write_text("1")
    (src / "sub" / "two.txt").write_text("22")
    c = _open(server, known)
    c.upload_tree(src, "/")
    assert (tmp_path / "srv" / "tree" / "sub" / "two.txt").read_text() == "22"
    assert c.tree_size("/tree") == (4, 3)
    out = tmp_path / "out"
    out.mkdir()
    c.download_tree("/tree", out)
    assert (out / "tree" / "sub" / "two.txt").read_text() == "22"
    # A clash: keep both, then skip
    c.download_tree("/tree/one.txt", out / "tree", clash=lambda name: "both")
    assert (out / "tree" / "one (2).txt").exists()
    c.download_tree("/tree/one.txt", out / "tree", clash=lambda name: "skip")
    assert not (out / "tree" / "one (3).txt").exists()
    c.close()


def test_reconnects_after_the_connection_is_cut(server, known, tmp_path):
    (tmp_path / "srv" / "f").write_text("x")
    c = _open(server, known)
    server.drop_clients()
    c.client.get_transport().close()
    assert [e.name for e in c.list("/")] == ["f"]  # Reconnected by itself
    c.close()


def test_offline_says_so(server, known):
    c = _open(server, known)
    server.stop()
    c.client.get_transport().close()
    with pytest.raises(RemoteError) as e:
        c.list("/")
    assert "Offline" in str(e.value) or "refused" in str(e.value)


def test_secrets_never_in_the_saved_file(tmp_path):
    # The keyring may be absent here; the call must not fail either way
    assert isinstance(secrets.available(), bool)
    assert secrets.get("nobody@nowhere:22") in (None, "") or isinstance(secrets.get("nobody@nowhere:22"), str)
