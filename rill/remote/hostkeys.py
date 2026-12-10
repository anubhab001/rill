"""Known hosts: Rill's own file (written when a key is trusted) and the user's `~/.ssh/known_hosts` (read, never written)."""

from __future__ import annotations

import base64
import hashlib
import os
from pathlib import Path

import paramiko


def fingerprint(key: paramiko.PKey) -> str:
    """SHA256 fingerprint as ssh shows it."""
    digest = hashlib.sha256(key.asbytes()).digest()
    return "SHA256:" + base64.b64encode(digest).decode().rstrip("=")


def entry_name(host: str, port: int) -> str:
    return host if port == 22 else f"[{host}]:{port}"


class HostKeys:
    def __init__(self, own_file: Path, user_file: Path | None = None) -> None:
        self.own_file = Path(own_file)
        self.user_file = Path(user_file) if user_file else Path.home() / ".ssh" / "known_hosts"
        self.keys = paramiko.HostKeys()
        for f in (self.user_file, self.own_file):
            try:
                if f.is_file():
                    self.keys.load(str(f))
            except (OSError, paramiko.SSHException):
                pass  # An unreadable file counts as empty

    def state(self, host: str, port: int, key: paramiko.PKey) -> str:
        """One of known, unknown, changed."""
        known = self.keys.lookup(entry_name(host, port))
        if known is None:
            return "unknown"
        mine = known.get(key.get_name())
        if mine is not None:
            return "known" if mine == key else "changed"
        return "changed"  # The host is known by another kind of key

    def known_fingerprint(self, host: str, port: int) -> str:
        known = self.keys.lookup(entry_name(host, port))
        return ", ".join(fingerprint(k) for k in known.values()) if known else ""

    def trust(self, host: str, port: int, key: paramiko.PKey) -> None:
        self.keys.add(entry_name(host, port), key.get_name(), key)
        self.own_file.parent.mkdir(parents=True, exist_ok=True)
        lead = ""
        if self.own_file.exists():
            try:
                lead = "" if self.own_file.read_bytes()[-1:] in (b"\n", b"") else "\n"  # A last line without its newline must not swallow this one
            except OSError:
                pass
        # Owner only where the system has such a thing (on Windows the folder's rights apply)
        fd = os.open(self.own_file, os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
        with os.fdopen(fd, "a", encoding="utf-8", newline="\n") as f:
            f.write(f"{lead}{entry_name(host, port)} {key.get_name()} {key.get_base64()}\n")

    def forget(self, host: str, port: int) -> None:
        """Remove the host from Rill's own file (the user's file is never changed)."""
        name = entry_name(host, port)
        if self.own_file.is_file():
            keep = [ln for ln in self.own_file.read_text(encoding="utf-8").splitlines() if ln.split(" ", 1)[0] != name]
            tmp = self.own_file.with_name(self.own_file.name + ".tmp")
            fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as f:
                f.write("\n".join(keep) + ("\n" if keep else ""))
            os.replace(tmp, self.own_file)
        self.__init__(self.own_file, self.user_file)
