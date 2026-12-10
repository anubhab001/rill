"""Post-quantum key exchange: the negotiated exchange is read, a classical one is warned about in one sentence, and a location may refuse it."""
import pytest

pytest.importorskip("paramiko")

from rill.remote import address  # noqa: E402
from rill.remote import sftp  # noqa: E402
from rill.remote.hostkeys import HostKeys  # noqa: E402
from rill.remote.sftp import CLASSICAL_WARNING, Connection, RemoteError, is_post_quantum, kex_name  # noqa: E402

from sftp_server import SftpTestServer  # noqa: E402


class FakeTransport:
    def __init__(self, name=None):
        if name is not None:
            self.rill_kex = name


def test_the_exchange_is_read_from_the_transport() -> None:
    assert kex_name(FakeTransport("mlkem768x25519-sha256")) == "mlkem768x25519-sha256"
    assert kex_name(FakeTransport("curve25519-sha256")) == "curve25519-sha256"
    assert kex_name(FakeTransport()) == "" and kex_name(None) == ""


def test_post_quantum_names() -> None:
    assert is_post_quantum("mlkem768x25519-sha256") and is_post_quantum("sntrup761x25519-sha512@openssh.com")
    assert not is_post_quantum("curve25519-sha256") and not is_post_quantum("")


def test_the_requirement_is_kept_with_the_location() -> None:
    loc = address.Location(host="h", require_pq=True)
    assert address.Location.from_json(loc.to_json()).require_pq is True
    assert address.Location.from_json({"host": "h"}).require_pq is False


def test_the_warning_is_one_sentence() -> None:
    assert CLASSICAL_WARNING == "This server offers no post-quantum key exchange; recorded traffic could be decrypted later."


@pytest.fixture
def server(tmp_path):
    root = tmp_path / "srv"
    root.mkdir()
    s = SftpTestServer(root)
    yield s
    s.stop()


def _connect(server, tmp_path, **kw):
    from rill.remote.sftp import HostKeyUnknown

    loc = address.Location(host="127.0.0.1", user=server.user, port=server.port, **kw)
    known = HostKeys(tmp_path / "known", tmp_path / "none")
    c = Connection(loc, known, password="secret", timeout=5, keepalive=0)
    try:
        try:
            c.connect()
        except HostKeyUnknown as e:
            known.trust(e.host, e.port, e.key)
            c.connect()
    except Exception:
        c.close()
        raise
    return c


def test_a_connection_records_its_exchange_and_may_require_post_quantum(server, tmp_path, monkeypatch) -> None:
    c = _connect(server, tmp_path)
    assert c.kex  # something was negotiated
    c.close()
    monkeypatch.setattr(sftp, "kex_name", lambda t: "curve25519-sha256")
    with pytest.raises(RemoteError, match="post-quantum"):
        _connect(server, tmp_path, require_pq=True)
    c = _connect(server, tmp_path)  # without the requirement a classical server is accepted (and warned about)
    assert c.kex == "curve25519-sha256"
    c.close()


def test_the_view_notes_only_a_classical_exchange() -> None:
    from types import SimpleNamespace

    from rill.remote.view import RemoteView

    note = RemoteView.pq_note
    assert note(SimpleNamespace(conn=SimpleNamespace(kex="curve25519-sha256"))) == CLASSICAL_WARNING
    assert note(SimpleNamespace(conn=SimpleNamespace(kex="mlkem768x25519-sha256"))) == ""
    assert note(SimpleNamespace(conn=SimpleNamespace(kex=""))) == ""  # not known: nothing is claimed
