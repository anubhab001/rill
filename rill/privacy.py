"""Private windows and the desktop's private flag (shared_privateflag): While a private window is open the flag file exists, so a clipboard manager (Clipo) takes nothing; the last private window to close removes it. Settings > Private mode: private_flag switches this off. A copy made in a private window carries the clipboard format RillPrivate (Settings: clipboard_private_mode, skip or once), which a clipboard manager reads instead of matching a window title."""

from __future__ import annotations

from . import shared_privateflag

_open: set = set()
FORMAT = "RillPrivate"


def window_opened(window, enabled: bool = True) -> None:
    _open.add(id(window))
    if enabled:
        try:
            shared_privateflag.set_on(True)
        except OSError:
            pass


def window_closed(window) -> None:
    _open.discard(id(window))
    if not _open:
        try:
            shared_privateflag.set_on(False)
        except OSError:
            pass


def in_folders(paths: list[str], folders: list[str]) -> bool:
    """Whether any of the paths is in (or is) one of the folders named in Settings > Private mode (a copy from there is not kept by a clipboard manager)."""
    from pathlib import Path

    roots = []
    for f in folders or []:
        try:
            roots.append(Path(f).resolve())
        except OSError:
            continue
    for p in paths:
        try:
            q = Path(p).resolve()
        except OSError:
            continue
        if any(q == r or r in q.parents for r in roots):
            return True
    return False


def clipboard_marker(mode: str) -> bytes:
    """What the format carries: b"skip" (take nothing), b"once" (take this copy only once) or nothing (no format)."""
    return mode.encode() if mode in ("skip", "once") else b""
