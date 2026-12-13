"""A transfer of a server's tab as a record of the shared queue: the tab keeps its own queue (one transfer at a time on a connection), and each transfer is registered with operations.SCHEDULER, so the transfer channel lists it with the copies and moves, it counts toward Transfers at once while it runs, and Cancel and Priority reach it."""

from __future__ import annotations

from .. import operations, shared_transfers


class JobRecord:
    passive = True  # the scheduler never starts it: the tab does

    def __init__(self, view, label: str, direction: str, total: int = 0) -> None:
        self.view, self.label, self.direction = view, label, direction
        self.id = next(operations._ids)
        self.state, self.priority, self.speed, self.error = "queued", 0, 1.0, ""
        self.done, self.total = 0, total
        self.cancelled = False

    def record(self) -> dict:
        kind = "upload" if self.direction == "up" else "download"
        return shared_transfers.record(self.id, kind, f"{self.label} - {self.view.loc.host}", self.done, self.total, 0.0, self.state, self.speed, self.priority, self.error)

    def cancel(self) -> None:
        self.cancelled = True
        self.view.cancel_job(self)

    def began(self) -> None:
        self.state = "running"
        operations.SCHEDULER.pump()

    def ended(self, error: str = "") -> None:
        self.state, self.error = ("failed" if error else "cancelled" if self.cancelled else "done"), error
        operations.SCHEDULER.unregister(self)
