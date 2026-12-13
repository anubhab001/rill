"""File operations that may take a while (copy, move), run in the background with progress, pause and cancel, and an answer for name clashes (replace, skip, keep the newer, keep the larger, keep both). Also the undo and redo history shared by every tab.
"""

from __future__ import annotations

import os
import shutil
import threading
from dataclasses import dataclass, field
from pathlib import Path

from PySide6.QtCore import QThread, Signal

CHUNK = 1 << 20  # 1 MB per step, so progress moves and pause takes effect quickly

# What to do when the destination already has an item of that name.
CLASH_CHOICES = (
    ("ask", "Ask"),
    ("replace", "Replace"),
    ("skip", "Skip"),
    ("newer", "Keep newer"),
    ("larger", "Keep larger"),
    ("both", "Keep both"),
)




@dataclass
class Step:
    """One undoable change. kind: rename, move, copy, new_folder, trash, extract (archive, folder), compress (item, archive; one pair for each item), split (file, each part and its manifest; note: part size in MB), merge (manifest, joined file)."""

    kind: str
    pairs: list[tuple[str, str]] = field(default_factory=list)  # (from, to)
    note: str = ""  # what a kind needs besides paths: the part size of a split, in MB


class History:
    """Undo and redo, many steps deep, shared by every tab. Bounded by Settings > Limit > Undo depth (a number or Auto); an undo is a redo in the other stack, so undoing and redoing never loop; a step that cannot be done stays where it was. Optionally kept across restarts (save, load; Settings > Undo)."""

    def __init__(self, limit: int | None = None) -> None:
        self._undo: list[Step] = []
        self._redo: list[Step] = []
        self._limit = limit  # None: Settings' limit in effect

    @property
    def limit(self) -> int:
        if self._limit is not None:
            return self._limit
        from . import limits

        return limits.get("undo_limit")

    @limit.setter
    def limit(self, value: int | None) -> None:
        self._limit = value

    def push(self, step: Step) -> None:
        self._undo.append(step)
        del self._undo[: -self.limit]
        self._redo.clear()

    def can_undo(self) -> bool:
        return bool(self._undo)

    def can_redo(self) -> bool:
        return bool(self._redo)

    def undo(self) -> Step | None:
        if not self._undo:
            return None
        step = self._undo[-1]
        _reverse(step)  # raises before anything moves between the stacks
        self._undo.pop()
        self._redo.append(step)
        del self._redo[: -self.limit]
        return step

    def redo(self) -> Step | None:
        if not self._redo:
            return None
        step = self._redo[-1]
        _forward(step)
        self._redo.pop()
        self._undo.append(step)
        del self._undo[: -self.limit]
        return step

    def depth(self) -> int:
        return len(self._undo)

    # Kept across restarts: only paths and kinds are written, as JSON, newest steps first to fit the size.
    def dump(self, max_bytes: int) -> str:
        import json

        def one(s: Step) -> dict:
            return {"kind": s.kind, "pairs": [list(p) for p in s.pairs], "note": s.note}

        undo, redo = list(self._undo), list(self._redo)
        while True:
            text = json.dumps({"undo": [one(s) for s in undo], "redo": [one(s) for s in redo]}, ensure_ascii=False)
            if len(text.encode("utf-8")) <= max_bytes or not (undo or redo):
                return text
            (undo if len(undo) >= len(redo) else redo).pop(0)  # the oldest of the longer stack goes first

    def load(self, text: str) -> int:
        """Steps from dump(); a step whose result is no longer there (a moved file gone) is left out. Returns how many came back."""
        import json

        try:
            data = json.loads(text)
        except ValueError:
            return 0

        def steps(rows, undo: bool) -> list[Step]:
            out = []
            for r in rows if isinstance(rows, list) else []:
                try:
                    st = Step(str(r["kind"]), [(str(a), str(b)) for a, b in r["pairs"]], str(r.get("note", "")))
                except (KeyError, TypeError, ValueError):
                    continue
                if _still_valid(st, undo):
                    out.append(st)
            return out

        self._undo, self._redo = steps(data.get("undo"), True), steps(data.get("redo"), False)
        del self._undo[: -self.limit]
        del self._redo[: -self.limit]
        return len(self._undo) + len(self._redo)

    def save_to(self, path, max_mb: float) -> None:
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(self.dump(int(max_mb * (1 << 20))), encoding="utf-8")

    def load_from(self, path) -> int:
        try:
            return self.load(Path(path).read_text(encoding="utf-8"))
        except OSError:
            return 0


def _still_valid(step: Step, undo: bool) -> bool:
    """Whether the step can still be done: for an undo what it made must be there, for a redo what it took must be."""
    for a, b in step.pairs:
        if step.kind in ("rename", "move", "trash"):
            if not os.path.lexists(b if undo else a):
                return False
        elif step.kind in ("copy", "new_folder", "extract", "compress", "split", "merge"):
            if undo and not os.path.lexists(b):
                return False
            if not undo and step.kind != "new_folder" and a and not os.path.lexists(a):
                return False
    return True


def _discard(path: Path) -> None:
    """To the recycle bin if there is one; deleted otherwise."""
    from PySide6.QtCore import QFile

    ok = QFile.moveToTrash(str(path))
    if not (ok[0] if isinstance(ok, tuple) else ok):
        _remove(path)


def _writable_then_retry(func, path, _exc) -> None:
    """Read-only files (as inside a .git folder) are made writable and removed, instead of stopping a delete halfway."""
    import stat

    os.chmod(path, stat.S_IWRITE)
    func(path)


def remove_tree(path) -> None:
    import sys

    if sys.version_info >= (3, 12):
        shutil.rmtree(path, onexc=_writable_then_retry)
    else:
        shutil.rmtree(path, onerror=_writable_then_retry)


LONG = "\\\\?\\"  # Windows' prefix for paths past 260 characters


# What Windows refuses in a name, and the names kept for devices.
NOT_IN_NAMES = '<>:"/\\|?*'
DEVICE_NAMES = {"CON", "PRN", "AUX", "NUL"} | {f"{d}{i}" for d in ("COM", "LPT") for i in range(1, 10)}


def name_problem(name: str) -> str | None:
    r"""Why `name` cannot be a file's or folder's name (None: it can). $, %, &, #, emoji and every script are fine; < > : " / \ | ? * are not."""
    bad = sorted({c for c in name if c in NOT_IN_NAMES or ord(c) < 32}, key=name.index)
    if bad:
        shown = " ".join("“%s”" % c if ord(c) >= 32 else "U+%04X" % ord(c) for c in bad)
        return f"{shown} not allowed in a name"
    if name.rstrip(" .") != name:
        return "A name ending in a dot or a space"
    if name.split(".")[0].strip().upper() in DEVICE_NAMES:
        return f"{name.split('.')[0]}: A name kept by Windows"
    return None


def long_form(path) -> Path:
    """On Windows, the path in its long form (\\\\?\\C:\\...), so names and paths past 260 characters still copy and move; elsewhere as it is."""
    import os

    text = str(path)
    if os.name != "nt" or text.startswith(LONG) or text.startswith("\\\\"):
        return Path(path)
    return Path(LONG + os.path.realpath(text))


def short_form(path) -> str:
    """The path as shown: Without the long-form prefix."""
    text = str(path)
    return text.removeprefix(LONG)


def _remove(path: Path) -> None:
    if path.is_dir() and not path.is_symlink():
        remove_tree(path)
    elif path.exists():
        path.unlink()


def _reverse(step: Step) -> None:
    for a, b in reversed(step.pairs):
        if step.kind in ("rename", "move", "trash"):
            Path(a).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(b, a)
        elif step.kind in ("copy", "new_folder", "extract", "compress", "split", "merge"):
            _remove(Path(b))


def _forward(step: Step) -> None:
    for a, b in step.pairs:
        if step.kind in ("rename", "move", "trash"):
            shutil.move(a, b)
        elif step.kind == "copy":
            _copy_any(Path(a), Path(b))
        elif step.kind == "new_folder":
            Path(b).mkdir()
        elif step.kind == "extract":
            from . import shell_ops

            shell_ops.extract(a, Path(b))
        elif step.kind == "compress":
            from . import shared_archive

            shared_archive.compress([p for p, dest in step.pairs if dest == b], b)
            return  # one archive for all the pairs of the step
        elif step.kind == "split":
            from . import shared_archive

            shared_archive.split(a, float(step.note or shared_archive.PART_MB))
            return  # the parts and the manifest are all the pairs of the step
        elif step.kind == "merge":
            from . import shared_archive

            shared_archive.merge(a, b)


# The time a private window gives what it writes (copies, moves into new places): 1 January 1980, shown as "(Unspecified)"; the original's dates are not carried over.
UNSPECIFIED = 315532800


def is_unspecified(secs: float) -> bool:
    return abs(secs - UNSPECIFIED) < 3


def _unspecified_text(dt):
    """Shown for a date a private window wrote: "(Unspecified)"; None for any other."""
    if hasattr(dt, "toSecsSinceEpoch") and is_unspecified(dt.toSecsSinceEpoch()):
        from .i18n import t

        return t("(Unspecified)")
    return None


def _register_date_text() -> None:
    from . import i18n

    i18n.date_hook(_unspecified_text)


_register_date_text()


def strip_dates(path: Path, when: float = UNSPECIFIED) -> None:
    try:
        os.utime(path, (when, when))
    except OSError:
        pass


def _copy_any(src: Path, dest: Path) -> None:
    if src.is_dir():
        shutil.copytree(src, dest)
    else:
        shutil.copy2(src, dest)




# How a second copy is named (Behavior > Duplicate names): {name} the name without its extension, {ext} the extension with its dot, {n} 2, 3, ...
# A pattern without {n} numbers from the second copy on, as Windows does ("a - copy.txt", then "a - copy (2).txt").
NAME_PATTERNS = (("name (2).ext", "{name} ({n}){ext}"), ("name - copy.ext", "{name} - copy{ext}"),
                 ("name-Copied.ext", "{name}-Copied{ext}"), ("name.ext.duplicate", "{name}{ext}.duplicate"))
name_pattern = "{name} ({n}){ext}"


def free_name(dest: Path, pattern: str | None = None) -> Path:
    """dest, or a free name made from `pattern` (the chosen one by default)
    if it is taken."""
    if not dest.exists():
        return dest
    pattern = pattern or name_pattern
    n = 2
    while True:
        p = pattern
        k = n
        if "{n}" not in p:
            # The first copy plain, then (2), (3) ... as Windows numbers them.
            k = n - 1
            p = p if n == 2 else p.replace("{ext}", " ({n}){ext}") if "{ext}" in p else p + " ({n})"
        try:
            candidate = dest.with_name(p.format(name=dest.stem, ext=dest.suffix, n=k))
        except (KeyError, IndexError, ValueError):
            candidate = dest.with_name(f"{dest.stem} ({n}){dest.suffix}")
        if not candidate.exists():
            return candidate
        n += 1


def decide(src: Path, dest: Path, choice: str) -> Path | None:
    """Where src should go given a clash at dest: a path, or None to skip. `choice` is one of CLASH_CHOICES except "ask"."""
    if choice == "replace":
        return dest
    if choice == "skip":
        return None
    if choice == "both":
        return free_name(dest)
    if choice == "newer":
        return dest if src.stat().st_mtime > dest.stat().st_mtime else None
    if choice == "larger":
        return dest if _size(src) > _size(dest) else None
    return None


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(f.stat().st_size for f in path.rglob("*") if f.is_file())




# The transfers of the program, one queue for the window's rows and for the transfer channel (rill/transferchannel.py).
import itertools  # noqa: E402

from . import shared_transfers  # noqa: E402

_ids = itertools.count(1)
THROTTLE = shared_transfers.Throttle(base=100_000_000)  # a slowed transfer keeps to a fraction of a disk's pace, not of a network's


class Scheduler:
    """Starts transfers as the limit "Transfers at once" (Auto or a number) allows: the highest priority first, the older first among equals (shared_transfers.pick_next). A transfer over the limit waits as "queued"; commands (pause, speed, priority, cancel, order) are those of shared_transfers.dispatch."""

    def __init__(self) -> None:
        self._lock = threading.RLock()
        self.jobs: dict[int, "Transfer"] = {}

    def limit(self) -> int:
        from . import limits

        return limits.get("transfers_at_once")

    def submit(self, t: "Transfer") -> None:
        with self._lock:
            self.jobs[t.id] = t
            t.state = "queued"
            t.finished.connect(lambda t=t: self._ended(t))
        self.pump()

    def pump(self) -> None:
        while True:
            with self._lock:
                running = sum(1 for j in self.jobs.values() if j.state in ("running", "paused"))
                own = [j for j in self.jobs.values() if not getattr(j, "passive", False)]  # a transfer of another queue only counts and answers commands
                nxt = shared_transfers.pick_next(own) if running < self.limit() else None
                if nxt is None:
                    return
                nxt.state = "running"
            nxt.start()

    def _ended(self, t: "Transfer") -> None:
        with self._lock:
            t.state = "cancelled" if t.cancelled else "failed" if t.error else "done"
            self.jobs.pop(t.id, None)
        self.pump()

    def register(self, job) -> None:
        """A transfer that another queue runs (a server's tab keeps its own, one at a time): it shows in the records, counts toward the limit while it runs, and takes the commands it can (cancel, priority)."""
        with self._lock:
            self.jobs[job.id] = job

    def unregister(self, job) -> None:
        with self._lock:
            self.jobs.pop(job.id, None)
        self.pump()

    def records(self) -> list[dict]:
        with self._lock:
            return [j.record() for j in self.jobs.values()]

    # The commands of shared_transfers.dispatch.
    def _get(self, jid: int) -> "Transfer":
        try:
            return self.jobs[jid]
        except KeyError:
            raise LookupError(f"no transfer {jid}") from None

    def pause(self, jid: int, on: bool = True) -> None:
        t = self._get(jid)
        if getattr(t, "passive", False):
            raise ValueError("a transfer to or from a server cannot be paused")
        t.pause(on)
        if t.state in ("running", "paused"):
            t.state = "paused" if on else "running"

    def set_speed(self, jid: int, value) -> None:
        if getattr(self._get(jid), "passive", False):
            raise ValueError("the speed of a transfer to or from a server is set by its connection")
        self._get(jid).speed = shared_transfers.clamp_speed(value)

    def set_priority(self, jid: int, value) -> None:
        self._get(jid).priority = int(value)
        self.pump()

    def cancel(self, jid: int) -> None:
        t = self._get(jid)
        if getattr(t, "passive", False):
            t.cancel()
            return
        t.cancel()
        if t.state == "queued":  # never started: nothing will end it
            with self._lock:
                t.state = "cancelled"
                self.jobs.pop(jid, None)
            t.cancelled = True
            t.finished_step.emit(None, "Cancelled")

    def order(self, ids: list[int]) -> None:
        for jid, pr in shared_transfers.order_priorities(ids).items():
            if jid in self.jobs:
                self.jobs[jid].priority = pr
        self.pump()

    def command(self, msg: dict) -> dict:
        return shared_transfers.dispatch(self, msg)


SCHEDULER = Scheduler()


class Transfer(QThread):
    """Copies or moves `sources` into `target`. Signals report progress (bytes done, bytes in all, current name), a clash waiting for an answer, and the finished step for the undo history."""

    progress = Signal(int, int, str)
    clash = Signal(str)  # name; answer with answer_clash()
    finished_step = Signal(object, str)  # Step or None, summary text

    def __init__(self, sources: list[str], target: str, *, move: bool, clash_choice: str = "ask") -> None:
        super().__init__()
        self.sources = [Path(s) for s in sources]
        self.target = Path(target)
        self.move = move
        self.clash_choice = clash_choice
        self._paused = threading.Event()
        self._paused.set()
        self._cancel = False
        # Cancelled midway: The item being made then (only if this transfer made it), so a revert can take it away too.
        self.partial = None
        self.cancelled = False
        self._answer: str | None = None
        self._answered = threading.Event()
        self._apply_to_all = False
        self.speed = 1.0  # 1 full, 0.5 half, 0.2 slow (others go first)
        self.id = next(_ids)
        self.priority = 0  # a higher number runs first (Scheduler)
        self.state = "queued"
        self.error = ""
        self._done = 0
        self._total = 0

    def record(self) -> dict:
        """The transfer as a record of the transfer channel (shared_transfers.record)."""
        what = self.sources[0].name if len(self.sources) == 1 else f"{len(self.sources)} items"
        return shared_transfers.record(self.id, "move" if self.move else "copy", what, self._done, self._total, 0.0, self.state, self.speed, self.priority, self.error)

    def begin(self) -> None:
        """Starts through the scheduler: at once, or when the limit of transfers at once allows."""
        SCHEDULER.submit(self)


    def pause(self, on: bool) -> None:
        if on:
            self._paused.clear()
        else:
            self._paused.set()

    def cancel(self) -> None:
        self._cancel = True
        self._paused.set()
        self._answered.set()

    def answer_clash(self, choice: str, apply_to_all: bool) -> None:
        self._answer = choice
        self._apply_to_all = apply_to_all
        self._answered.set()


    def run(self) -> None:
        # Long forms throughout (a name or a path past 260 characters failed).
        sources = [long_form(s) for s in self.sources]
        self.target = long_form(self.target)
        total = sum(_size(s) for s in sources if s.exists())
        self._done = 0
        self._total = max(total, 1)
        pairs: list[tuple[str, str]] = []
        for src in sources:
            if self._cancel:
                break
            dest = self.target / src.name
            aside = None
            if dest == src:
                dest = free_name(dest)
            elif dest.exists():
                choice = self.clash_choice
                if choice == "ask":
                    self._answered.clear()
                    self.clash.emit(src.name)
                    self._answered.wait()
                    if self._cancel:
                        break
                    choice = self._answer or "skip"
                    if self._apply_to_all:
                        self.clash_choice = choice
                where = decide(src, dest, choice)
                if where is None:
                    self._done += _size(src)
                    continue
                if where == dest:
                    # Replace: The old item is set aside, not deleted, until the new one is complete; then it goes to the recycle bin.
                    aside = free_name(dest.with_name(".replaced-" + dest.name))
                    os.replace(dest, aside)
                dest = where
            made_here = not dest.exists()
            try:
                if self.move and _same_drive(src, dest):
                    os.replace(src, dest)
                    if getattr(self, "strip_meta", False):
                        self._scrub_moved(dest)
                    self._done += _size(dest)
                else:
                    self._copy_tree(src, dest)
                    if self.move and not self._cancel:
                        _remove(src)
                if not self._cancel:
                    pairs.append((str(src), str(dest)))
                elif made_here and dest.exists() and not self.move:
                    self.partial = dest
                if aside is not None:
                    if self._cancel:
                        _remove(dest)
                        os.replace(aside, dest)
                    else:
                        _discard(aside)
            except OSError as exc:
                if aside is not None and aside.exists():
                    if dest.exists():
                        _remove(dest)
                    os.replace(aside, dest)
                self.finished_step.emit(None, f"Stopped: {exc}")
                return
        kind = "move" if self.move else "copy"
        n = len(pairs)
        verb = "Moved" if self.move else "Copied"
        what = Path(pairs[0][0]).name if n == 1 else f"{n} items"
        self.cancelled = self._cancel
        text = f"{verb} {what}" + (" (cancelled)" if self._cancel else "")
        if self.__dict__.get("scrub_notes") and not self._cancel:
            from . import scrub

            text += f" ({scrub.summary(self.scrub_notes)})"
        self.finished_step.emit(Step(kind, pairs) if pairs else None, text)

    def _date(self, src=None) -> float:
        """The date for a copy from a private window: the window's choice (Settings, else the theme's), one draw for each file."""
        from . import scrub

        choice = getattr(self, "date_choice", ("unspecified", ""))
        if choice[0] == "keep" and src is not None:
            try:
                return os.stat(src).st_mtime  # the original time, kept
            except OSError:
                pass
        return scrub.date_for(choice)

    def _scrub_moved(self, dest: Path) -> None:
        """A move inside the drive only renames: what arrived is scrubbed where it is (it is the item itself, as a move leaves no other)."""
        from . import scrub

        self.__dict__.setdefault("scrub_notes", []).extend(scrub.scrub_tree(dest))

    def _copy_tree(self, src: Path, dest: Path) -> None:
        if src.is_dir():
            dest.mkdir(parents=True, exist_ok=True)
            for child in src.iterdir():
                if self._cancel:
                    return
                self._copy_tree(child, dest / child.name)
            strip_dates(dest, self._date(src)) if getattr(self, "strip_meta", False) else shutil.copystat(src, dest)
            return
        with open(src, "rb") as fin, open(dest, "wb") as fout:
            while True:
                self._paused.wait()
                if self._cancel:
                    break
                chunk = fin.read(CHUNK)
                if not chunk:
                    break
                fout.write(chunk)
                self._done += len(chunk)
                if self.speed < 1.0:
                    # Slower on purpose: shared_transfers' throttle gives the wait that keeps this transfer to its fraction.
                    import time

                    time.sleep(min(THROTTLE.wait(self.id, self.speed, len(chunk)), 1.0))
                self.progress.emit(self._done, self._total, src.name)
        if self._cancel:
            dest.unlink(missing_ok=True)
        elif getattr(self, "strip_meta", False):
            from . import scrub

            note, removed = scrub.scrub_file(dest)  # the copy only: the metadata of its kind out of it
            self.__dict__.setdefault("scrub_notes", []).append((dest.name, note, removed))
            strip_dates(dest, self._date(src))  # a private window's copy: no dates carried over
        else:
            shutil.copystat(src, dest)


def revert_transfer(t, step) -> None:
    """Undoes a cancelled copy or move: What was finished goes back (a copy removed, a move moved back), and a half-made copy is taken away."""
    if step is not None:
        _reverse(step)
    if t.partial is not None and Path(t.partial).exists():
        _remove(Path(t.partial))


def _same_drive(a: Path, b: Path) -> bool:
    try:
        return os.stat(a).st_dev == os.stat(b.parent).st_dev
    except OSError:
        return False


def needs_admin(text: str) -> bool:
    """Whether a failure reads as a lack of rights (Windows' "Access is denied", Python's PermissionError)."""
    t = text.lower()
    return "permission denied" in t or "access is denied" in t or "errno 13" in t or "winerror 5" in t
