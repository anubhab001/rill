"""Transfers on the shared queue: an id and a record each, the limit at once, priority, pause, slow, cancel, and the channel."""

import json
import time

from PySide6.QtCore import QCoreApplication
from PySide6.QtNetwork import QLocalSocket
from PySide6.QtWidgets import QApplication

from rill import operations as ops
from rill import shared_transfers, transferchannel


def fresh(limit=1):
    s = ops.Scheduler()
    s.limit = lambda: limit
    return s


def make(tmp_path, name, size=10):
    src = tmp_path / name
    src.write_bytes(b"x" * size)
    out = tmp_path / "out"
    out.mkdir(exist_ok=True)
    return ops.Transfer([str(src)], str(out), move=False)


def test_a_record_follows_the_schema(tmp_path):
    t = make(tmp_path, "a.bin")
    rec = t.record()
    assert shared_transfers.valid_record(rec) and rec["id"] == t.id and rec["kind"] == "copy" and rec["name"] == "a.bin" and rec["state"] == "queued"
    assert make(tmp_path, "b.bin").id == t.id + 1


def test_the_limit_holds_a_second_transfer_until_the_first_ends(tmp_path):
    QApplication.instance() or QApplication([])
    s = fresh(1)
    a, b = make(tmp_path, "a.bin"), make(tmp_path, "b.bin")
    a.pause(True)  # a keeps the one place while paused
    s.submit(a)
    s.submit(b)
    assert (a.state, b.state) == ("running", "queued")
    a.pause(False)
    a.wait(5000)
    for _ in range(100):
        QCoreApplication.processEvents()
        if b.state != "queued":
            break
        time.sleep(0.02)
    b.wait(5000)
    assert (tmp_path / "out" / "a.bin").exists() and (tmp_path / "out" / "b.bin").exists()


def test_priority_and_order_decide_who_goes_next(tmp_path):
    QApplication.instance() or QApplication([])
    s = fresh(1)
    first, low, high = make(tmp_path, "f.bin"), make(tmp_path, "l.bin"), make(tmp_path, "h.bin")
    first.pause(True)
    for t in (first, low, high):
        s.submit(t)
    assert s.command({"cmd": "priority", "id": high.id, "value": 5})["ok"]
    assert shared_transfers.pick_next(s.jobs.values()) is high
    assert s.command({"cmd": "order", "ids": [low.id, high.id]})["ok"] and shared_transfers.pick_next(s.jobs.values()) is low
    assert s.command({"cmd": "speed", "id": low.id, "value": 0.2})["ok"] and low.speed == 0.2
    assert s.command({"cmd": "pause", "id": first.id, "on": True})["ok"] and first.state == "paused"
    assert not s.command({"cmd": "cancel", "id": 999})["ok"] and not s.command({"cmd": "nonsense"})["ok"]
    for t in (low, high, first):  # the queued ones first: ending the running one would start them
        s.command({"cmd": "cancel", "id": t.id})
    first.wait(3000)
    for t in (first, low, high):
        t.wait(3000)


def test_cancelling_a_queued_transfer_ends_it_at_once(tmp_path):
    QApplication.instance() or QApplication([])
    s = fresh(1)
    a, b = make(tmp_path, "a.bin"), make(tmp_path, "b.bin")
    a.pause(True)
    s.submit(a)
    s.submit(b)
    seen = []
    b.finished_step.connect(lambda step, text: seen.append((step, text)))
    s.cancel(b.id)
    assert b.id not in s.jobs and b.cancelled and seen == [(None, "Cancelled")]
    s.cancel(a.id)
    a.wait(3000)


def test_the_channel_answers_in_lines_of_json(tmp_path):
    QApplication.instance() or QApplication([])
    s = fresh(1)
    t = make(tmp_path, "c.bin")
    t.pause(True)
    s.submit(t)
    ch = transferchannel.Channel(f"rill-test-{int(time.time() * 1000)}", s)
    assert ch.ok
    sock = QLocalSocket()
    sock.connectToServer(ch.server.serverName())
    assert sock.waitForConnected(3000)

    def ask(msg):
        sock.write((json.dumps(msg) + "\n").encode())
        sock.flush()
        for _ in range(100):
            QCoreApplication.processEvents()
            if sock.canReadLine():
                return json.loads(bytes(sock.readLine()))
            time.sleep(0.02)
        raise AssertionError("no answer")

    got = ask({"v": 1, "cmd": "list"})
    assert got["ok"] and got["transfers"][0]["id"] == t.id and shared_transfers.valid_record(got["transfers"][0])
    assert ask({"v": 1, "cmd": "speed", "id": t.id, "value": 0.5})["ok"] and t.speed == 0.5
    assert not ask({"v": 2, "cmd": "list"})["ok"] and not ask({"v": 1, "cmd": "add", "url": "x"})["ok"]
    assert transferchannel.answer(b"nonsense", s)["ok"] is False
    sock.abort()
    ch.close()
    for _ in range(5):
        QCoreApplication.processEvents()
    s.cancel(t.id)
    t.cancel()
    t.wait(3000)
