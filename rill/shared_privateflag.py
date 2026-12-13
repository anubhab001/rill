"""The private mode of the desktop, one source for every tool: a flag file in a folder that all the tools know. While the file exists, each tool that honors it keeps no trace (a clipboard manager skips capture, a file manager opens private windows, recent files and thumbnails are not kept). Any tool may switch it; each reads it when it needs it, so there is no program to ask.

The folder is `printtool` under %LOCALAPPDATA% on Windows and under $XDG_CONFIG_HOME (else ~/.config) elsewhere; the environment variable PRIVATE_FLAG_DIR (or CLIPO_SHARED, kept for the first users) names another folder, for tests and portable setups. One copy of this file lives in each tool's package (a test keeps them alike); no tool is named in it.
"""

from __future__ import annotations

import os
from pathlib import Path

FILE = "private-mode"
FOLDER = "printtool"
ENV = ("PRIVATE_FLAG_DIR", "CLIPO_SHARED")


def shared_dir() -> Path:
    for name in ENV:
        if os.environ.get(name):
            return Path(os.environ[name]) / FOLDER
    base = (os.environ.get("LOCALAPPDATA") if os.name == "nt" else os.environ.get("XDG_CONFIG_HOME")) or str(Path.home() / ".config")
    return Path(base) / FOLDER


def flag_path() -> Path:
    return shared_dir() / FILE


def is_on() -> bool:
    return flag_path().exists()


def set_on(on: bool) -> None:
    f = flag_path()
    if on:
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text("1", encoding="utf-8")
    else:
        f.unlink(missing_ok=True)
