"""Moving items between two views, in one window or two: a remote item dragged out of a remote view carries a small note (which view, which names); a local view or another remote view takes it. Remote to remote goes through this machine (a temporary folder), with one progress bar for both halves."""

from __future__ import annotations

import json
import shutil
import tempfile
import weakref
from pathlib import Path

from PySide6.QtCore import QMimeData

MIME = "application/x-rill-remote"
_views: "weakref.WeakValueDictionary[str, object]" = weakref.WeakValueDictionary()


def register(view) -> str:
    token = f"v{id(view):x}"
    _views[token] = view
    return token


def mime_for(view, names: list[str]) -> QMimeData:
    mime = QMimeData()
    mime.setData(MIME, json.dumps({"view": view.token, "names": names}).encode())
    return mime


def source_of(mime):
    """(the remote view, its entries) a drag came from, or None."""
    if mime is None or not mime.hasFormat(MIME):
        return None
    try:
        note = json.loads(bytes(mime.data(MIME)).decode())
    except ValueError:
        return None
    view = _views.get(note.get("view"))
    if view is None:
        return None
    wanted = set(note.get("names", []))
    return view, [e for e in view._entries if e.name in wanted]


def dropped_on_local(mime, folder: str, move: bool) -> bool:
    """A local folder takes remote items (downloaded; moved: removed on the server after). True when the drag was a remote one."""
    src = source_of(mime)
    if src is None:
        return False
    view, entries = src
    if entries:
        view.download(entries, folder, move=move)
    return True


def to_remote(src, entries, dst, folder: str, move: bool) -> None:
    """Items of `src` into a folder of `dst` (both remote views), through this machine."""
    if not entries or src is dst and folder == src.path:
        return
    from .view import Job  # noqa: F401 - the job type of the destination's queue

    sources = [src._join(e.name) for e in entries]
    size = sum(e.size for e in entries)
    same = src.conn is dst.conn

    def work(job):
        if same and move:  # one machine: the server renames, nothing travels
            for p in sources:
                dst.conn.rename(p, dst._join_in(folder, p.rsplit("/", 1)[-1]))
            return folder
        tmp = Path(tempfile.mkdtemp(prefix="rill-between-"))
        try:
            total = size * 2
            done = [0]

            def prog(n: int) -> None:
                done[0] += n
                job.progress.emit(done[0], max(total, done[0]))

            for p in sources:
                src.conn.download_tree(p, tmp, prog, job.cancel, None)
            for child in sorted(tmp.iterdir()):
                dst.conn.upload_tree(child, folder, prog, job.cancel, dst._clash_fn(False))
            if move:
                for p in sources:
                    src.conn.remove(p)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)
        return folder

    from ..i18n import t

    def after(_r) -> None:
        dst.refresh()
        if move:
            src.refresh()

    dst._transfer_job(work, t("Moving") if move else t("Copying"), size * 2, after, direction="up")
