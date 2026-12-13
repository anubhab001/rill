"""Post-quantum policy for every tool, one source: which channels are post-quantum, one plain warning for those that are not, and the setting that requires post-quantum.

A tool that makes its own key exchange uses the hybrid X25519 and ML-KEM-768 (and says "pq" here). A channel it does not control is judged by its address:

- "pq": the tool's own hybrid exchange, or a local path or loopback address (nothing travels).
- "hybrid": https where the TLS library offers a hybrid group by default (OpenSSL 3.5 and later, X25519MLKEM768).
- "classical": https, ssh, ftps, ipps with a TLS or SSH library that has no hybrid group: a recorded session could be read later by a quantum computer.
- "none": http, ftp, a raw printer socket, or an address of an unknown kind: nothing protects it at all.

assess() gives the level and one sentence; gate() raises PQRequired when the setting require_pq is on and the level is below "hybrid", and otherwise passes the sentence to a warn function (once for each host). The setting is a plain boolean, "require_pq", in each tool's settings, off by default so that an ordinary web address still works; the warning is shown either way. One copy of this file lives in each tool's package (a test keeps them alike); no tool is named in it.
"""

from __future__ import annotations

import ipaddress
import ssl
from dataclasses import dataclass
from urllib.parse import urlparse

SETTING = "require_pq"
LEVELS = ("pq", "hybrid", "classical", "none")
OK = ("pq", "hybrid")
WARNINGS = {
    "classical": "This connection uses a pre-quantum key exchange, so a recorded session could be read later by a quantum computer.",
    "none": "This connection is not encrypted and not post-quantum.",
}
_ENCRYPTED = {"https", "ssh", "sftp", "ftps", "ipps", "wss", "git+ssh", "ssh+git"}
_PLAIN = {"http", "ftp", "ipp", "socket", "ws", "git", "lpd", "telnet"}


class PQRequired(Exception):
    """The setting require_pq is on and the channel is not post-quantum."""


@dataclass(frozen=True)
class Channel:
    level: str
    host: str = ""
    warning: str = ""

    @property
    def ok(self) -> bool:
        return self.level in OK


def tls_hybrid() -> bool:
    """Whether this Python's TLS library offers a hybrid post-quantum group by default (OpenSSL 3.5 or later)."""
    return ssl.OPENSSL_VERSION_INFO >= (3, 5)


def _local(host: str) -> bool:
    if host in ("", "localhost"):
        return True
    try:
        return ipaddress.ip_address(host.strip("[]")).is_loopback
    except ValueError:
        return False


def assess(address: str, own_exchange: bool = False) -> Channel:
    """The channel to an address (a URL, "scp-like" user@host:path, or a file path). own_exchange: the tool runs its own hybrid exchange over it, whatever the transport."""
    a = (address or "").strip()
    if own_exchange:
        return Channel("pq", urlparse(a).hostname or "")
    u = urlparse(a)
    scheme = u.scheme.lower()
    if len(scheme) == 1 or not scheme:  # A drive letter, a plain path or user@host:path
        if "@" in a and ":" in a.split("@", 1)[1] and "/" not in a.split("@", 1)[1].split(":", 1)[0]:
            return Channel("hybrid" if tls_hybrid() else "classical", a.split("@", 1)[1].split(":", 1)[0], "" if tls_hybrid() else WARNINGS["classical"])
        return Channel("pq", "")
    if scheme == "file":
        return Channel("pq", "")
    host = u.hostname or ""
    if _local(host):
        return Channel("pq", host)
    if scheme in _ENCRYPTED:
        if scheme in ("https", "wss", "ftps", "ipps") and tls_hybrid():
            return Channel("hybrid", host)
        return Channel("classical", host, WARNINGS["classical"])
    return Channel("none", host, WARNINGS["none"])


def gate(address: str, require_pq: bool = False, warn=None, seen: set | None = None, own_exchange: bool = False) -> Channel:
    """assess(), then refuse when require_pq and the level is below hybrid, else warn(sentence) once for each host (seen holds the hosts already warned about)."""
    ch = assess(address, own_exchange)
    if ch.ok:
        return ch
    if require_pq:
        raise PQRequired(f"{ch.warning} Post-quantum is required (setting {SETTING}).")
    if warn is not None and (seen is None or ch.host not in seen):
        if seen is not None:
            seen.add(ch.host)
        warn(ch.warning)
    return ch
