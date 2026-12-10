"""Asking for administrator rights in the window: the offer (naming exactly what runs and where, Cancel the default), the row with a shield badge and the word
administrator while it runs, and the note when it ends. The operation itself is in rill/elevate.py."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QThread, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPixmap, QPolygonF
from PySide6.QtWidgets import QHBoxLayout, QLabel, QWidget

from . import elevate
from .i18n import t
from .progress import ProgressView


def shield_pixmap(size: int = 18, color: str = "#d29a1d") -> QPixmap:
    """A small shield with a tick: the badge of work that runs with rights."""
    pm = QPixmap(size, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    p.setRenderHint(QPainter.Antialiasing)
    s = size / 18
    shield = QPolygonF([QPointF(9 * s, 1 * s), QPointF(16 * s, 3.5 * s), QPointF(15 * s, 10.5 * s), QPointF(9 * s, 17 * s), QPointF(3 * s, 10.5 * s), QPointF(2 * s, 3.5 * s)])
    p.setPen(Qt.NoPen)
    p.setBrush(QColor(color))
    p.drawPolygon(shield)
    pen = p.pen()
    pen.setColor(QColor("white"))
    pen.setWidthF(1.8 * s)
    pen.setCapStyle(Qt.RoundCap)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.drawPolyline(QPolygonF([QPointF(5.8 * s, 9 * s), QPointF(8.2 * s, 11.4 * s), QPointF(12.4 * s, 6.6 * s)]))
    p.end()
    return pm


class AdminTransfer:
    """What the status line asks of a row's `transfer`: the kind of operation (the mark over the clipboard) and counts."""

    move = False
    KINDS = {"delete": "delete", "move": "up"}

    def __init__(self, verb: str) -> None:
        self.kind = self.KINDS.get(verb, "down")
        self._done, self._total = 0, 1


class AdminRow(QWidget):
    """The status row of an operation that runs with rights: the shield, the word administrator and what runs. It runs until it ends (the prompt of the system is the way to stop it)."""

    def __init__(self, text: str, verb: str) -> None:
        super().__init__()
        self.transfer = AdminTransfer(verb)
        self._finished = False
        self.badge = QLabel()
        self.badge.setPixmap(shield_pixmap(18))
        self.word = QLabel(t("administrator"))
        self.word.setStyleSheet("font-weight: bold;")
        self.label = QLabel(text)
        self.label.setTextFormat(Qt.PlainText)
        self.label.setMinimumWidth(120)
        self.bar = ProgressView()
        lay = QHBoxLayout(self)
        lay.setContentsMargins(8, 0, 0, 0)
        lay.setSpacing(6)
        for w, stretch in ((self.badge, 0), (self.word, 0), (self.label, 0), (self.bar, 1)):
            lay.addWidget(w, stretch)

    def _icons(self, make) -> None:
        pass


class AdminJob(QThread):
    """Runs the helper with rights and waits for it."""

    done = Signal(int)

    def __init__(self, req: elevate.Request) -> None:
        super().__init__()
        self.req = req

    def run(self) -> None:
        self.done.emit(elevate.run_elevated(self.req))


def outcome(code: int) -> str:
    """The note when the operation ends."""
    if code == elevate.EXIT_OK:
        return "done"
    if code == elevate.EXIT_FAILED:
        return "failed"
    if code == elevate.EXIT_REFUSED:
        return "refused"
    return "not done: the prompt was dismissed"


def offer(view, req: elevate.Request, failure: str = "") -> bool:
    """After a failure for lack of rights: the question that names what runs (Cancel is the default), unless Settings say never. `view` is a file view.
    Returns whether a question was shown. `failure` is said when no rights are offered."""
    if view.setting("admin_rights", "ask") == "never":
        if failure:
            view.say(failure)
        return False
    if elevate.problem(req):
        view.say(failure or t("Administrator rights cannot be asked for this"))
        return False
    ok, why = elevate.available()
    if not ok:
        view.say(why)
        return False
    text = elevate.describe(req) + " as administrator"
    view.status.ask(text, lambda yes, _all: yes and start(view, req), ok="As administrator", cancel_default=True)
    return True


def start(view, req: elevate.Request) -> AdminJob:
    """Runs the operation with rights: a row with the shield while it runs, a note when it ends."""
    text = elevate.describe(req)
    row = view.status.add_row(AdminRow(text, req.verb))
    job = AdminJob(req)
    view._admin_jobs = getattr(view, "_admin_jobs", []) + [job]

    def ended(code: int) -> None:
        try:
            view.status.remove_transfer(row)
        except RuntimeError:
            pass
        view.say(f"{text} as administrator: {t(outcome(code))}")
        view._admin_jobs = [j for j in view._admin_jobs if j is not job]
        try:
            view._redraw_after_transfer()
        except (RuntimeError, AttributeError):
            pass

    job.done.connect(ended)
    job.start()
    return job
