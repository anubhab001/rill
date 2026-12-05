"""The marks of an operation, one set wherever work moves: an arrow up (going out) or down (coming in) over the clipboard, and a cross for a delete. Drawn over the clipboard button of the status line."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF
from PySide6.QtGui import QColor, QPainter, QPen

KINDS = ("up", "down", "delete")


def _cross(p: QPainter, c: QPointF, r: float) -> None:
    p.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
    p.drawLine(QPointF(c.x() - r, c.y() + r), QPointF(c.x() + r, c.y() - r))


def draw(p: QPainter, rect: QRectF, kind: str, phase: float, color: QColor, corner: bool = False) -> None:
    """The operation `kind` inside `rect`; `phase` (0 to 1) moves the arrow a little in its direction (it wraps round). With `corner`, the arrow sits in the lower right of the board, where its own lines leave room."""
    kind = "up" if kind == "move" else kind
    if kind not in KINDS:
        return
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    w, h = rect.width(), rect.height()
    pen = QPen(color, max(1.0, w / 10) if corner else max(1.0, w / 12))
    pen.setCapStyle(pen.capStyle().RoundCap)
    pen.setJoinStyle(pen.joinStyle().RoundJoin)
    p.setPen(pen)
    if kind == "delete":
        _cross(p, QPointF(rect.left() + w / 2, rect.top() + h / 2), w * 0.22)
        p.restore()
        return
    up = kind == "up"
    cx = rect.left() + w * (0.7 if corner else 0.5)
    cy = rect.top() + h * (0.62 if corner else 0.55)
    half = h * (0.2 if corner else 0.22)
    a = w * (0.13 if corner else 0.12)
    ph = phase % 1.0
    cy += (0.5 - ph) * h * 0.1 * (1 if up else -1)
    d = -1 if up else 1
    tip = cy + d * half
    p.drawLine(QPointF(cx, cy - d * half), QPointF(cx, tip))
    p.drawLine(QPointF(cx, tip), QPointF(cx - a, tip - d * a))
    p.drawLine(QPointF(cx, tip), QPointF(cx + a, tip - d * a))
    p.restore()
