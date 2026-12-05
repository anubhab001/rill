"""Operations that reach outside the file list: Open with, zip and unzip, hide and unhide, shortcuts, and which programs hold a file open."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path


def open_with(path: str) -> None:
    """The system's "Open with" chooser."""
    if sys.platform == "win32":
        subprocess.Popen(["rundll32.exe", "shell32.dll,OpenAs_RunDLL", os.path.normpath(path)])
    elif sys.platform == "darwin":
        subprocess.Popen(["open", "-R", path])
    else:
        subprocess.Popen(["xdg-open", str(Path(path).parent)])


def compress(paths: list[str]) -> Path:
    """A zip beside the first item, named after it (free name if taken)."""
    from .operations import free_name

    first = Path(paths[0])
    dest = free_name(first.with_suffix(".zip") if first.is_file() else first.parent / (first.name + ".zip"))
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in map(Path, paths):
            if p.is_dir():
                for f in p.rglob("*"):
                    z.write(f, f.relative_to(p.parent))
            else:
                z.write(p, p.name)
    return dest


def extract(path: str, dest: Path | None = None) -> Path:
    """Unpacks into a folder named after the archive, beside it (or into `dest`)."""
    from .operations import free_name

    src = Path(path)
    dest = dest or free_name(src.with_suffix(""))
    import sys

    # "data": No absolute paths or ../ members, no devices (Python 3.12+).
    if sys.version_info >= (3, 12) and src.suffix.lower() != ".zip":
        shutil.unpack_archive(str(src), str(dest), filter="data")
    else:
        shutil.unpack_archive(str(src), str(dest))
    return dest


def browse_archive(path: str) -> Path:
    """An archive unpacked for browsing, as a folder: in a temporary place, once for each version of it (unpacked again only when the archive changed)."""
    import hashlib
    import tempfile

    src = Path(path)
    st = src.stat()
    mark = hashlib.md5(f"{src.resolve()}|{st.st_size}|{st.st_mtime_ns}".encode()).hexdigest()[:10]
    dest = Path(tempfile.gettempdir()) / "rill-archives" / mark / src.name.split(".")[0]
    if not dest.is_dir():
        part = dest.with_name(dest.name + ".part")
        shutil.rmtree(part, ignore_errors=True)
        extract(path, part)
        part.rename(dest)
    return dest


def is_archive(path: str) -> bool:
    return Path(path).suffix.lower() in (".zip", ".tar", ".gz", ".tgz", ".bz2", ".xz")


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


def lockers(path: str) -> list[tuple[int, str]]:
    """Programs holding `path` (or something inside it) open: (pid, name)."""
    try:
        import psutil
    except ImportError:
        return []
    target = os.path.normcase(os.path.abspath(path))
    found = []
    for proc in psutil.process_iter(["pid", "name"]):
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
