"""What a name or a file from a server may do on this machine: names that cannot leave the target folder, files that must not run unasked, and the Windows mark that says a file came from elsewhere."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path

MAX_NAME = 200  # Characters; the path as a whole stays within the Windows limit more easily
MAX_ENTRIES = 200_000  # One folder listing; a server sending more is cut off with a message
MAX_DEPTH = 64  # Folders inside folders in one copy
_RESERVED = re.compile(r"^(con|prn|aux|nul|com[0-9¹²³]|lpt[0-9¹²³]|conin\$|conout\$)(\..*)?$", re.I)
_BAD = re.compile(r'[\x00-\x1f\x7f<>:"/\|?*]')
# Programs and scripts that run when opened; opening one from a server asks first
RISKY = {".exe", ".com", ".bat", ".cmd", ".ps1", ".psm1", ".psd1", ".vbs", ".vbe", ".js", ".jse", ".wsf", ".wsh", ".msi", ".msp", ".scr", ".lnk", ".url", ".hta",
         ".cpl", ".reg", ".jar", ".pif", ".application", ".gadget", ".appref-ms", ".scf", ".chm", ".dll", ".py", ".pyw", ".sh", ".bash", ".command", ".desktop", ".app",
         ".apk", ".dmg", ".pkg", ".deb", ".rpm", ".msix", ".appx", ".iso", ".vhd", ".vhdx", ".docm", ".xlsm", ".pptm", ".settingcontent-ms", ".library-ms"}


def valid_remote_name(name: str) -> bool:
    """A name in a folder listing: never empty, never . or .., never with a slash or a NUL (those would walk out of the folder)."""
    return bool(name) and name not in (".", "..") and "/" not in name and "\x00" not in name


def safe_name(name: str) -> str:
    """The name a remote file gets on this machine: no separators, no characters Windows refuses, no reserved device name, no trailing dot or space, not too long."""
    s = _BAD.sub("_", name.replace("\\", "_"))
    s = s.rstrip(" .")
    if s in ("", ".", ".."):
        s = "_" + s.strip(".") if s.strip(".") else "_"
    if _RESERVED.match(s):
        s = "_" + s
    if len(s) > MAX_NAME:
        stem, ext = os.path.splitext(s)
        ext = ext[:20]
        s = stem[: MAX_NAME - len(ext)] + ext
        s = s.rstrip(" .") or "_"
    return s


def inside(parent: Path, child: Path) -> bool:
    """True when `child` really lies under `parent` (links followed)."""
    try:
        p, c = os.path.realpath(parent), os.path.realpath(child)
        return os.path.commonpath([os.path.normcase(p), os.path.normcase(c)]) == os.path.normcase(p) and os.path.normcase(p) != os.path.normcase(c)
    except ValueError:
        return False


def is_risky(name: str) -> bool:
    return Path(name).suffix.lower() in RISKY


def mark_from_internet(path: str | Path) -> None:
    """Windows: the Zone.Identifier stream that makes Explorer and the shell warn before a downloaded program runs. Elsewhere nothing; failures are ignored (not NTFS)."""
    if sys.platform != "win32":
        return
    try:
        with open(str(path) + ":Zone.Identifier", "w", encoding="ascii") as f:
            f.write("[ZoneTransfer]\r\nZoneId=3\r\n")
    except OSError:
        pass


def is_link_or_junction(p: Path) -> bool:
    try:
        return p.is_symlink() or (hasattr(os.path, "isjunction") and os.path.isjunction(p))
    except OSError:
        return True
