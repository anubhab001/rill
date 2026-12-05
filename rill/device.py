"""Ejecting a removable drive."""

from __future__ import annotations

import subprocess
import sys


def eject(root: str) -> bool:
    if sys.platform == "win32":
        letter = root.rstrip("\\/")
        script = f'(New-Object -ComObject Shell.Application).Namespace(17).ParseName("{letter}").InvokeVerb("Eject")'
        return subprocess.run(["powershell", "-NoProfile", "-Command", script], capture_output=True).returncode == 0
    for cmd in (["udisksctl", "unmount", "-b", root], ["umount", root], ["diskutil", "eject", root]):
        try:
            if subprocess.run(cmd, capture_output=True).returncode == 0:
                return True
        except FileNotFoundError:
            continue
    return False
