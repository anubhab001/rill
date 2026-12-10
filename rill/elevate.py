"""Administrator rights for one operation at a time, never for the program.

A copy, move, delete, rename, new folder, read-only change or extraction that fails for lack of rights can be offered again with rights. The offer
names exactly what will run and where (`describe`). The helper that runs elevated is the program itself started with one request in its arguments
(`--elevated REQUEST DIGEST`, or `python -m rill.elevate REQUEST DIGEST` from source): it takes no shell string, builds no command from a name,
checks that the request is well formed, checks that its digest is the one of the question shown, and then runs that one operation in Python.

Windows asks with its own prompt (UAC), Linux through pkexec (polkit) when it is installed, and macOS is told plainly that rights are not offered.
"""

from __future__ import annotations

import base64
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import zipfile
from dataclasses import dataclass
from pathlib import Path

VERBS = ("copy", "move", "delete", "rename", "mkdir", "readonly", "extract")
MAX_ITEMS = 200  # Names in one request
MAX_ARGUMENT = 12000  # Characters of the request: far below the limit of a command line on Windows (32767)

EXIT_OK, EXIT_REFUSED, EXIT_FAILED = 0, 2, 3


@dataclass(frozen=True)
class Request:
    """One operation. `sources` are absolute paths; `target` a folder (copy, move, extract) or the new name (rename, mkdir: a plain name); `value` "on" or "off" (readonly)."""

    verb: str
    sources: tuple[str, ...] = ()
    target: str = ""
    value: str = ""


def _names(sources: tuple[str, ...]) -> str:
    return Path(sources[0]).name if len(sources) == 1 else f"{len(sources)} items"


def _where(sources: tuple[str, ...]) -> str:
    parents = {str(Path(s).parent) for s in sources}
    return parents.pop() if len(parents) == 1 else f"{len(parents)} folders"


def describe(req: Request) -> str:
    """What the question says, in full: the operation, the items and the folder."""
    names = _names(req.sources) if req.sources else ""
    if req.verb == "delete":
        return f"Delete {names} in {_where(req.sources)}"
    if req.verb == "copy":
        return f"Copy {names} from {_where(req.sources)} to {req.target}"
    if req.verb == "move":
        return f"Move {names} from {_where(req.sources)} to {req.target}"
    if req.verb == "rename":
        return f"Rename {names} to {req.target} in {_where(req.sources)}"
    if req.verb == "mkdir":
        return f"Create folder {req.target} in {req.sources[0]}"
    if req.verb == "readonly":
        return f"Make {names} in {_where(req.sources)} " + ("read-only" if req.value == "on" else "writable")
    if req.verb == "extract":
        return f"Extract {names} into {req.target}"
    return req.verb


def digest(req: Request) -> str:
    """The digest of the question and of every argument behind it: the helper recomputes it from what it received."""
    body = json.dumps([req.verb, list(req.sources), req.target, req.value, describe(req)], ensure_ascii=False, separators=(",", ":"))
    return hashlib.sha256(body.encode("utf-8")).hexdigest()


def encode(req: Request) -> str:
    raw = json.dumps([req.verb, list(req.sources), req.target, req.value], ensure_ascii=False, separators=(",", ":")).encode("utf-8")
    return base64.urlsafe_b64encode(raw).decode("ascii")


def problem(req: Request) -> str:
    """Why a request is refused ("" when it is well formed): the same checks on both sides of the prompt."""
    if req.verb not in VERBS:
        return "the operation is not known"
    if not req.sources or len(req.sources) > MAX_ITEMS:
        return "the number of items is not allowed"
    texts = list(req.sources) + [req.target, req.value]
    if any(not isinstance(x, str) or "\x00" in x for x in texts):
        return "a name is not valid"
    for s in req.sources:
        p = Path(s)
        if not p.is_absolute() or ".." in p.parts or p == Path(p.anchor):
            return "a path is not allowed"
    if req.verb in ("copy", "move", "extract"):
        t = Path(req.target)
        if not t.is_absolute() or ".." in t.parts:
            return "the target is not allowed"
    if req.verb in ("rename", "mkdir"):
        if not req.target or Path(req.target).name != req.target or req.target in (".", ".."):
            return "the name is not allowed"
    if req.verb == "mkdir" and len(req.sources) != 1:
        return "one folder is made at a time"
    if req.verb == "rename" and len(req.sources) != 1:
        return "one item is renamed at a time"
    if req.verb == "readonly" and req.value not in ("on", "off"):
        return "the choice is not allowed"
    return ""


def decode(blob: str) -> Request:
    """The request of an argument; ValueError when it is not one."""
    try:
        verb, sources, target, value = json.loads(base64.urlsafe_b64decode(blob.encode("ascii")).decode("utf-8"))
        req = Request(verb, tuple(sources), target, value)
    except (ValueError, TypeError, UnicodeError):
        raise ValueError("the request is not readable") from None
    why = problem(req)
    if why:
        raise ValueError(why)
    return req


def command(req: Request) -> list[str]:
    """The program and its arguments for the elevated helper: a list, each argument alone (nothing is joined from names)."""
    head = [sys.executable, "--elevated"] if getattr(sys, "frozen", False) else [sys.executable, "-m", "rill.elevate"]
    return head + [encode(req), digest(req)]


def available() -> tuple[bool, str]:
    """Whether rights can be asked for here, and, if not, a plain sentence saying why."""
    if sys.platform == "win32":
        return True, ""
    if sys.platform == "darwin":
        return False, "Administrator rights are not offered on macOS; the folder's owner or the Finder's Get Info can change the rights"
    if shutil.which("pkexec"):
        return True, ""
    return False, "Rights are missing, and pkexec is not installed to ask for them"


# What the helper does: one operation, in Python.

def _remove(p: Path) -> None:
    if p.is_symlink() or p.is_file():
        p.unlink()
    else:
        shutil.rmtree(p)


def _inside(base: Path, p: Path) -> bool:
    try:
        p.resolve().relative_to(base.resolve())
        return True
    except ValueError:
        return False


def run_here(req: Request) -> None:
    """The operation itself (what the elevated helper runs; also what tests run, without rights). OSError when it fails."""
    why = problem(req)
    if why:
        raise ValueError(why)
    paths = [Path(s) for s in req.sources]
    if req.verb == "delete":
        for p in paths:
            _remove(p)
    elif req.verb in ("copy", "move"):
        target = Path(req.target)
        for p in paths:
            dest = target / p.name
            if dest.exists():
                raise FileExistsError(str(dest))
            if req.verb == "move":
                shutil.move(str(p), str(dest))
            elif p.is_dir():
                shutil.copytree(p, dest, symlinks=True)
            else:
                shutil.copy2(p, dest)
    elif req.verb == "rename":
        new = paths[0].with_name(req.target)
        if new.exists():
            raise FileExistsError(str(new))
        os.rename(paths[0], new)
    elif req.verb == "mkdir":
        (paths[0] / req.target).mkdir()
    elif req.verb == "readonly":
        for p in paths:
            mode = p.stat().st_mode
            bits = stat.S_IWUSR | stat.S_IWGRP | stat.S_IWOTH
            os.chmod(p, mode & ~bits if req.value == "on" else mode | stat.S_IWUSR)
    elif req.verb == "extract":
        target = Path(req.target)
        with zipfile.ZipFile(paths[0]) as z:
            for member in z.infolist():
                if not _inside(target, target / member.filename):
                    raise OSError(f"{member.filename}: the name would land outside the folder")
            z.extractall(target)


def main(argv: list[str]) -> int:
    """The elevated helper: `REQUEST DIGEST`. It runs the one operation only when the digest is that of the request received."""
    if len(argv) != 2 or len(argv[0]) > MAX_ARGUMENT:
        return EXIT_REFUSED
    try:
        req = decode(argv[0])
    except ValueError:
        return EXIT_REFUSED
    if digest(req) != argv[1]:
        return EXIT_REFUSED
    try:
        run_here(req)
    except (OSError, zipfile.BadZipFile, ValueError):
        return EXIT_FAILED
    return EXIT_OK


# Starting the helper with rights, and waiting for it.

def run_elevated(req: Request) -> int:
    """The helper, with rights (Windows: the UAC prompt; Linux: pkexec), waited for; its exit code (EXIT_*), or 1 when the prompt was dismissed or could not start."""
    ok, _why = available()
    if not ok or problem(req) or len(encode(req)) > MAX_ARGUMENT:
        return EXIT_REFUSED
    args = command(req)
    if sys.platform == "win32":
        return _run_windows(args)
    try:
        return subprocess.run(["pkexec", *args], shell=False, check=False).returncode
    except OSError:
        return 1


def _run_windows(args: list[str]) -> int:
    import ctypes
    from ctypes import wintypes

    class INFO(ctypes.Structure):
        _fields_ = [("cbSize", wintypes.DWORD), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND), ("lpVerb", wintypes.LPCWSTR),
                    ("lpFile", wintypes.LPCWSTR), ("lpParameters", wintypes.LPCWSTR), ("lpDirectory", wintypes.LPCWSTR), ("nShow", ctypes.c_int),
                    ("hInstApp", wintypes.HINSTANCE), ("lpIDList", ctypes.c_void_p), ("lpClass", wintypes.LPCWSTR), ("hkeyClass", wintypes.HKEY),
                    ("dwHotKey", wintypes.DWORD), ("hIconOrMonitor", wintypes.HANDLE), ("hProcess", wintypes.HANDLE)]

    info = INFO()
    info.cbSize = ctypes.sizeof(INFO)
    info.fMask = 0x40  # SEE_MASK_NOCLOSEPROCESS
    info.lpVerb = "runas"
    info.lpFile = args[0]
    info.lpParameters = subprocess.list2cmdline(args[1:])
    info.nShow = 0
    if not ctypes.windll.shell32.ShellExecuteExW(ctypes.byref(info)) or not info.hProcess:
        return 1  # the prompt was dismissed
    ctypes.windll.kernel32.WaitForSingleObject(info.hProcess, 0xFFFFFFFF)
    code = wintypes.DWORD()
    ctypes.windll.kernel32.GetExitCodeProcess(info.hProcess, ctypes.byref(code))
    ctypes.windll.kernel32.CloseHandle(info.hProcess)
    return int(code.value)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
