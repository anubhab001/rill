"""Limits of Rill that are a number or Auto: Auto picks each value from the free memory and disk (the machinery is shared_limits.py, a copy of shared/limits.py; this file holds the table and the rules).

- undo_limit: Steps of Undo and Redo kept; by free memory.
- undo_persist_mb: Size of the undo history written to disk when it is kept across restarts.
- archive_max_files: Members one extraction may write.
- archive_max_gb: Gigabytes one extraction may write; less when the disk is nearly full.
- thumb_disk: Pictures kept on disk as small thumbnails.
- transfers_at_once: Copies and moves that run together.
"""

from __future__ import annotations

from . import shared_limits
from .shared_limits import AUTO, Context, _clamp, probe  # noqa: F401  (re-exported for the rest of Rill and the tests)


def auto_undo_limit(ctx: Context, current: int | None, s: dict) -> int:
    base = 200 if ctx.ram_free_mb > 2048 else 100 if ctx.ram_free_mb > 1024 else 30
    cur = max(current or base, 20)
    if ctx.undo_depth_used >= cur * 0.8:
        cur = int(cur * 1.5)  # In use near the limit: more room
    if ctx.ram_free_mb < 400:
        cur = min(cur, 20)
    return _clamp(cur, 20, 1000)


def auto_undo_persist_mb(ctx: Context, current: int | None, s: dict) -> int:
    return _clamp(ctx.ram_free_mb / 100, 1, 32)


def auto_archive_max_files(ctx: Context, current: int | None, s: dict) -> int:
    return _clamp(ctx.ram_free_mb * 20, 10_000, 1_000_000)


def auto_archive_max_gb(ctx: Context, current: int | None, s: dict) -> int:
    return _clamp(ctx.disk_free_mb / 1024 / 2, 1, 64)  # Half of the free disk


def auto_thumb_disk(ctx: Context, current: int | None, s: dict) -> int:
    return _clamp(ctx.disk_free_mb / 10, 500, 20_000)


def auto_transfers_at_once(ctx: Context, current: int | None, s: dict) -> int:
    return 1 if ctx.disk_free_mb < 1024 else _clamp(ctx.cores // 2, 2, 6)


# key: (label, smallest, largest, unit, auto rule, what it limits)
LIMITS = {
    "undo_limit": ("Undo depth", 1, 1000, "steps", auto_undo_limit, "Steps kept for Undo and Redo."),
    "undo_persist_mb": ("Saved undo history", 1, 256, "MB", auto_undo_persist_mb, "Size of the undo history written to disk when it is kept across restarts."),
    "archive_max_files": ("Largest extraction, files", 100, 5_000_000, "files", auto_archive_max_files, "Members one extraction may write; more stops it."),
    "archive_max_gb": ("Largest extraction, size", 1, 1024, "GB", auto_archive_max_gb, "Gigabytes one extraction may write; more stops it."),
    "thumb_disk": ("Thumbnail cache", 10, 100_000, "pictures", auto_thumb_disk, "Small pictures kept on disk."),
    "transfers_at_once": ("Transfers at once", 1, 16, "transfers", auto_transfers_at_once, "Copies and moves that run together."),
}


def valid(key: str, value) -> bool:
    return shared_limits.valid(LIMITS, key, value)


class Limits(shared_limits.Limits):
    """The values in effect: the setting when it is a number, else what the rule gives now."""

    def __init__(self, settings: dict, state_file=None) -> None:
        super().__init__(LIMITS, settings, state_file)


_current: list = [None]


def get(key: str, settings: dict | None = None) -> int:
    """The value of a limit in effect; the machine is looked at once, then again each time a setting changes."""
    from . import theme

    s = settings if settings is not None else theme.load_settings()
    cur = _current[0]
    if cur is None or cur.s is not s and any(cur.s.get(k) != s.get(k) for k in LIMITS):
        cur = _current[0] = Limits(s)
        cur.update(probe())
    return cur.get(key)
