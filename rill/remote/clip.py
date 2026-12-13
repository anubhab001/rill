"""Files on a server in the system clipboard, for a clipboard manager (Clipo) and for a paste in another tab.

Copying in a server tab puts three things on the clipboard: the clipboard format RillRemote (a small JSON note: the address of the folder, the names, a label and the server number; no password, no key file), the addresses as text (so another program pastes something readable), and, in a private window, the format RillPrivate as for any copy. A clipboard manager keeps the note as a remote file item and writes it back unchanged on a paste. A paste in a Rill tab, a folder of this computer or another server tab, finds the tab the files are in (still open, still in that folder) and downloads or copies them from there; when that tab is gone it says so, and nothing is guessed. The note holds names and an address only; nothing is read from the server at the copy."""

from __future__ import annotations

import json

from PySide6.QtCore import QMimeData

from . import address, between

FORMAT = "RillRemote"
PRIVATE = "RillPrivate"


def note(view, entries) -> bytes:
    """The note of the entries of a view (the server, the folder and the names)."""
    data = {"v": 1, "address": address.make(view.loc, view.path), "names": [e.name for e in entries], "label": view.loc.label(),
            "number": int(getattr(view, "number", 0) or 0), "size": sum(int(getattr(e, "size", 0) or 0) for e in entries)}
    return json.dumps(data, separators=(",", ":")).encode("utf-8")


def mime_for(view, entries, private_marker: bytes = b"") -> QMimeData:
    """What a copy puts on the clipboard; `private_marker` is the value of RillPrivate (b"skip" or b"once") for a copy in a private window, else empty."""
    m = QMimeData()
    m.setData(FORMAT, note(view, entries))
    base = address.make(view.loc, view.path).rstrip("/")
    m.setText("\n".join(f"{base}/{e.name}" for e in entries))
    if private_marker:
        m.setData(PRIVATE, private_marker)
    return m


def parse(mime) -> dict | None:
    """The note on a clipboard (checked: an address and 1 to 500 plain names), or None."""
    if mime is None or not mime.hasFormat(FORMAT):
        return None
    try:
        d = json.loads(bytes(mime.data(FORMAT)).rstrip(b"\x00 \r\n").decode("utf-8"))  # A clipboard may pad with zero bytes
    except (ValueError, UnicodeError):
        return None
    if not isinstance(d, dict):
        return None
    names = d.get("names")
    if not isinstance(d.get("address"), str) or not isinstance(names, list) or not 1 <= len(names) <= 500:
        return None
    if any(not isinstance(n, str) or not n or "/" in n or "\\" in n or "\x00" in n for n in names):
        return None
    return {"address": d["address"], "names": names, "label": str(d.get("label", ""))[:200]}


def source_view(n: dict):
    """The open server tab that is in the folder of the note, with the entries it names; (None, []) when it is closed or has moved on."""
    for view in list(between._views.values()):
        try:
            same = address.make(view.loc, view.path) == n["address"]
        except (AttributeError, TypeError):
            continue
        if same:
            wanted = set(n["names"])
            entries = [e for e in view._entries if e.name in wanted]
            return (view, entries) if entries else (None, [])
    return None, []


def paste_to_local(mime, folder: str, move: bool = False) -> str:
    """A paste into a folder of this computer: "" when the clipboard holds no note, "ok" when the files are downloaded (the transfer shows in the tab), "gone" when their tab is not open any more."""
    n = parse(mime)
    if n is None:
        return ""
    view, entries = source_view(n)
    if view is None:
        return "gone"
    view.download(entries, folder, move=move)
    return "ok"


def paste_to_remote(mime, dst) -> str:
    """A paste into a server tab: the same, through this computer (between.to_remote)."""
    n = parse(mime)
    if n is None:
        return ""
    view, entries = source_view(n)
    if view is None:
        return "gone"
    if view is not dst:
        between.to_remote(view, entries, dst, dst.path, False)
    return "ok"
