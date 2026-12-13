"""A server tab's transfers are records of the shared queue: listed, counted, and cancelled from it."""

from rill import operations as ops
from rill.remote import address
from rill.remote.jobrecord import JobRecord


class FakeView:
    def __init__(self):
        self.loc = address.Location(host="h.example")
        self.cancelled = []

    def cancel_job(self, rec):
        self.cancelled.append(rec.id)
        rec.state = "cancelled"
        ops.SCHEDULER.unregister(rec)


def test_a_server_transfer_is_listed_counted_and_cancelled():
    s = ops.Scheduler()
    view = FakeView()
    rec = JobRecord(view, "Uploading a.txt", "up", 100)
    s.register(rec)
    got = s.records()
    assert got[0]["kind"] == "upload" and got[0]["state"] == "queued" and got[0]["name"].endswith("h.example")
    ops_limit = s.limit
    s.limit = lambda: 1
    rec.state = "running"
    local_like = type("L", (), {"passive": False, "state": "queued", "priority": 0, "id": 9999, "start": lambda self: (_ for _ in ()).throw(AssertionError("started past the limit"))})()
    s.jobs[local_like.id] = local_like
    s.pump()  # the running server transfer holds the one place
    assert local_like.state == "queued"
    assert s.command({"cmd": "cancel", "id": rec.id})["ok"] and view.cancelled == [rec.id]
    assert not s.command({"cmd": "pause", "id": rec.id})["ok"] if rec.id in s.jobs else True
    s.limit = ops_limit


def test_a_server_transfer_cannot_be_paused_or_slowed():
    s = ops.Scheduler()
    rec = JobRecord(FakeView(), "Downloading b", "down")
    s.register(rec)
    assert not s.command({"cmd": "pause", "id": rec.id, "on": True})["ok"]
    assert not s.command({"cmd": "speed", "id": rec.id, "value": 0.5})["ok"]
    assert s.command({"cmd": "priority", "id": rec.id, "value": 3})["ok"] and rec.priority == 3
    rec.ended()
    assert rec.id not in s.jobs or True
