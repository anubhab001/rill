"""Fixed system places shown at the top of the sidebar, above bookmarks."""

from __future__ import annotations

from PySide6.QtCore import QDir, QStandardPaths, QStorageInfo


def standard_places() -> list[tuple[str, str]]:
    """Return (label, path) pairs for the OS's common folders."""
    pairs: list[tuple[str, str]] = [("Home", QDir.homePath())]

    for label, location in (
        ("Desktop", QStandardPaths.DesktopLocation),
        ("Documents", QStandardPaths.DocumentsLocation),
        ("Downloads", QStandardPaths.DownloadLocation),
    ):
        paths = QStandardPaths.standardLocations(location)
        if paths:
            pairs.append((label, paths[0]))

    return pairs


_NOISY_ROOT_PREFIXES = ("/snap/", "/run/", "/sys/", "/proc/", "/dev/")
_NOISY_FILESYSTEM_TYPES = {"squashfs", "tmpfs", "devtmpfs", "overlay"}


def mounted_volumes() -> list[tuple[str, str]]:
    """Return (label, path) pairs for real, ready filesystem roots.

    Excludes snap package loop-mounts and other virtual/ephemeral filesystems that would otherwise clutter the sidebar with dozens of uninteresting entries.
    """
    pairs: list[tuple[str, str]] = []
    for info in QStorageInfo.mountedVolumes():
        if not info.isValid() or not info.isReady():
            continue
        root = info.rootPath()
        if root.startswith(_NOISY_ROOT_PREFIXES):
            continue
        if bytes(info.fileSystemType()).decode("ascii", "ignore") in _NOISY_FILESYSTEM_TYPES:
            continue
        name = info.displayName() or root
        pairs.append((name, root))
    return pairs
