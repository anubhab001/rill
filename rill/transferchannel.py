"""The transfer channel (Settings > Transfer channel, off by default): a local socket (a named pipe on Windows, a Unix socket elsewhere) that another program on this computer, such as Clipo, may use to see Rill's copies and moves and to pause, slow, rank or cancel them. Line-delimited JSON with a version number:

    {"v": 1, "cmd": "list"}                          -> {"v": 1, "ok": true, "transfers": [record, ...]}
    {"v": 1, "cmd": "pause", "id": 3, "on": true}    -> {"v": 1, "ok": true}
    speed, priority, cancel, order as in shared_transfers.dispatch

The records are those of shared_transfers.record. Only the user who runs Rill may connect (the socket's own permissions); nothing leaves the computer."""

from __future__ import annotations

import getpass
import json

from PySide6.QtCore import QObject
from PySide6.QtNetwork import QLocalServer

from . import operations, shared_transfers

VERSION = shared_transfers.VERSION


def server_name() -> str:
    return f"rill-transfers-{getpass.getuser()}"


def answer(line: bytes, scheduler=None) -> dict:
    """The reply to one line (a pure function, so it is tested without a socket)."""
    sched = scheduler or operations.SCHEDULER
    try:
        msg = json.loads(line.decode("utf-8"))
        if not isinstance(msg, dict):
            raise ValueError
    except ValueError:
        return {"v": VERSION, "ok": False, "error": "not a JSON object"}
    if msg.get("v", VERSION) != VERSION:
        return {"v": VERSION, "ok": False, "error": f"version {VERSION} only"}
    if msg.get("cmd") == "list":
        return {"v": VERSION, "ok": True, "transfers": sched.records()}
    if msg.get("cmd") in ("add", "retry"):  # Rill's transfers are made by the window, not asked for from outside
        return {"v": VERSION, "ok": False, "error": "unknown command"}
    return {"v": VERSION, **shared_transfers.dispatch(sched, msg)}


class Channel(QObject):
    def __init__(self, name: str | None = None, scheduler=None, parent=None) -> None:
        super().__init__(parent)
        self.scheduler = scheduler
        self.server = QLocalServer(self)
        self.server.setSocketOptions(QLocalServer.UserAccessOption)
        QLocalServer.removeServer(name or server_name())
        self.ok = self.server.listen(name or server_name())
        self.server.newConnection.connect(self._connection)

    def _connection(self) -> None:
        sock = self.server.nextPendingConnection()
        if sock is None:
            return
        sock.readyRead.connect(lambda s=sock: self._read(s))

    def _read(self, sock) -> None:
        while sock.canReadLine():
            line = bytes(sock.readLine()).strip()
            if line:
                sock.write((json.dumps(answer(line, self.scheduler)) + "\n").encode("utf-8"))
        sock.flush()

    def close(self) -> None:
        from PySide6.QtNetwork import QLocalSocket

        self.server.close()
        for s in self.server.findChildren(QLocalSocket):
            s.blockSignals(True)  # no more reading from a socket that is going
            s.abort()
