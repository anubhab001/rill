"""Limits that are a number or Auto, one source for every tool: Auto picks each value from the free memory and disk, the platform and what was observed in use, and keeps moving it. A tool gives a table of limits (key, label, smallest, largest, unit, rule, what it limits); this module holds the rest: the Context that a rule looks at, probe() for the machine, the checks of a value, and the Limits object that keeps the values in effect, the state file and the record of how long partners were away.

A rule is a pure function of a Context, the value in effect now (None the first time) and the settings, so it is tested without a machine. A setting is a number within its range, or the text "auto" (the default). One copy of this file lives in each tool's package (a test keeps them alike); no tool is named in it.
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

AUTO = "auto"


@dataclass
class Context:
    """What Auto looks at."""

    ram_free_mb: float = 4096
    ram_total_mb: float = 8192
    disk_free_mb: float = 50_000
    cores: int = 4
    platform: str = "windows"
    # Observed in use:
    items: int = 0
    avg_item_bytes: float = 600
    search_ms: float = 0.0  # a recent search over the whole history, 0: not measured yet
    undo_depth_used: int = 0
    copies_per_day: float = 0.0
    tombstones: int = 0
    max_offline_days: float = 0.0


def probe(data_dir: str | Path | None = None) -> Context:
    """The machine now: free memory (psutil, else the system calls), free disk, processor cores, platform."""
    ctx = Context(cores=os.cpu_count() or 2, platform="windows" if sys.platform == "win32" else "linux" if sys.platform.startswith("linux") else sys.platform)
    try:
        import psutil

        vm = psutil.virtual_memory()
        ctx.ram_free_mb, ctx.ram_total_mb = vm.available / 2**20, vm.total / 2**20
    except ImportError:
        try:
            if sys.platform == "win32":
                import ctypes

                class MS(ctypes.Structure):
                    _fields_ = [("l", ctypes.c_ulong), ("load", ctypes.c_ulong), ("total", ctypes.c_ulonglong), ("avail", ctypes.c_ulonglong), ("t2", ctypes.c_ulonglong), ("a2", ctypes.c_ulonglong), ("t3", ctypes.c_ulonglong), ("a3", ctypes.c_ulonglong), ("ext", ctypes.c_ulonglong)]

                ms = MS()
                ms.l = ctypes.sizeof(MS)
                ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(ms))
                ctx.ram_free_mb, ctx.ram_total_mb = ms.avail / 2**20, ms.total / 2**20
            else:
                kv = {ln.split(":")[0]: int(ln.split()[1]) for ln in open("/proc/meminfo") if ":" in ln}
                ctx.ram_free_mb, ctx.ram_total_mb = kv["MemAvailable"] / 1024, kv["MemTotal"] / 1024
        except (OSError, KeyError, ValueError, AttributeError):
            pass
    try:
        ctx.disk_free_mb = shutil.disk_usage(str(data_dir or Path.home())).free / 2**20
    except OSError:
        pass
    return ctx


def _clamp(v: float, lo: int, hi: int) -> int:
    return int(max(lo, min(hi, v)))


def valid(table: dict, key: str, value) -> bool:
    """Whether value is allowed for key: "auto", or a whole number within the range of the table."""
    if key not in table:
        return False
    if value == AUTO:
        return True
    return isinstance(value, int) and not isinstance(value, bool) and table[key][1] <= value <= table[key][2]


class Limits:
    """The values in effect: the setting when it is a number, else what the rule gives now. update() is called now and then (every minute) with a fresh context."""

    def __init__(self, table: dict, settings: dict, state_file: str | Path | None = None) -> None:
        self.table = table
        self.s = settings
        self.state_file = Path(state_file) if state_file else None
        self.value: dict[str, int] = {}
        self.state: dict = {}
        if self.state_file and self.state_file.exists():
            try:
                self.state = json.loads(self.state_file.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                self.state = {}
        self.value = {k: int(v) for k, v in self.state.get("auto", {}).items() if k in self.table}
        self.update(Context())

    def mode(self, key: str) -> str:
        return AUTO if self.s.get(key, AUTO) == AUTO else "set"

    def update(self, ctx: Context) -> dict[str, int]:
        out = {}
        for key, (_l, lo, hi, _u, rule, _d) in self.table.items():
            v = self.s.get(key, AUTO)
            if v == AUTO:
                out[key] = _clamp(rule(ctx, self.value.get(key) if self.mode(key) == AUTO else None, self.s), lo, hi)
            else:
                out[key] = _clamp(int(v), lo, hi)
        self.value = out
        self.state["auto"] = {k: v for k, v in out.items() if self.mode(k) == AUTO}
        self.save()
        return out

    # How long each partner (a remote device, the git repository) was away: Auto retention of tombstones keeps them longer than that.
    def seen_down(self, who: str, now: float | None = None) -> None:
        """The partner was reachable until now (the link ended, or it is still up)."""
        self.state.setdefault("seen", {})[who] = time.time() if now is None else now
        self.save()

    def seen_up(self, who: str, now: float | None = None) -> float:
        """The partner is reachable again (a link opened, a pull worked): the time since it was last reachable is an offline gap. Returns the gap in days (0 for the first time)."""
        now = time.time() if now is None else now
        prev = self.state.setdefault("seen", {}).get(who)
        gap = max(0.0, (now - prev) / 86400) if prev else 0.0
        if gap > 0:
            gaps = [g for g in self.state.get("gaps", []) if g[0] > now - 365 * 86400]  # Only the last year counts
            gaps.append([now, gap])
            self.state["gaps"] = gaps
        self.state["seen"][who] = now
        self.save()
        return gap

    def max_offline_days(self, now: float | None = None) -> float:
        now = time.time() if now is None else now
        return max([g for t, g in self.state.get("gaps", []) if t > now - 365 * 86400] or [0.0])

    def save(self) -> None:
        if self.state_file:
            try:
                self.state_file.parent.mkdir(parents=True, exist_ok=True)
                self.state_file.write_text(json.dumps(self.state), encoding="utf-8")
            except OSError:
                pass

    def get(self, key: str) -> int:
        return self.value[key]

    def describe(self) -> list[tuple[str, str, int, str, str]]:
        """(key, label, value in effect, unit, "auto" or "set") for Settings and the command line."""
        return [(k, self.table[k][0], self.value[k], self.table[k][3], self.mode(k)) for k in self.table]
