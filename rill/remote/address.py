"""Addresses of remote folders: `sftp://user@host:port/path` (also `scp://`), the short form `user@host:port/path`, or a host alone (a name in the user's ssh configuration)."""

from __future__ import annotations

import re
from dataclasses import dataclass
from urllib.parse import quote, unquote

SCHEMES = ("sftp://", "scp://", "ssh://")


@dataclass
class Location:
    """A saved or typed remote location; nothing secret is kept here."""

    host: str
    user: str = ""
    port: int = 22
    folder: str = ""  # Empty: the user's home folder on the server
    name: str = ""
    key_file: str = ""
    # Advanced options, kept with the saved location (0 or -1: the default of Settings)
    timeout: int = 0  # Seconds to wait for the server
    keepalive: int = -1  # Seconds between keep-alive messages; 0: none
    compression: bool = False
    host_key_policy: str = "ask"  # ask: unknown hosts are asked about; strict: refused
    jump: str = ""  # A host to go through: user@host:port
    require_pq: bool = False  # Refuse a server that offers no post-quantum key exchange

    def label(self) -> str:
        return self.name or (f"{self.user}@{self.host}" if self.user else self.host)

    def key(self) -> str:
        """What identifies the connection: user, host and port."""
        return f"{self.user}@{self.host}:{self.port}"

    def to_json(self) -> dict:
        return {"name": self.name, "host": self.host, "port": self.port, "user": self.user,
                "key_file": self.key_file, "folder": self.folder, "timeout": self.timeout,
                "keepalive": self.keepalive, "compression": self.compression, "host_key_policy": self.host_key_policy,
                "jump": self.jump, "require_pq": self.require_pq}

    @staticmethod
    def from_json(d: dict) -> "Location":
        return Location(host=str(d.get("host", "")), user=str(d.get("user", "")), port=int(d.get("port") or 22),
                        folder=str(d.get("folder") or ""), name=str(d.get("name", "")), key_file=str(d.get("key_file", "")),
                        timeout=int(d.get("timeout") or 0), keepalive=int(d.get("keepalive", -1)), compression=bool(d.get("compression", False)),
                        host_key_policy=str(d.get("host_key_policy") or "ask"), jump=str(d.get("jump", "")), require_pq=bool(d.get("require_pq", False)))


def is_remote(text: str) -> bool:
    return text.lower().startswith(SCHEMES)


_SHORT = re.compile(r"^(?:(?P<user>[^@/\s:]+)@)?(?P<host>\[[0-9a-fA-F:]+\]|[A-Za-z0-9._-]+)(?::(?P<port>\d+))?(?P<path>/.*)?$")


def parse(text: str) -> Location | None:
    """The location in an address, or None when the text is not one."""
    text = text.strip()
    for scheme in SCHEMES:
        if text.lower().startswith(scheme):
            text = text[len(scheme):]
            break
    else:
        if "@" not in text:
            return None  # a bare word is a local name
    m = _SHORT.match(text)
    if not m:
        return None
    port = int(m.group("port") or 22)
    if not 0 < port < 65536:
        return None
    host = m.group("host").strip("[]")
    folder = unquote(m.group("path") or "")
    return Location(host=host, user=unquote(m.group("user") or ""), port=port, folder=folder)


def make(loc: Location, folder: str | None = None) -> str:
    """The address of `folder` (the location's own when None) on a location."""
    path = loc.folder if folder is None else folder
    user = quote(loc.user, safe="") + "@" if loc.user else ""
    host = f"[{loc.host}]" if ":" in loc.host else loc.host
    port = f":{loc.port}" if loc.port != 22 else ""
    return f"sftp://{user}{host}{port}{quote(path, safe='/')}"
