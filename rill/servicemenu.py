"""KDE service menus: The .desktop files of KDE's file manager (folders kio/servicemenus under the data folders, kservices5/ServiceMenus, and the folders of Settings > Service menu) give actions for chosen files, which show under More options. Rill reads the same format, so a service menu written for Dolphin works here on Plasma and on any desktop that has the program it runs.

A file has a [Desktop Entry] part (MimeType: the types it is for, with all/all, all/allfiles, inode/directory and patterns such as image/*; Actions: the names of its actions; X-KDE-Submenu: a submenu to put them in) and a [Desktop Action NAME] part for each action (Name, Icon, Exec). Exec takes %f and %F (paths), %u and %U (addresses), %n and %N (names), %d and %D (folders), %c (the first name), %k (the file itself), %% (a percent sign); it is split into words first and run without a shell, so a name with a space or a quote stays one word."""

from __future__ import annotations

import os
import shlex
import subprocess
import sys
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Action:
    id: str
    name: str
    exec: str
    icon: str = ""


@dataclass
class ServiceMenu:
    file: str
    mimetypes: list = field(default_factory=list)
    submenu: str = ""
    actions: list = field(default_factory=list)
    protocols: list = field(default_factory=list)


def data_dirs() -> list[Path]:
    """The folders that may hold service menus (those that exist)."""
    home = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share")
    system = [Path(p) for p in (os.environ.get("XDG_DATA_DIRS") or "/usr/local/share:/usr/share").split(os.pathsep) if p]
    found = []
    for base in [home] + system:
        for sub in ("kio/servicemenus", "kservices5/ServiceMenus", "kservices6/ServiceMenus"):
            d = base / sub
            if d.is_dir() and d not in found:
                found.append(d)
    return found


def parse(text: str, lang: str = "") -> dict[str, dict[str, str]]:
    """The groups of a .desktop file: {group: {key: value}}; a key with a language (Name[bn]) is kept only for `lang` (and wins over the plain one)."""
    groups: dict[str, dict[str, str]] = {}
    cur = None
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            cur = groups.setdefault(line[1:-1], {})
            continue
        if cur is None or "=" not in line:
            continue
        key, _eq, value = line.partition("=")
        key, value = key.strip(), value.strip()
        if "[" in key:
            base, _b, loc = key.partition("[")
            if lang and loc.rstrip("]") in (lang, lang.split("_")[0], lang.split("-")[0]):
                cur[base] = value
            continue
        cur.setdefault(key, value)
    return groups


def _list(value: str) -> list[str]:
    return [v.strip() for v in value.split(";") if v.strip()]


def load_file(path: Path, lang: str = "") -> ServiceMenu | None:
    try:
        groups = parse(path.read_text(encoding="utf-8", errors="replace"), lang)
    except OSError:
        return None
    entry = groups.get("Desktop Entry", {})
    if entry.get("NoDisplay", "").lower() == "true" or entry.get("Hidden", "").lower() == "true":
        return None
    menu = ServiceMenu(str(path), _list(entry.get("MimeType", "")), entry.get("X-KDE-Submenu", ""), [], _list(entry.get("X-KDE-Protocols", "")))
    for name in _list(entry.get("Actions", "")):
        g = groups.get(f"Desktop Action {name}", {})
        if g.get("Name") and g.get("Exec"):
            menu.actions.append(Action(name, g["Name"], g["Exec"], g.get("Icon", "")))
    return menu if menu.actions and menu.mimetypes else None


def load_all(extra: list | None = None, lang: str = "") -> list[ServiceMenu]:
    """Every service menu in the standard folders and the folders named in Settings, by file name."""
    dirs = data_dirs() + [Path(p) for p in (extra or []) if Path(p).is_dir()]
    out = []
    for d in dirs:
        for f in sorted(d.glob("*.desktop")):
            m = load_file(f, lang)
            if m:
                out.append(m)
    return out


def _types_of(path: str) -> set[str]:
    """The mime types a path is: its own and every one it comes from."""
    from PySide6.QtCore import QMimeDatabase

    if os.path.isdir(path):
        return {"inode/directory", "all/all"}
    mt = QMimeDatabase().mimeTypeForFile(path)
    return {mt.name(), *mt.allAncestors(), "all/all", "all/allfiles"}


def _fits(pattern: str, types: set[str]) -> bool:
    import fnmatch

    return any(fnmatch.fnmatchcase(t, pattern) for t in types)


def applies(menu: ServiceMenu, paths: list[str]) -> bool:
    """Whether the menu is for every one of the paths (an address on another machine is never one: these are local files)."""
    if not paths or menu.protocols and "file" not in menu.protocols:
        return False
    return all(any(_fits(p, _types_of(path)) for p in menu.mimetypes) for path in paths)


def command(exec_line: str, paths: list[str], caption: str = "", icon: str = "", desktop_file: str = "") -> list[str]:
    """The program and its arguments for an Exec line, the field codes filled in; no shell is used."""
    try:
        words = shlex.split(exec_line, posix=True)
    except ValueError:
        return []
    names = [os.path.basename(p.rstrip("/\\")) for p in paths]
    folders = [os.path.dirname(p) for p in paths]
    urls = [Path(os.path.abspath(p)).as_uri() for p in paths]
    out: list[str] = []
    for w in words:
        many = {"%F": paths, "%U": urls, "%N": names, "%D": folders}.get(w)
        if many is not None:
            out += many
            continue
        one = {"%f": paths[:1], "%u": urls[:1], "%n": names[:1], "%d": folders[:1]}.get(w)
        if one is not None:
            out += one
            continue
        # A code inside a word ("%d/small %n"): the first path's value; a percent sign is written %%.
        out.append(_inline(w, {"f": paths[0] if paths else "", "u": urls[0] if urls else "", "n": names[0] if names else "", "d": folders[0] if folders else "",
                               "c": caption or (names[0] if names else ""), "i": icon, "k": desktop_file or "", "%": "%"}))
    return [w for w in out if w != ""]


def _inline(word: str, values: dict) -> str:
    import re

    return re.sub(r"%([fundcik%])", lambda m: values[m.group(1)], word)


def run(args: list[str], cwd: str | None = None) -> bool:
    """Starts the program; False when there is none to start."""
    if not args:
        return False
    try:
        subprocess.Popen(args, cwd=cwd, **({"creationflags": 0x08000000} if sys.platform == "win32" else {}))
    except OSError:
        return False
    return True


def entries(paths: list[str], extra: list | None = None, lang: str = "") -> list[tuple[str, Action, ServiceMenu]]:
    """(submenu name, action, its file) for every action that applies to the chosen paths."""
    return [(m.submenu, a, m) for m in load_all(extra, lang) if applies(m, paths) for a in m.actions]
