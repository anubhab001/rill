"""The marks of an operation, one set wherever work moves: an arrow that travels (up: going out, down: coming in), an arrow with a small cross when the source is emptied (a move out), and a cross alone for a delete. Drawn over the clipboard button of the status line."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPen

KINDS = ("up", "down", "move", "delete")  # move: up with a cross


def _cross(p: QPainter, c: QPointF, r: float) -> None:
    p.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
    p.drawLine(QPointF(c.x() - r, c.y() + r), QPointF(c.x() + r, c.y() - r))


def draw(p: QPainter, rect: QRectF, kind: str, phase: float, color: QColor) -> None:
    """The operation `kind` inside `rect`; `phase` (0 to 1) is how far the arrow has travelled (it wraps round)."""
    if kind not in KINDS:
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    w, h = rect.width(), rect.height()
    pen = QPen(color, max(1.0, w / 12))
    pen.setCapStyle(pen.capStyle().RoundCap)
    p.setPen(pen)
    cx = rect.left() + w / 2
    if kind == "delete":
        _cross(p, QPointF(cx, rect.top() + h / 2), w * 0.22)
        p.restore()
        return
    up = kind in ("up", "move")
    top, bottom = rect.top() + h * 0.25, rect.top() + h * 0.8
    span = bottom - top
    ph = phase % 1.0
    y = (bottom - span * ph) if up else (top + span * ph)
    a = w * 0.12
    d = -1 if up else 1
    p.drawLine(QPointF(cx, y - d * a * 1.4), QPointF(cx, y + d * a * 1.4))
    p.drawLine(QPointF(cx, y + d * a * 1.4), QPointF(cx - a, y + d * a * 0.3))
    p.drawLine(QPointF(cx, y + d * a * 1.4), QPointF(cx + a, y + d * a * 0.3))
    if kind == "move":
        _cross(p, QPointF(rect.left() + w * 0.8, rect.top() + h * 0.82), w * 0.1)
    p.restore()
