"""Security of the remote part: hostile names, links and loops, endless files and listings, stalled channels, host key files, programs from a server."""

import os
import stat as stat_mod
import subprocess
import sys

import pytest

pytest.importorskip("paramiko")

import paramiko  # noqa: E402

from rill.remote import address, safety  # noqa: E402
from rill.remote.hostkeys import HostKeys  # noqa: E402
from rill.remote.sftp import Connection, Entry, HostKeyUnknown, RemoteError  # noqa: E402

from sftp_server import SftpTestServer  # noqa: E402


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "srv"
    root.mkdir()
    s = SftpTestServer(root)
    yield s
    s.stop()


def _open(server, tmp_path):
    known = HostKeys(tmp_path / "known", tmp_path / "none")
    loc = address.Location(host="127.0.0.1", user=server.user, port=server.port)
    c = Connection(loc, known, password="secret", timeout=5, keepalive=0)
    with pytest.raises(HostKeyUnknown) as e:
        c.connect()
    known.trust(e.value.host, e.value.port, e.value.key)
    c.connect()
    return c


@pytest.mark.parametrize("name", ["..", ".", "..\\..\\evil.txt", "a/b", "C:\\x", "C:evil", "CON", "nul.txt", "COM1", "lpt9.log", "x.", "x ", "a<b>c", "tab\tname", "bell\x07",
                                  "name:stream", "", "...", "a" * 500 + ".txt", "\x00"])
def test_safe_name_cannot_leave_the_folder(name, tmp_path):
    s = safety.safe_name(name)
    assert s and s not in (".", "..")
    assert not any(c in s for c in '/\\:<>"|?*\x00') and all(ord(c) >= 32 for c in s)
    assert not s.endswith((" ", ".")) and len(s) <= safety.MAX_NAME
    assert not safety._RESERVED.match(s)
    assert safety.inside(tmp_path, tmp_path / s)


def test_normal_names_are_kept():
    assert safety.safe_name("report 2026 (final).tar.gz") == "report 2026 (final).tar.gz"
    assert safety.safe_name("\u0985\u0986.txt") == "\u0985\u0986.txt"


def test_download_tree_keeps_hostile_names_in_the_folder(server, tmp_path, monkeypatch):
    c = _open(server, tmp_path)
    landed = []
    monkeypatch.setattr(c, "stat", lambda p: Entry("x", False, 1))
    monkeypatch.setattr(c, "download", lambda r, local, *a, **k: landed.append(local))
    out = tmp_path / "out" / "deep"
    out.mkdir(parents=True)
    for remote in ("/d/..\\..\\evil.txt", "/d/CON", "/d/a:b", "/.."):
        c.download_tree(remote, out)
    assert landed and all(p.parent == out for p in landed), landed
    assert not (tmp_path / "evil.txt").exists()


def test_download_refuses_a_local_link_that_leads_out(server, tmp_path, monkeypatch):
    c = _open(server, tmp_path)
    out, elsewhere = tmp_path / "out", tmp_path / "elsewhere"
    out.mkdir()
    elsewhere.mkdir()
    try:
        os.symlink(elsewhere, out / "d", target_is_directory=True)
    except OSError:
        pytest.skip("no right to make links here")
    monkeypatch.setattr(c, "stat", lambda p: Entry("d", False, 1))
    with pytest.raises(RemoteError):
        c.download_tree("/d", out)


def test_listing_drops_names_that_walk_out(server, tmp_path, monkeypatch):
    c = _open(server, tmp_path)

    def fake(self, path):
        for n in ("ok.txt", "..", "a/b", "x\x00y", ".", ""):
            a = paramiko.SFTPAttributes()
            a.filename, a.st_mode, a.st_size = n, stat_mod.S_IFREG | 0o644, 1
            yield a

    monkeypatch.setattr(paramiko.SFTPClient, "listdir_iter", fake)
    assert [e.name for e in c.list("/")] == ["ok.txt"]


def test_huge_listing_is_cut_off(server, tmp_path, monkeypatch):
    for i in range(30):
        (tmp_path / "srv" / f"f{i}.txt").write_text("x")
    c = _open(server, tmp_path)
    monkeypatch.setattr(safety, "MAX_ENTRIES", 10)
    with pytest.raises(RemoteError, match="more than"):
        c.list("/")


def test_endless_file_stops_at_the_announced_size(server, tmp_path, monkeypatch):
    (tmp_path / "srv" / "big.bin").write_bytes(b"x" * 200_000)
    c = _open(server, tmp_path)
    real = paramiko.SFTPClient.stat

    def claim(self, path):
        a = real(self, path)
        a.st_size = 1000  # The server says 1000 bytes and sends more
        return a

    monkeypatch.setattr(paramiko.SFTPClient, "stat", claim)
    c.download("/big.bin", tmp_path / "got.bin")
    assert (tmp_path / "got.bin").stat().st_size == 1000


def test_transfer_channel_has_a_timeout(server, tmp_path):
    c = _open(server, tmp_path)
    ch = c.channel()
    try:
        assert ch.get_channel().gettimeout() == c.timeout * 4
    finally:
        ch.close()


def test_links_to_folders_inside_a_folder_are_not_followed(server, tmp_path, monkeypatch):
    c = _open(server, tmp_path)
    seen = []

    def stat(p):
        return Entry(p, p in ("/t", "/t/real", "/t/loop"), 1)

    def lst(p):
        if p == "/t":
            return [Entry("real", True, 0), Entry("loop", False, 0, is_link=True), Entry("f.txt", False, 1)]
        return []

    monkeypatch.setattr(c, "stat", stat)
    monkeypatch.setattr(c, "list", lst)
    monkeypatch.setattr(c, "download", lambda r, local, *a, **k: seen.append(r))
    out = tmp_path / "out"
    out.mkdir()
    c.download_tree("/t", out)
    assert "/t/f.txt" in seen
    assert not (out / "t" / "loop").exists() and (out / "t" / "real").is_dir()


def test_endlessly_nested_folders_stop(server, tmp_path, monkeypatch):
    c = _open(server, tmp_path)
    monkeypatch.setattr(c, "stat", lambda p: Entry(p, True))
    monkeypatch.setattr(c, "list", lambda p: [Entry("d", True)])
    out = tmp_path / "out"
    out.mkdir()
    with pytest.raises(RemoteError, match="nested"):
        c.download_tree("/loop", out)
    with pytest.raises(RemoteError, match="nested"):
        c.tree_size("/loop")


def test_upload_does_not_follow_folder_links_inside_a_folder(server, tmp_path):
    c = _open(server, tmp_path)
    src = tmp_path / "src"
    (src / "sub").mkdir(parents=True)
    (src / "a.txt").write_text("a")
    try:
        os.symlink(tmp_path, src / "up", target_is_directory=True)  # A loop back to the parent
    except OSError:
        if sys.platform != "win32" or subprocess.run(["cmd", "/c", "mklink", "/J", str(src / "up"), str(tmp_path)], capture_output=True).returncode:
            pytest.skip("no right to make links here")
    c.upload_tree(src, "/")
    assert (tmp_path / "srv" / "src" / "a.txt").exists() and not (tmp_path / "srv" / "src" / "up").exists()


def test_old_signature_algorithms_are_switched_off(server, tmp_path):
    c = _open(server, tmp_path)
    off = c.client.get_transport().disabled_algorithms or {}
    assert "ssh-rsa" in off.get("pubkeys", []) and "ssh-dss" in off.get("keys", [])


def test_invalid_host_name_is_refused(tmp_path):
    for bad in ("a;calc", "-oProxyCommand=x", "a b", "h`id`"):
        c = Connection(address.Location(host=bad), HostKeys(tmp_path / "k", tmp_path / "n"))
        with pytest.raises(RemoteError, match="not valid"):
            c.connect()


def test_trusted_keys_file_is_owner_only_and_survives_a_missing_newline(tmp_path):
    k = paramiko.ECDSAKey.generate()
    own = tmp_path / "known"
    own.write_text("other ssh-ed25519 AAAA")  # No newline at the end
    h = HostKeys(own, tmp_path / "none")
    h.trust("h.example", 22, k)
    lines = own.read_text().splitlines()
    assert len(lines) == 2 and lines[1].startswith("h.example ")
    if os.name == "posix":
        os.chmod(own, 0o644)
        own.unlink()
        h.trust("h.example", 22, k)
        assert stat_mod.S_IMODE(own.stat().st_mode) == 0o600
        h.forget("h.example", 22)
        assert stat_mod.S_IMODE(own.stat().st_mode) == 0o600


def test_risky_files():
    for n in ("a.exe", "A.BAT", "x.ps1", "y.lnk", "z.Js", "t.sh", "m.docm"):
        assert safety.is_risky(n), n
    for n in ("a.txt", "b.png", "c.pdf", "exe"):
        assert not safety.is_risky(n), n


def test_zone_identifier_is_written_on_windows(tmp_path):
    f = tmp_path / "a.exe"
    f.write_bytes(b"MZ")
    safety.mark_from_internet(f)
    if sys.platform == "win32":
        try:
            assert "ZoneId=3" in open(str(f) + ":Zone.Identifier").read()
        except OSError:
            pytest.skip("not NTFS")


def test_downloaded_program_is_marked(server, tmp_path):
    (tmp_path / "srv" / "tool.exe").write_bytes(b"MZ")
    c = _open(server, tmp_path)
    out = tmp_path / "out"
    out.mkdir()
    c.download_tree("/tool.exe", out)
    if sys.platform == "win32":
        try:
            assert "ZoneId=3" in open(str(out / "tool.exe") + ":Zone.Identifier").read()
        except OSError:
            pytest.skip("not NTFS")
