"""What the windows share about remote locations: the saved list, the known hosts, and one connection per location (several tabs may show the same server)."""

from __future__ import annotations

from pathlib import Path

from . import secrets
from .address import Location
from .hostkeys import HostKeys
from .sftp import Connection
from .store import Store


class Manager:
    def __init__(self, config_dir: Path) -> None:
        self.config_dir = Path(config_dir)
        self.store = Store(self.config_dir / "remote.json")
        self.known = HostKeys(self.config_dir / "known_hosts")
        self._conns: dict[str, Connection] = {}
        self._users: dict[str, int] = {}
        self.timeout = 15
        self.keepalive = 30

    def acquire(self, loc: Location) -> Connection:
        """The shared connection of a location (not yet connected when new)."""
        key = loc.key()
        c = self._conns.get(key)
        if c is None:
            c = Connection(loc, self.known, password=secrets.get(key), timeout=self.timeout, keepalive=self.keepalive)
            self._conns[key] = c
        self._users[key] = self._users.get(key, 0) + 1
        return c

    def release(self, loc: Location) -> None:
        key = loc.key()
        self._users[key] = self._users.get(key, 1) - 1
        if self._users[key] <= 0:
            self._users.pop(key, None)
            c = self._conns.pop(key, None)
            if c is not None:
                c.close()

    def close_all(self) -> None:
        for c in self._conns.values():
            c.close()
        self._conns.clear()
        self._users.clear()


_manager: list[Manager] = []


def manager() -> Manager:
    """The one shared Manager, its files beside the settings."""
    if not _manager:
        from .. import theme as theme_module

        _manager.append(Manager(theme_module.theme_path().parent))
    return _manager[0]


def set_manager(m: Manager | None) -> None:
    """For the tests: a Manager with a folder of its own."""
    _manager.clear()
    if m is not None:
        _manager.append(m)
