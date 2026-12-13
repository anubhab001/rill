"""The transfer schema and the commands of a transfer queue, one source for every tool (copies, moves and downloads).

A transfer is a record of these fields (the schema of the transfer channel):

    id, kind ("download", "copy", "move", ...), name, done, total, rate, state, speed, priority, error

The commands are the messages of the channel: {"cmd": "pause", "id": N, "on": true}, {"cmd": "speed", "id": N, "value": 0.5}, {"cmd": "priority", "id": N, "value": 2}, {"cmd": "cancel", "id": N}, {"cmd": "order", "ids": [...]}; a queue that can also adds and retries understands {"cmd": "add", ...} and {"cmd": "retry", "id": N}. A queue is any object with pause(id, on), set_speed(id, value), set_priority(id, value), cancel(id) and order(ids); dispatch() runs a message on it and answers {"ok": true} or {"ok": false, "error": text}.

Priority: a higher number runs first, the older first among equals. Speed: 1 full, 0.5 half, 0.2 slow (a fraction of the rate the transfer would have). The module has no Qt and uses the standard library only. One copy lives in each tool's package (a test keeps them alike); no tool is named in it.
"""

from __future__ import annotations

import threading
import time

VERSION = 1
STATES = ("queued", "running", "paused", "done", "failed", "cancelled")
FIELDS = ("id", "kind", "name", "done", "total", "rate", "state", "speed", "priority", "error")
SPEEDS = (1.0, 0.5, 0.2)
COMMANDS = ("pause", "speed", "priority", "cancel", "order", "add", "retry")
MIN_SPEED = 0.05


def clamp_speed(value) -> float:
    return max(MIN_SPEED, min(1.0, float(value)))


def record(id, kind: str, name: str, done: int = 0, total: int = 0, rate: float = 0.0, state: str = "queued", speed: float = 1.0, priority: int = 0, error: str = "", **more) -> dict:
    """One record of the schema (more fields, such as "url", ride along; a reader ignores what it does not know)."""
    return {"id": id, "kind": kind, "name": name, "done": done, "total": total, "rate": rate, "state": state, "speed": speed, "priority": priority, "error": error, **more}


def valid_record(rec) -> bool:
    """Whether a record has every field of the schema with a sensible value."""
    if not isinstance(rec, dict) or any(f not in rec for f in FIELDS):
        return False
    return rec["state"] in STATES and isinstance(rec["done"], (int, float)) and isinstance(rec["total"], (int, float)) and 0 < rec["speed"] <= 1.0 and rec["done"] >= 0


def fraction(rec: dict) -> float:
    """How much is done, 0 to 1 (0 while the total is not known)."""
    t = rec.get("total") or 0
    return max(0.0, min(1.0, rec.get("done", 0) / t)) if t > 0 else 0.0


def eta_seconds(rec: dict) -> float | None:
    """Seconds left at the present rate, or None when it cannot be told."""
    r = rec.get("rate") or 0
    t = rec.get("total") or 0
    return max(0.0, (t - rec.get("done", 0)) / r) if r > 0 and t > 0 else None


def pick_next(jobs) -> object | None:
    """The queued job to start: the highest priority, the older (smaller id) first among equals. Jobs have .state, .priority and .id."""
    queued = [j for j in jobs if j.state == "queued"]
    return max(queued, key=lambda j: (j.priority, -j.id)) if queued else None


def order_priorities(ids: list[int]) -> dict[int, int]:
    """The priorities that put the jobs in this order: the first gets the highest."""
    return {jid: len(ids) - rank for rank, jid in enumerate(ids)}


def dispatch(queue, msg: dict) -> dict:
    """Run one message of the channel on a queue. add and retry need queue.add(url, name, priority) and queue.retry(id)."""
    try:
        c = msg.get("cmd")
        if c == "pause":
            queue.pause(int(msg["id"]), bool(msg.get("on", True)))
        elif c == "speed":
            queue.set_speed(int(msg["id"]), msg["value"])
        elif c == "priority":
            queue.set_priority(int(msg["id"]), msg["value"])
        elif c == "cancel":
            queue.cancel(int(msg["id"]))
        elif c == "order":
            queue.order([int(i) for i in msg["ids"]])
        elif c == "add" and hasattr(queue, "add"):
            return {"ok": True, "id": queue.add(msg["url"], msg.get("name"), int(msg.get("priority", 0)))}
        elif c == "retry" and hasattr(queue, "retry"):
            queue.retry(int(msg["id"]))
        else:
            return {"ok": False, "error": "unknown command"}
    except (KeyError, ValueError, TypeError, LookupError) as e:
        return {"ok": False, "error": str(e) or e.__class__.__name__}
    except Exception as e:  # noqa: BLE001  (a queue's own error, such as a refused address, is an answer, not a crash)
        return {"ok": False, "error": str(e)}
    return {"ok": True}


class Throttle:
    """Waits so that all transfers together stay under a limit, and a slowed one (speed below 1) runs at that fraction of the rate it would have (the limit, or `base` bytes a second without one). wait() is the number of seconds to sleep after some bytes were moved; the caller sleeps."""

    def __init__(self, clock=time.monotonic, base: int = 1_000_000) -> None:
        self.clock, self.base = clock, base
        self._bucket_free = 0.0
        self._job_free: dict = {}
        self._lock = threading.Lock()

    def wait(self, job_id, speed: float, nbytes: int, limit_bps: int = 0) -> float:
        wait = 0.0
        with self._lock:
            now = self.clock()
            if limit_bps:
                start = max(now, self._bucket_free)
                self._bucket_free = start + nbytes / limit_bps
                wait = start - now
            if speed < 1.0:
                rate = (limit_bps or self.base) * speed
                start = max(now, self._job_free.get(job_id, 0.0))
                self._job_free[job_id] = start + nbytes / rate
                wait = max(wait, start - now + nbytes / rate - nbytes / (limit_bps or self.base))
        return max(0.0, wait)
