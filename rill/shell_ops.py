"""Operations that reach outside the file list: Open with, zip and unzip, hide and unhide, shortcuts, and which programs hold a file open."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from pathlib import Path


def open_with(path: str) -> None:
    """The system's "Open with" chooser."""
    if sys.platform == "win32":
        subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", os.path.normpath(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", str(Path(path).parent)])


def file_manager_name() -> str:
    """What the system calls its file manager, as a menu names it."""
    return "Explorer" if sys.platform.startswith("win") else "Finder" if sys.platform == "darwin" else "file manager"


def show_in_file_manager(path: str) -> None:
    """The system's file manager opened on the item (its folder, with the item chosen where the manager can)."""
    import subprocess

    p = os.path.normpath(path)
    if sys.platform.startswith("win"):
        subprocess.Popen(["explorer", "/select," + p] if os.path.exists(p) else ["explorer", os.path.dirname(p)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", p])
    else:
        subprocess.Popen(["xdg-open", p if os.path.isdir(p) else os.path.dirname(p)])


def archive_limits():
    """What one extraction may write: Settings > Limit (numbers or Auto)."""
    from . import limits, shared_archive

    return shared_archive.Limits(max_files=limits.get("archive_max_files"), max_bytes=limits.get("archive_max_gb") << 30)


def _stem(name: str) -> str:
    """The name without its archive ending (a.tar.gz gives a)."""
    from . import shared_archive

    for ext in sorted(shared_archive.EXTENSIONS.values(), key=len, reverse=True):
        if name.lower().endswith(ext):
            return name[: -len(ext)] or name
    return Path(name).stem


def extract(path: str, dest: Path | None = None) -> Path:
    """Unpacks into a folder named after the archive, beside it (or into `dest`), with the guards of shared_archive (names, links, number, size, ratio). A damaged or unsafe archive raises ArchiveError (its text is the message); a place without rights raises PermissionError."""
    from . import shared_archive
    from .operations import free_name

    src = Path(path)
    dest = dest or free_name(src.with_name(_stem(src.name)))
    try:
        shared_archive.extract(src, dest, limits=archive_limits())
    except shared_archive.ArchiveError as exc:
        if isinstance(exc.__cause__, PermissionError):
            raise exc.__cause__ from exc
        raise
    return dest


def browse_archive(path: str) -> Path:
    """An archive unpacked for browsing, as a folder: in a temporary place, once for each version of it (unpacked again only when the archive changed)."""
    import hashlib
    import tempfile

    src = Path(path)
    st = src.stat()
    mark = hashlib.md5(f"{src.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:10]
    cache = Path(tempfile.gettempdir()) / "rill-archives"
    _purge(cache)
    dest = cache / mark / src.name.split(".")[0]
    if not dest.is_dir():
        part = dest.with_name(dest.name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        extract(path, part)
        part.rename(dest)
    return dest


def _purge(cache: Path, days: float = 2) -> None:
    """Archives unpacked for browsing more than two days ago are removed (the folders are only a view of an archive)."""
    import time

    try:
        for d in cache.iterdir():
            if d.is_dir() and time.time() - d.stat().st_mtime > days * 86400:
                shutil.rmtree(d, ignore_errors=True)
    except OSError:
        pass


def is_archive(path: str) -> bool:
    from . import shared_archive

    return shared_archive.is_archive(path)


def is_hidden(path: str) -> bool:
    if sys.platform == "win32":
        import ctypes

        attrs = ctypes.windll.kernel32.GetFileAttributesW(path)
        return attrs != -1 and bool(attrs & 2)
    return Path(path).name.startswith(".")


def set_hidden(path: str, hidden: bool) -> str:
    """Hides or shows an item; returns its (possibly new) path."""
    if sys.platform == "win32":
        subprocess.run(["attrib", "+h" if hidden else "-h", path], capture_output=True)
        return path
    p = Path(path)
    name = ("." + p.name) if hidden and not p.name.startswith(".") else (p.name.lstrip(".") if not hidden else p.name)
    new = p.with_name(name)
    if new != p:
        p.rename(new)
    return str(new)


def make_shortcut(target: str, folder: str) -> Path:
    """A shortcut to `target` inside `folder` (.lnk on Windows, a link elsewhere)."""
    from .operations import free_name

    t = Path(target)
    if sys.platform == "win32":
        dest = free_name(Path(folder) / (t.name + " - Shortcut.lnk"))
        # The paths go by the environment: after -Command, further words join the command itself and never reach $args.
        ps = "$s=(New-Object -ComObject WScript.Shell).CreateShortcut($env:RILL_LINK);$s.TargetPath=$env:RILL_TARGET;$s.Save()"
        subprocess.run(["powershell", "-NoProfile", "-Command", ps], capture_output=True,
                       env={**os.environ, "RILL_LINK": str(dest), "RILL_TARGET": str(t)}, check=False)
        return dest
    dest = free_name(Path(folder) / t.name)
    os.symlink(t, dest)
    return dest


def shortcut_target(path: str) -> str | None:
    p = Path(path)
    if p.is_symlink():
        return os.path.realpath(p)
    if sys.platform == "win32" and p.suffix.lower() == ".lnk":
        r = subprocess.run(
            ["powershell", "-NoProfile", "-Command", "(New-Object -ComObject WScript.Shell).CreateShortcut($env:RILL_LINK).TargetPath"],
            capture_output=True, text=True, env={**os.environ, "RILL_LINK": str(p)}, check=False,
        )
        return r.stdout.strip() or None
    return None


def _lockers_windows(path: str) -> list[tuple[int, str]]:
    """The programs holding one file, from the Restart Manager (it answers in milliseconds, where asking every program for its open files takes seconds)."""
    import ctypes
    from ctypes import wintypes

    class _Unique(ctypes.Structure):
        _fields_ = [("pid", wintypes.DWORD), ("start", wintypes.FILETIME)]

    class _Info(ctypes.Structure):
        _fields_ = [("process", _Unique), ("app", ctypes.c_wchar * 256), ("service", ctypes.c_wchar * 64), ("kind", ctypes.c_int),
                    ("status", wintypes.ULONG), ("session", wintypes.DWORD), ("restartable", wintypes.BOOL)]

    rm = ctypes.WinDLL("rstrtmgr")
    session = wintypes.DWORD()
    key = ctypes.create_unicode_buffer(33)
    if rm.RmStartSession(ctypes.byref(session), 0, key) != 0:
        return []
    try:
        files = (ctypes.c_wchar_p * 1)(os.path.abspath(path))
        if rm.RmRegisterResources(session, 1, files, 0, None, 0, None) != 0:
            return []
        needed, have, reasons = wintypes.UINT(0), wintypes.UINT(0), wintypes.DWORD(0)
        code = rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(have), None, ctypes.byref(reasons))
        if code == 0 or needed.value == 0:
            return []
        if code != 234:  # more data: the list is asked for again with room for it
            return []
        rows = (_Info * needed.value)()
        have = wintypes.UINT(needed.value)
        if rm.RmGetList(session, ctypes.byref(needed), ctypes.byref(have), rows, ctypes.byref(reasons)) != 0:
            return []
        return [(rows[k].process.pid, rows[k].app) for k in range(have.value)]
    finally:
        rm.RmEndSession(session)


def _lockers_scan(path: str, limit: float) -> list[tuple[int, str]]:
    """Programs of the current user holding `path` (or something inside it) open, from /proc, within `limit` seconds."""
    import time

    target = os.path.abspath(path)
    found: list[tuple[int, str]] = []
    end = time.monotonic() + limit
    me = os.getuid() if hasattr(os, "getuid") else None
    try:
        entries = [e for e in os.scandir("/proc") if e.name.isdigit()]
    except OSError:
        return []
    for e in entries:
        if time.monotonic() > end:
            break
        try:
            if me is not None and e.stat().st_uid != me:
                continue
            for fd in os.scandir(f"/proc/{e.name}/fd"):
                fp = os.readlink(fd.path)
                if fp == target or fp.startswith(target + os.sep):
                    with open(f"/proc/{e.name}/comm", encoding="utf-8", errors="replace") as c:
                        found.append((int(e.name), c.read().strip()))
                    break
        except OSError:
            continue
    return found


def lockers(path: str, limit: float = 3.0) -> list[tuple[int, str]]:
    """Programs holding `path` (or something inside it) open: (pid, name). On Windows a file is asked of the Restart Manager; elsewhere /proc is read for the current user's programs, for at most `limit` seconds."""
    if sys.platform == "win32" and os.path.isfile(path):
        try:
            return _lockers_windows(path)
        except (OSError, AttributeError):
            pass
    if sys.platform.startswith("linux"):
        return _lockers_scan(path, limit)
    try:
        import psutil
    except ImportError:
        return []
    import time

    target = os.path.normcase(os.path.abspath(path))
    found: list[tuple[int, str]] = []
    end = time.monotonic() + max(limit, 8.0)
    for proc in psutil.process_iter(["pid", "name"]):
        if time.monotonic() > end:
            break
        try:
            for f in proc.open_files():
                fp = os.path.normcase(f.path)
                if fp == target or fp.startswith(target + os.sep):
                    found.append((proc.info["pid"], proc.info["name"]))
                    break
        except (psutil.AccessDenied, psutil.NoSuchProcess, OSError):
            continue
    return found


def end_process(pid: int) -> bool:
    try:
        import psutil

        psutil.Process(pid).terminate()
        return True
    except Exception:
        return False


def native_verbs(path: str) -> list[tuple[str, object]]:
    """The commands Windows' own menu has for an item, other programs' included (Dropbox, LockHunter, an editor's "Open with ...", "Open in Terminal"): (label, verb), the label as Windows writes it ("&" marks the access key). Empty elsewhere, or when the shell cannot be asked."""
    if sys.platform != "win32":
        return []
    try:
        import win32com.client

        shell = win32com.client.Dispatch("Shell.Application")
        p = Path(path)
        folder = shell.Namespace(str(p.parent if p.parent != p else p))
        item = folder.ParseName(p.name) if p.parent != p else folder.Self
        if item is None:
            return []
        out = []
        for verb in item.Verbs():
            name = verb.Name
            if name and name.strip():
                out.append((name, verb))
        return out
    except Exception:
        return []


def new_file(folder: str, name: str) -> Path:
    """An empty file (a text document unless the name says otherwise)."""
    from .operations import free_name

    dest = free_name(Path(folder) / name)
    dest.touch()
    return dest
