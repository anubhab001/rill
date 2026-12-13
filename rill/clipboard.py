"""A copy/cut "clipboard" for whole files and folders, shared by every tab the same way the filesystem model is. The OS clipboard carries file URLs too (so a copy here can be pasted into the real file manager), but cut/paste between two tabs of this app goes through this object, since Qt/the OS clipboard has no portable way to mark a clipboard entry as "move" rather than "copy" that this app could rely on reading back.
"""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class FileClipboard:
    paths: list[str] = field(default_factory=list)
    cut: bool = False
    source: str = ""  # the server the items came from (its identity on the marks), "" for a local place
    # Earlier copies and cuts, newest first, for choosing again (Ctrl+`).
    history: list[tuple[list[str], bool]] = field(default_factory=list)
    HISTORY_MAX = 20

    def set(self, paths: list[str], *, cut: bool, remember: bool = True, source: str = "") -> None:
        self.source = source
        self.paths = list(paths)
        self.cut = cut
        if remember and paths:
            entry = (list(paths), cut)
            self.history = [entry] + [h for h in self.history if h != entry]
            del self.history[self.HISTORY_MAX:]

    def forget(self) -> None:
        self.history = []

    def clear(self) -> None:
        self.paths = []
        self.cut = False

    def has_content(self) -> bool:
        return bool(self.paths)
