"""A remote folder in a tab: a list of the folder's items with an address, Back, Up and Refresh, the connection's state, and the transfers (progress, speed, Cancel). Every call to the server runs in a worker thread."""

from __future__ import annotations

import posixpath
import shutil
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import QFileSystemWatcher, QPointF, QRectF, QThread, QTimer, Qt, QUrl, Signal
from PySide6.QtGui import QColor, QDesktopServices, QPainter, QGuiApplication, QKeySequence, QShortcut, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QToolButton, QTreeView, QVBoxLayout, QWidget)

from ..i18n import t, tid
from ..names import count
from . import address, between, clip, marks, secrets
from .manager import Manager, manager
from .safety import is_risky, mark_from_internet, safe_name
from .sftp import Cancelled, Connection, Entry, HostKeyChanged, HostKeyUnknown, NeedSecret, RemoteError


RESUME_TRIES = 3  # reconnections one transfer may use


class Job(QThread):
    """Runs fn(job) off the window's thread; the result or the error comes back as a signal."""

    done = Signal(object)
    failed = Signal(object)
    progress = Signal(int, int)

    _alive: set = set()  # A running thread is never freed with its tab

    def __init__(self, fn, parent=None) -> None:
        super().__init__(None)
        self.fn = fn
        self.cancel = threading.Event()

    def run(self) -> None:
        try:
            result = self.fn(self)
        except BaseException as e:  # noqa: BLE001 - every failure is shown, none kills the thread silently
            self.failed.emit(e)
        else:
            self.done.emit(result)


def human_size(n: int) -> str:
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024 or unit == "TB":
            return f"{n:.0f} {unit}" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return ""


def _sorted(entries: list[Entry]) -> list[Entry]:
    from ..filemodel import natural

    return sorted(entries, key=lambda e: (not e.is_dir, natural(e.name)))


class _MarkedTree(QTreeView):
    """The list, with a large faint picture of the remote mark behind it."""

    def paintEvent(self, event) -> None:  # noqa: N802 - Qt override
        p = QPainter(self.viewport())
        side = min(self.viewport().width(), self.viewport().height()) * 0.8
        if side > 60:
            color = QColor(marks.BAND)
            color.setAlphaF(0.09)
            r = QRectF(0, 0, side, side)
            r.moveCenter(QPointF(self.viewport().width() / 2, self.viewport().height() / 2))
            marks.draw(p, r, color, self.owner.transfer_dir, self.owner.phase)
            look = marks.look_for(self.owner.window())
            if self.owner.number and look["background"]:  # the server's number beside the picture (a plain background only, as the theme or Settings say)
                f = p.font()
                f.setBold(True)
                f.setPixelSize(int(side * 0.4 * look["size"]))
                p.setFont(f)
                p.setPen(color)
                p.drawText(QRectF(r.right() - side * 0.05, r.top(), side * 0.6, side), Qt.AlignVCenter | Qt.AlignLeft, str(self.owner.number))
        p.end()
        super().paintEvent(event)


def _timing_of(self, key: str) -> int:
    from .. import timing

    return timing.of(self, key)


def operations_scheduler():
    from ..operations import SCHEDULER

    return SCHEDULER


class RemoteView(QWidget):
    _timing = _timing_of

    """One remote folder. `window_hooks` (set by the window): `other_folder()` gives the local folder of another tab, or None."""

    title_changed = Signal(str)
    mark_changed = Signal()  # the arrows moved (a transfer runs or ended): the tab's and the window's icon are drawn again
    _ask_clash = Signal(str, object)
    _said = Signal(str)  # a sentence from a worker thread, shown by the tab

    def __init__(self, loc: address.Location, folder: str | None = None, mgr: Manager | None = None, parent=None) -> None:
        super().__init__(parent)
        self.mgr = mgr or manager()
        self.loc = loc
        self.conn: Connection = self.mgr.acquire(loc)
        self.path = folder or loc.folder or "/"
        self.state = "connecting"  # connecting, online, offline
        self._history: list[str] = []
        self._at = -1
        self._entries: list[Entry] = []
        self._jobs: list[Job] = []
        self._transfer: Job | None = None
        self.status = None  # the window's status line for this tab (attach_status): a running transfer is a row there
        self._row = None
        self._queue: list = []
        self._queue_busy = False
        self._temp = Path(tempfile.mkdtemp(prefix="rill-remote-"))
        self._opened: dict[str, str] = {}  # local temp copy -> remote path
        self._watch = QFileSystemWatcher(self)
        self._watch.fileChanged.connect(self._copy_changed)
        self._pending_upload: set[str] = set()
        self.other_folder = lambda: None
        self.token = between.register(self)
        self.number = marks.number(loc.key())  # which server this is: the window gives it its identity as Settings > Remote says (a Greek letter, a name, user@host) once it has the settings
        self.transfer_dir: str | None = None  # "up" or "down" while a transfer runs
        self.phase = 0.0
        self._spin = QTimer(self)  # runs only during a transfer: no idle cost
        self._spin.setInterval(120)
        self._spin.timeout.connect(self._turn)
        self.show_hidden = False
        from PySide6.QtWidgets import QStyle

        self._folder_icon = self.style().standardIcon(QStyle.SP_DirIcon)
        self._file_icon = self.style().standardIcon(QStyle.SP_FileIcon)
        self._fade = QTimer(self)  # a note that is only news goes after a while; a problem stays
        self._fade.setSingleShot(True)
        self._fade.timeout.connect(self._clear_note)
        self._asked = 0
        self._want = ""
        self.loading_since = 0.0
        self._closed = False
        self._ask_clash.connect(self._answer_clash, Qt.BlockingQueuedConnection)
        self._said.connect(lambda text: self.say(text))
        self._last_policy = None  # what the user answered to the first name clash of the running transfer
        self._resume = False  # a transfer that goes on after a lost connection continues the files it had begun
        self._build()
        QTimer.singleShot(0, self.start)

    def attach_status(self, status) -> None:
        """The status line of this tab (the window makes it as it makes the line of a folder tab): transfers show there as rows, and the sentences of `say` are kept in its history. Without it the tab's own bar is used."""
        self.status = status
        self._col.addWidget(status)

    @staticmethod
    def _what(names: list[str]) -> str:
        """What a transfer moves, in a few words: the name, or the count."""
        return names[0] if len(names) == 1 else count(len(names), "item")

    # --- layout ---
    def _build(self) -> None:
        col = QVBoxLayout(self)
        self._col = col
        col.setContentsMargins(0, 0, 0, 4)
        col.setSpacing(4)
        band = QFrame()  # A thin band across the top: this tab is on another machine
        band.setFixedHeight(4)
        band.setStyleSheet(f"background: {marks.BAND.name()};")
        col.addWidget(band)
        bar = QHBoxLayout()
        bar.setContentsMargins(4, 0, 4, 0)
        self.back_btn, self.up_btn, self.refresh_btn = QToolButton(), QToolButton(), QToolButton()
        from .. import icons

        ink = self.palette().buttonText().color()
        for b, name, tip, fn in ((self.back_btn, "back", "Back (Alt+Left)", self.go_back), (self.up_btn, "up", "Up (Alt+Up)", self.go_up),
                                 (self.refresh_btn, "refresh", "Refresh (F5)", self.refresh)):
            b.setIcon(icons.icon(name, ink, size=20))
            b.setToolTip(t(tip))
            b.clicked.connect(fn)
            bar.addWidget(b)
        self.address_edit = QLineEdit()
        self.address_edit.returnPressed.connect(self._address_entered)
        bar.addWidget(self.address_edit, 1)
        self.state_btn = QPushButton()
        self.state_btn.clicked.connect(self._state_clicked)
        bar.addWidget(self.state_btn)
        col.addLayout(bar)
        self.message = QLabel()
        self.message.setWordWrap(True)
        self.message.hide()
        col.addWidget(self.message)

        self.model = QStandardItemModel(0, 3, self)
        self.model.setHorizontalHeaderLabels([t("Name"), t("Size"), t("Modified")])
        self.tree = _MarkedTree()
        self.tree.owner = self
        self.tree.setModel(self.model)
        self.tree.setRootIsDecorated(False)
        self.tree.setAlternatingRowColors(True)
        self.tree.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.tree.setEditTriggers(QAbstractItemView.NoEditTriggers)
        self.tree.setAcceptDrops(True)
        self.tree.setDragDropMode(QAbstractItemView.DragDrop)
        self.tree.setDefaultDropAction(Qt.CopyAction)
        self.tree.setContextMenuPolicy(Qt.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self._menu)
        self.tree.doubleClicked.connect(lambda i: self._open_row(i.row()))
        head = self.tree.header()
        head.setStretchLastSection(False)
        head.setSectionResizeMode(0, QHeaderView.Stretch)
        head.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        head.setSectionResizeMode(2, QHeaderView.ResizeToContents)
        self.tree.dragEnterEvent = self._drag_enter
        self.tree.dragMoveEvent = self._drag_enter
        self.tree.dropEvent = self._drop
        self.tree.startDrag = self._start_drag
        col.addWidget(self.tree, 1)

        row = QHBoxLayout()
        self.transfer_label = QLabel()
        self.bar = QProgressBar()
        self.bar.setTextVisible(False)
        self.cancel_btn = QPushButton(t("Cancel"))
        self.cancel_btn.clicked.connect(self.cancel_transfer)
        for w in (self.transfer_label, self.bar, self.cancel_btn):
            row.addWidget(w, 1 if w is self.bar else 0)
        self.transfer_box = QWidget()
        self.transfer_box.setLayout(row)
        row.setContentsMargins(0, 0, 0, 0)
        self.transfer_box.hide()
        col.addWidget(self.transfer_box)

        for keys, fn in (("Return", lambda: self._open_row(self._row())), ("Backspace", self.go_back), ("F5", self.refresh),
                         ("Delete", self.delete_chosen), ("F2", self.rename_chosen), ("Ctrl+C", self.copy_chosen), ("Ctrl+V", self.paste),
                         ("Ctrl+Shift+N", self.new_folder),
                         ("Ctrl+Shift+U", self.upload_files), ("Ctrl+Shift+D", self.download_to)):
            QShortcut(QKeySequence(keys), self.tree, activated=fn, context=Qt.WidgetShortcut)
        self._show_state()

    # --- connection ---
    def start(self) -> None:
        """Connect (or reconnect), then list the folder."""
        if self._closed:
            return
        self.state = "connecting"
        self._show_state()
        def work(j):
            self.conn.ensure(1) if self.conn.client else self.conn.connect()
            return self.conn.home() if self.path in ("", "~") else self.path

        job = self._run(work)
        job.done.connect(self._connected)
        job.failed.connect(self._connect_failed)

    def pq_note(self) -> str:
        """One plain sentence when the key exchange is classical (empty when post-quantum or not known)."""
        from .sftp import CLASSICAL_WARNING, is_post_quantum

        kex = getattr(self.conn, "kex", "")
        return CLASSICAL_WARNING if kex and not is_post_quantum(kex) else ""

    def kex_line(self) -> str:
        """The key exchange agreed on, named, with whether it is post-quantum (empty until connected)."""
        from .sftp import is_post_quantum

        kex = getattr(self.conn, "kex", "")
        if not kex:
            return ""
        return f"{t('Key exchange')}: {kex} ({t('post-quantum') if is_post_quantum(kex) else t('classical')})"

    def _connected(self, path: str) -> None:
        self.path = path
        self.state = "online"
        note = self.pq_note()
        if note:
            self.say(t(note))
        elif self.kex_line() and getattr(self, "setting", lambda k, d=None: d)("show_key_exchange", True):
            self.say(self.kex_line())  # the exchange agreed on, named, once at the connection
        self._clear_message()
        self._show_state()
        self.load(self.path, record=True)

    def _connect_failed(self, e) -> None:
        if self._closed:
            return
        if isinstance(e, HostKeyUnknown):
            if self._trust(e):
                self.mgr.known.trust(e.host, e.port, e.key)
                self.start()
                return
            return self._offline(t("The host was not trusted"))
        if isinstance(e, HostKeyChanged):
            return self._offline(tid("remote_key_changed", host=e.host, old=e.old, new=e.fingerprint), problem=True)
        if isinstance(e, NeedSecret):
            got = self._ask_secret(e)
            if got is not None:
                secret, remember = got
                if e.kind == "passphrase":
                    self.conn.passphrase = secret
                else:
                    self.conn.password = secret
                    if remember:
                        if not secrets.put(self.loc.key(), secret):
                            self.say(t("No keyring is available, the password is not kept"))
                self.start()
                return
            return self._offline(t(str(e)))
        self._offline(t(str(e)))

    def _trust(self, e: HostKeyUnknown) -> bool:
        box = QMessageBox(self)
        box.setWindowTitle(t("Unknown host"))
        box.setText(tid("remote_unknown_host", host=e.host, kind=e.key.get_name(), fingerprint=e.fingerprint))
        ok = box.addButton(t("Trust and continue"), QMessageBox.AcceptRole)
        box.addButton(t("Cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec()
        return box.clickedButton() is ok

    def _ask_secret(self, e: NeedSecret):
        """(secret, remember) or None."""
        dlg = QDialog(self)
        dlg.setWindowTitle(t("Remote connection"))
        col = QVBoxLayout(dlg)
        col.addWidget(QLabel(f"{t(str(e))} ({self.loc.label()})"))
        field = QLineEdit()
        field.setEchoMode(QLineEdit.Password)
        col.addWidget(field)
        keep = QCheckBox(t("Keep password in system keyring"))
        keep.setVisible(secrets.available() and e.kind == "password")
        col.addWidget(keep)
        box = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        box.accepted.connect(dlg.accept)
        box.rejected.connect(dlg.reject)
        col.addWidget(box)
        dlg.setMinimumWidth(380)
        field.setFocus()
        if not dlg.exec():
            return None
        return field.text(), keep.isChecked()

    def _offline(self, why: str, problem: bool = False) -> None:
        self.state = "offline"
        self._show_state()
        self.message.setText(why)
        self.message.setStyleSheet("color: #b00020;")
        self.message.show()
        self._fade.stop()
        self.tree.setEnabled(False)

    def _clear_message(self) -> None:
        self.message.hide()
        self.tree.setEnabled(True)

    def _show_state(self) -> None:
        words = {"connecting": "Connecting", "online": "Disconnect", "offline": "Retry"}[self.state]
        self.state_btn.setText(t(words))
        self.state_btn.setEnabled(self.state != "connecting")
        self.setToolTip(address.make(self.loc, self.path))

    def _state_clicked(self) -> None:
        if self.state == "online":
            self.disconnect()
        else:
            self.start()

    def disconnect(self) -> None:
        self.cancel_transfer()
        self.conn.close()
        self.state = "offline"
        self._show_state()
        self._offline(t("Disconnected"))

    def say(self, text: str) -> None:
        if self.status is not None:
            self.status.say(text)
        self.message.setText(text)
        self.message.setStyleSheet("")
        self.message.show()
        self._fade.start(self._timing("server_message_ms"))

    def _clear_note(self) -> None:
        if self.state != "offline" and "b00020" not in self.message.styleSheet():
            self.message.hide()

    # --- jobs ---
    def _run(self, fn) -> Job:
        job = Job(fn)
        self._jobs.append(job)
        Job._alive.add(job)

        def over(j=job) -> None:
            Job._alive.discard(j)
            if j in self._jobs:
                self._jobs.remove(j)

        job.finished.connect(over)
        job.start()
        return job

    # --- listing and moving about ---
    def load(self, path: str, record: bool = True) -> None:
        path = posixpath.normpath(path) if path else "/"
        self._asked += 1
        self._want = path  # A refresh meanwhile follows where the user is going, not where the list still is
        mine = self._asked  # A slow answer never replaces a later one
        job = self._run(lambda j: self.conn.list(path))
        job.done.connect(lambda entries, p=path, n=mine: self._listed(p, entries, record, n))
        job.failed.connect(lambda e, n=mine: n == self._asked and self._list_failed(e))
        self.loading_since = time.monotonic()
        QTimer.singleShot(self._timing("loading_slow_ms"), lambda n=mine: n == self._asked and self.loading_since and self._slow())

    def _slow(self) -> None:
        """A folder that takes long to come: the tab says so instead of looking frozen."""
        if not self._closed and self.loading_since:
            self.say(t("Loading"))

    def _listed(self, path: str, entries: list, record: bool, n: int = 0) -> None:
        if self._closed or (n and n != self._asked):
            return
        self.loading_since = 0.0
        self.path = path
        self._entries = _sorted(entries)
        if record:
            del self._history[self._at + 1:]
            if not self._history or self._history[-1] != path:
                self._history.append(path)
            self._at = len(self._history) - 1
        self._fill()
        self.address_edit.setText(address.make(self.loc, path))
        self.title_changed.emit(self.title())
        self.state = "online"
        self._clear_message()
        self._show_state()

    def _list_failed(self, e) -> None:
        self.loading_since = 0.0
        if self._closed:
            return
        if not self.conn.alive():
            self._offline(t(str(e)))
        else:
            self.say(t(str(e)))

    def _fill(self) -> None:
        self.model.removeRows(0, self.model.rowCount())
        for e in self._entries:
            if e.name.startswith(".") and not self.show_hidden:
                continue
            name = QStandardItem(e.name + ("/" if e.is_dir else ""))
            name.setIcon(self._folder_icon if e.is_dir else self._file_icon)
            name.setData(e.name, Qt.UserRole)
            size = QStandardItem("" if e.is_dir else human_size(e.size))
            size.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
            when = QStandardItem(datetime.fromtimestamp(e.mtime).strftime("%Y-%m-%d %H:%M") if e.mtime else "")
            self.model.appendRow([name, size, when])

    def title(self) -> str:
        return f"{self.loc.host}: {posixpath.basename(self.path.rstrip('/')) or '/'}"

    def current_folder_path(self) -> str:
        return address.make(self.loc, self.path)

    def go_up(self) -> None:
        parent = posixpath.dirname(self.path.rstrip("/")) or "/"
        if parent != self.path:
            self.load(parent)

    def go_back(self) -> None:
        if self._at > 0:
            self._at -= 1
            self.load(self._history[self._at], record=False)

    def go_forward(self) -> None:
        if self._at < len(self._history) - 1:
            self._at += 1
            self.load(self._history[self._at], record=False)

    def refresh(self) -> None:
        if self.state == "offline":
            self.start()
        else:
            self.load(self._want or self.path, record=False)

    def navigate(self, where: str) -> None:
        loc = address.parse(where) if address.is_remote(where) else None
        self.load(loc.folder if loc else where)

    def _address_entered(self) -> None:
        self.navigate(self.address_edit.text().strip())

    def _row(self) -> int:
        i = self.tree.currentIndex()
        return i.row() if i.isValid() else -1

    def _chosen(self) -> list[Entry]:
        rows = sorted({i.row() for i in self.tree.selectionModel().selectedRows()})
        names = [self.model.item(r, 0).data(Qt.UserRole) for r in rows]
        return [e for e in self._entries if e.name in names]

    def _entry_at(self, row: int) -> Entry | None:
        if row < 0 or row >= self.model.rowCount():
            return None
        name = self.model.item(row, 0).data(Qt.UserRole)
        return next((e for e in self._entries if e.name == name), None)

    def _join(self, name: str) -> str:
        return posixpath.join(self.path, name)

    def _join_in(self, folder: str, name: str) -> str:
        return posixpath.join(folder, name)

    def _open_row(self, row: int) -> None:
        e = self._entry_at(row)
        if e is None:
            return
        if e.is_dir:
            self.load(self._join(e.name))
        else:
            self.open_file(e)

    # --- opening a file: a temporary copy, uploaded again when saved ---
    def open_file(self, e: Entry) -> None:
        remote = self._join(e.name)
        folder = self._temp / str(abs(hash(remote)))
        folder.mkdir(exist_ok=True)
        local = folder / safe_name(e.name)  # The name download_tree gives it
        self._transfer_job(lambda j: self._do_download([remote], folder, j, single=True), f"{t('Downloading')} {e.name}", e.size,
                           lambda _r, lp=str(local), rp=remote: self._opened_copy(lp, rp), direction="down")

    def _opened_copy(self, local: str, remote: str) -> None:
        self._opened[local] = remote
        self._watch.addPath(local)
        mark_from_internet(local)
        if is_risky(local) and not self._allow_run(Path(local).name):
            self.say(tid("remote_not_opened"))
            return
        QDesktopServices.openUrl(QUrl.fromLocalFile(local))

    def _allow_run(self, name: str) -> bool:
        """A program or script from a server runs only after a plain question, with Cancel as the default."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t("Open"))
        box.setText(tid("remote_open_risky", name=name, host=self.loc.host))
        go = box.addButton(t("Open"), QMessageBox.AcceptRole)
        box.addButton(t("Cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec()
        return box.clickedButton() is go

    def _copy_changed(self, local: str) -> None:
        # Editors replace the file; watch again, and wait a moment for the writes to end
        if local not in self._pending_upload:
            self._pending_upload.add(local)
            QTimer.singleShot(1200, lambda: self._offer_upload(local))

    def _offer_upload(self, local: str) -> None:
        self._pending_upload.discard(local)
        if self._closed or local not in self._opened or not Path(local).is_file():
            return
        if local not in self._watch.files():
            self._watch.addPath(local)
        remote = self._opened[local]
        box = QMessageBox(self)
        box.setWindowTitle(t("Saved copy"))
        box.setText(tid("remote_upload_changes", name=Path(local).name, host=self.loc.host))
        up = box.addButton(t("Upload changes"), QMessageBox.AcceptRole)
        box.addButton(t("Keep local copy"), QMessageBox.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec()
        if box.clickedButton() is up:
            self._transfer_job(lambda j: self._do_upload([local], posixpath.dirname(remote), j, replace=True), f"{t('Uploading')} {Path(local).name}",
                               Path(local).stat().st_size, lambda _r: self.refresh())

    # --- transfers ---
    def _transfer_job(self, fn, label: str, total: int = 0, on_done=None, direction: str = "up") -> None:
        """Runs at once, or after the transfers before it (they queue in the order asked). `direction`: "up" or "down" for the moving arrow."""
        from .jobrecord import JobRecord

        rec = JobRecord(self, label, direction, total)
        operations_scheduler().register(rec)
        fn = self._tracked(fn, rec)
        if self._transfer is not None or self._queue_busy:
            self._queue.append((fn, label, total, on_done, direction))
            self.say(tid("remote_queued", n=len(self._queue)))
            if self._row is not None:
                self._row.set_queued(len(self._queue))
            return
        self._start_transfer(fn, label, on_done, direction)

    def _tracked(self, fn, rec):
        """The work of a transfer, with its record told when it begins and ends."""
        def run(job):
            rec.began()
            try:
                result = fn(job)
            except Exception as exc:  # noqa: BLE001 - told, then raised as before
                rec.ended(str(exc))
                raise
            rec.ended()
            return result

        run.record = rec
        return run

    def cancel_job(self, rec) -> None:
        """Cancel from the shared queue: the running transfer is stopped, a waiting one is taken out."""
        if self._transfer is not None and getattr(getattr(self._transfer, "fn", None), "record", None) is rec:
            self._transfer.cancel.set()
            return
        self._queue = [q for q in self._queue if getattr(q[0], "record", None) is not rec]
        rec.state = "cancelled"
        from ..operations import SCHEDULER

        SCHEDULER.unregister(rec)

    def _turn(self) -> None:
        self.phase = (self.phase + 0.1) % 1.0
        self.tree.viewport().update()
        self.mark_changed.emit()

    def _resilient(self, fn):
        """A transfer that survives a lost connection: reconnect (a few tries), then run it again with resume, so the file it was at continues
        where it stopped and the files already done are skipped. A cancel, a refused login or a lost server ends it as before."""
        def run(job):
            tries = 0
            while True:
                try:
                    return fn(job)
                except RemoteError:
                    if job.cancel.is_set() or self.conn.alive() or tries >= RESUME_TRIES or self._last_policy == "both":
                        raise  # (a "Keep both" answer made copies under other names: running it again would make more)
                    tries += 1
                    self.conn.ensure(3)
                    self._resume = True
                    self._said.emit(tid("remote_reconnected"))
        run.record = getattr(fn, "record", None)  # the record of the shared queue goes with the work
        return run

    def _start_transfer(self, fn, label: str, on_done, direction: str = "up") -> None:
        self._resume = False
        self._last_policy = None
        self._label_now = label
        fn = self._resilient(fn)
        self.transfer_dir = direction
        self._spin.start()
        job = self._run(fn)
        self._transfer = job
        self._t0 = time.monotonic()
        self.transfer_label.setText(label)
        self.bar.setRange(0, 0)
        if self.status is not None:  # a row in the status line, as a copy has; the tab's own bar stays away
            from .row import RemoteRow

            self._row = RemoteRow(f"{label} - {self.loc.host}", direction, self.number, self.cancel_transfer)
            self._row.set_queued(len(self._queue))
            self.status.add_row(self._row)
        else:
            self.transfer_box.show()
        job.progress.connect(self._progressed)
        job.done.connect(lambda r, j=job: (on_done(r) if on_done and not self._closed else None, self._transfer_ended(j, None)))
        job.failed.connect(lambda e, j=job: self._transfer_ended(j, e))

    def _progressed(self, done: int, total: int) -> None:
        self.bar.setRange(0, max(total, 1))
        self.bar.setValue(min(done, max(total, 1)))
        dt = max(time.monotonic() - self._t0, 0.001)
        self.transfer_label.setText(f"{human_size(done)} / {human_size(total)}  {human_size(int(done / dt))}/s")
        if self._row is not None:
            self._row.update_progress(done, total, int(done / dt))

    def _transfer_ended(self, job: Job, e) -> None:
        if self._transfer is job:
            self._transfer = None
        self.transfer_box.hide()
        if self._row is not None:  # the row goes; the sentence of the end is said in the line
            if self.status is not None:
                self.status.remove_transfer(self._row)
            self._row = None
        if self._closed:
            return
        if not isinstance(e, Cancelled):
            self._notice(e)
        if e is not None and self._queue and not isinstance(e, Cancelled) and not self.conn.alive():
            self._queue.clear()  # The connection is gone; the rest could not run
        elif self._queue:
            fn, label, _total, on_done, direction = self._queue.pop(0)
            self._start_transfer(fn, label, on_done, direction)
        if self._transfer is None and not self._queue:
            self._spin.stop()
            self.transfer_dir = None
            self.tree.viewport().update()
            self.mark_changed.emit()
        if e is None:
            return
        if isinstance(e, Cancelled):
            self.say(t("Cancelled"))
        elif not self.conn.alive() and isinstance(e, RemoteError):
            self._offline(t(str(e)))
        else:
            self.say(t(str(e)))

    def _notice(self, e) -> None:
        """A system notice for the end of a transfer, as Settings > Notice allows (remote transfers are the ones it is on for by default)."""
        win = self.window()
        settings = getattr(win, "_settings", None)
        if settings is None or getattr(win, "private", False):
            return
        from . import marks  # noqa: F401
        from .. import notices

        label = getattr(self, "_label_now", "")
        host = self.loc.host
        if e is None:
            notices.send(settings, notices.NETWORK, t("Transfer finished"), f"{label} - {host}", plain=t("Transfer finished"))
        else:
            notices.send(settings, notices.NETWORK, t("Transfer failed"), f"{label} - {host}: {e}", failure=True, plain=t("Transfer failed"))

    def busy(self) -> bool:
        return self._transfer is not None

    def cancel_transfer(self) -> None:
        self._queue.clear()
        if self._transfer is not None:
            self._transfer.cancel.set()

    def _answer_clash(self, name: str, holder: dict) -> None:
        if "all" in holder:
            holder["answer"] = holder["all"]
            return
        box = QMessageBox(self)
        box.setWindowTitle(t("Name taken"))
        box.setText(tid("remote_name_taken", name=name))
        replace = box.addButton(t("Replace"), QMessageBox.AcceptRole)
        box.addButton(t("Skip"), QMessageBox.RejectRole)
        both = box.addButton(t("Keep both"), QMessageBox.ActionRole)
        box.exec()
        c = box.clickedButton()
        holder["answer"] = "replace" if c is replace else "both" if c is both else "skip"
        holder["all"] = holder["answer"]  # Used for the rest of this transfer

    def _resume_clash(self):
        """After a reconnection: the files this transfer finished are there, and are written again (replace) unless the answer was Skip."""
        keep = "skip" if self._last_policy == "skip" else "replace"
        return lambda name: keep

    def _clash_fn(self, replace: bool):
        if replace:
            self._last_policy = "replace"
            return lambda name: "replace"
        holder: dict = {}

        def ask(name: str) -> str:
            self._ask_clash.emit(name, holder)
            self._last_policy = holder.get("answer", "skip")
            return self._last_policy

        return ask

    def _do_download(self, remotes: list[str], folder: Path, job: Job, single: bool = False) -> str:
        items = [self.conn.tree_size(r) for r in remotes]
        total = sum(b for _n, b in items)
        done = [0]

        def prog(n: int) -> None:
            done[0] += n
            job.progress.emit(done[0], total)

        for r in remotes:
            arrived = self.conn.download_tree(r, folder, prog, job.cancel, self._resume_clash() if self._resume else None if single else self._clash_fn(False), self._resume)
            if self._in_private_window() and not job.cancel.is_set():
                self._scrub_arrived(arrived)
        return str(folder)

    def _local_size(self, p: Path) -> int:
        if p.is_file():
            return p.stat().st_size
        return sum(f.stat().st_size for f in p.rglob("*") if f.is_file())

    def _do_upload(self, locals_: list[str], folder: str, job: Job, replace: bool = False) -> str:
        total = sum(self._local_size(Path(p)) for p in locals_)
        done = [0]

        def prog(n: int) -> None:
            done[0] += n
            job.progress.emit(done[0], total)

        temp_copies = None
        if self._in_private_window():
            temp_copies = Path(tempfile.mkdtemp(prefix="rill-copy-"))
            locals_ = self._scrubbed_copies(locals_, temp_copies)
        try:
            for p in locals_:
                self.conn.upload_tree(p, folder, prog, job.cancel, self._resume_clash() if self._resume else self._clash_fn(replace), self._resume)
        finally:
            if temp_copies is not None:
                shutil.rmtree(temp_copies, ignore_errors=True)
        return folder

    def _in_private_window(self) -> bool:
        win = self.window()
        return bool(getattr(win, "private", False))

    def _scrub_arrived(self, path: Path) -> None:
        """A file that came from a server into a private window loses its metadata (the local copy only)."""
        from .. import scrub

        scrub.scrub_tree(path)

    def _scrubbed_copies(self, paths: list[str], temp: Path) -> list[str]:
        """What goes to a server from a private window: copies with the metadata out, in a temporary folder (the originals stay as they are)."""
        from .. import scrub

        out = []
        for k, p in enumerate(paths):
            dest = temp / str(k) / Path(p).name
            dest.parent.mkdir(parents=True)
            shutil.copytree(p, dest) if Path(p).is_dir() else shutil.copy2(p, dest)
            scrub.scrub_tree(dest)
            out.append(str(dest))
        return out

    def download(self, entries: list[Entry], folder: str, move: bool = False) -> None:
        """To a local folder; moved: the items are removed on the server once all of them have arrived."""
        remotes = [self._join(e.name) for e in entries]
        size = sum(e.size for e in entries)
        win = self.window()
        if getattr(win, "clipboard", None) is not None:  # the clipboard mark names the server the items come from (Settings > Remote: clipboard_source)
            win.clipboard.source = str(self.number)

        def work(j):
            r = self._do_download(remotes, Path(folder), j)
            if move:
                for p in remotes:
                    self.conn.remove(p)
            return r

        self._transfer_job(work, f"{t('Moving') if move else t('Downloading')} {self._what([e.name for e in entries])}", size,
                           lambda _r: (self.say(tid("remote_downloaded", n=count(len(remotes), "item"), folder=folder)),
                                       self.refresh() if move else None), direction="move" if move else "down")

    def upload(self, paths: list[str], folder: str | None = None, move: bool = False) -> None:
        """From local paths; moved: they are removed here once all of them have arrived."""
        folder = folder or self.path
        if not paths:
            return

        def work(j):
            r = self._do_upload(paths, folder, j)
            if move:
                from ..operations import remove_tree

                for p in paths:
                    remove_tree(p) if Path(p).is_dir() else Path(p).unlink()
            return r

        self._transfer_job(work, f"{t('Moving') if move else t('Uploading')} {self._what([Path(p).name for p in paths])}", 0,
                           lambda _r: (self.say(tid("remote_uploaded", n=count(len(paths), "item"), host=self.loc.host)), self.refresh()))

    def to_other_tab(self) -> None:
        entries = self._chosen()
        folder = self.other_folder()
        if entries and folder:
            self.download(entries, folder)
        elif entries:
            self.download_to()

    def download_to(self) -> None:
        entries = self._chosen()
        if not entries:
            return
        folder = QFileDialog.getExistingDirectory(self, t("Download"))
        if folder:
            self.download(entries, folder)

    def upload_files(self) -> None:
        files, _ = QFileDialog.getOpenFileNames(self, t("Upload"))
        if files:
            self.upload(files)

    def copy_chosen(self) -> None:
        """Copy: the items go on the system clipboard as a note of files on this server (format RillRemote), which a paste in another tab or a clipboard manager uses."""
        entries = self._chosen()
        if not entries:
            return
        win = self.window()
        marker = b""
        if getattr(win, "private", False):  # A copy in a private window is marked for a clipboard manager, as a copy of files is
            try:
                from .. import privacy

                marker = privacy.clipboard_marker(str(getattr(win, "_settings", {}).get("clipboard_private_mode", "off")))
            except ImportError:  # An edition without private windows has none to mark
                marker = b""
        QGuiApplication.clipboard().setMimeData(clip.mime_for(self, entries, marker))
        self.say(tid("remote_copied", n=count(len(entries), "item"), host=self.loc.host))

    def paste(self) -> None:
        mime = QGuiApplication.clipboard().mimeData()
        got = clip.paste_to_remote(mime, self)  # Files copied on a server (in this window or another): through this computer
        if got:
            if got == "gone":
                self.say(tid("remote_paste_gone", host=clip.parse(mime)["label"] or clip.parse(mime)["address"]))
            return
        urls = QGuiApplication.clipboard().mimeData().urls() if QGuiApplication.clipboard().mimeData() else []
        paths = [u.toLocalFile() for u in urls if u.isLocalFile()]
        if paths:
            self.upload(paths)

    # --- dropping files from a local tab or another program ---
    def _drag_enter(self, event) -> None:
        if event.mimeData().hasUrls() or event.mimeData().hasFormat(between.MIME):
            event.acceptProposedAction()

    def _start_drag(self, actions) -> None:
        names = [e.name for e in self._chosen()]
        if not names:
            return
        from PySide6.QtGui import QDrag

        drag = QDrag(self.tree)
        drag.setMimeData(between.mime_for(self, names))
        drag.exec(Qt.CopyAction | Qt.MoveAction, Qt.CopyAction)

    def _drop(self, event) -> None:
        """Local files, or items of another remote view. Shift moves, otherwise a copy."""
        move = bool(event.modifiers() & Qt.ShiftModifier)
        mime = event.mimeData()
        src = between.source_of(mime)
        if src is not None:
            event.acceptProposedAction()
            view, entries = src
            if view is not self:
                between.to_remote(view, entries, self, self.path, move)
            return
        paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        if paths:
            event.acceptProposedAction()
            self.upload(paths, move=move)

    # --- making, renaming, deleting ---
    def new_folder(self) -> None:
        name, ok = QInputDialog.getText(self, t("New folder"), t("Name"))
        name = name.strip().replace("/", "")
        if ok and name:
            job = self._run(lambda j: self.conn.mkdir(self._join(name)))
            job.done.connect(lambda _r: self.refresh())
            job.failed.connect(self._list_failed)

    def rename_chosen(self) -> None:
        chosen = self._chosen()
        if len(chosen) != 1:
            return
        old = chosen[0].name
        name, ok = QInputDialog.getText(self, t("Rename"), t("Name"), QLineEdit.Normal, old)
        name = name.strip().replace("/", "")
        if ok and name and name != old:
            job = self._run(lambda j: self.conn.rename(self._join(old), self._join(name)))
            job.done.connect(lambda _r: self.refresh())
            job.failed.connect(self._list_failed)

    def delete_chosen(self) -> None:
        chosen = self._chosen()
        if not chosen:
            return
        what = chosen[0].name if len(chosen) == 1 else count(len(chosen), "item")
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle(t("Delete"))
        box.setText(tid("remote_delete_asks", what=what, host=self.loc.host))
        yes = box.addButton(t("Delete"), QMessageBox.AcceptRole)
        box.addButton(t("Cancel"), QMessageBox.RejectRole)
        box.setDefaultButton(box.buttons()[-1])
        box.exec()
        if box.clickedButton() is not yes:
            return
        paths = [self._join(e.name) for e in chosen]

        def work(j):
            for p in paths:
                self.conn.remove(p)

        self._delete_mark(True)
        job = self._run(work)
        job.done.connect(lambda _r: (self._delete_mark(False), self.refresh()))
        job.failed.connect(lambda e: (self._delete_mark(False), self._list_failed(e)))

    def _delete_mark(self, on: bool) -> None:
        """A cross moves over the mark while a delete runs (when no transfer is using the mark)."""
        if self._transfer is not None or self._closed:
            return
        self.transfer_dir = "delete" if on else None
        if on:
            self._spin.start()
        else:
            self._spin.stop()
        self.tree.viewport().update()
        self.mark_changed.emit()

    def _menu(self, pos) -> None:
        m = QMenu(self)
        chosen = self._chosen()
        one = len(chosen) == 1
        if one and chosen[0].is_dir:
            m.addAction(t("Open"), lambda: self.load(self._join(chosen[0].name)))
        elif one:
            m.addAction(t("Open"), lambda: self.open_file(chosen[0]))
        if chosen:
            other = m.addAction(t("Copy to other tab"), self.to_other_tab)
            other.setEnabled(bool(self.other_folder()))
            m.addAction(t("Download") + "...	Ctrl+Shift+D", self.download_to)
            m.addAction(t("Rename"), self.rename_chosen).setEnabled(one)
            m.addAction(t("Delete"), self.delete_chosen)
            m.addSeparator()
        m.addAction(t("Upload") + "...	Ctrl+Shift+U", self.upload_files)
        if chosen:
            m.addAction(t("Copy") + "\tCtrl+C", self.copy_chosen)
        m.addAction(t("Paste"), self.paste)
        m.addAction(t("New folder"), self.new_folder)
        m.addSeparator()
        m.addAction(t("Copy address"), lambda: QGuiApplication.clipboard().setText(address.make(self.loc, self.path)))
        m.addAction(t("Refresh"), self.refresh)
        hid = m.addAction(t("Hidden item"), self._toggle_hidden)
        hid.setCheckable(True)
        hid.setChecked(self.show_hidden)
        m.exec(self.tree.viewport().mapToGlobal(pos))

    def _toggle_hidden(self) -> None:
        self.show_hidden = not self.show_hidden
        self._fill()

    # --- end ---
    def close_remote(self) -> None:
        """The tab is closing: cancel a transfer, let go of the connection, remove the temporary copies."""
        if self._closed:
            return
        self._closed = True
        self._spin.stop()
        self.cancel_transfer()
        for j in list(self._jobs):
            j.cancel.set()
            j.wait(3000)
        self.mgr.release(self.loc)
        shutil.rmtree(self._temp, ignore_errors=True)
