"""The marks of an operation, one set wherever work moves: an arrow up (going out) or down (coming in) over the clipboard, and a cross for a delete. Drawn over the clipboard button of the status line."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QPainter, QPen

KINDS = ("up", "down", "delete", "trash", "erase")  # up: going out; down: coming in; delete: a cross (a delete on a server); trash: an arrow up into a closed bin (to the Recycle Bin); erase: into a bin with its lid open (for good)


def _cross(p: QPainter, c: QPointF, r: float) -> None:
    p.drawLine(QPointF(c.x() - r, c.y() - r), QPointF(c.x() + r, c.y() + r))
    p.drawLine(QPointF(c.x() - r, c.y() + r), QPointF(c.x() + r, c.y() - r))


def _bin(p: QPainter, rect: QRectF, open_lid: bool, phase: float, corner: bool, pen: QPen) -> None:
    """A small bin in the upper right of the board and an arrow rising into it; with its lid open for an erase."""
    from PySide6.QtCore import QPointF as _P
    from PySide6.QtGui import QPolygonF

    w, h = rect.width(), rect.height()
    cx = rect.left() + w * (0.72 if corner else 0.5)
    top = rect.top() + h * (0.36 if corner else 0.14)
    bw, bh = w * 0.34, h * 0.26
    thin = QPen(pen)
    thin.setWidthF(max(0.8, pen.widthF() * 0.75))
    p.setPen(thin)
    body = QPolygonF([_P(cx - bw / 2, top), _P(cx + bw / 2, top), _P(cx + bw * 0.38, top + bh), _P(cx - bw * 0.38, top + bh)])
    p.setBrush(pen.color())
    p.drawPolygon(body)
    p.setBrush(Qt.NoBrush)
    lid_y = top - h * 0.04
    if open_lid:  # the lid tilted up from its left hinge
        p.drawLine(_P(cx - bw / 2 - w * 0.02, lid_y), _P(cx + bw / 2 - w * 0.06, lid_y - h * 0.11))
    else:
        p.drawLine(_P(cx - bw / 2 - w * 0.03, lid_y), _P(cx + bw / 2 + w * 0.03, lid_y))
    p.setPen(pen)
    ph = phase % 1.0
    base = top + bh + h * 0.22 - (ph - 0.5) * h * 0.05
    tip = top + bh + h * 0.03
    a = w * (0.1 if corner else 0.09)
    p.drawLine(_P(cx, base), _P(cx, tip))
    p.drawLine(_P(cx, tip), _P(cx - a, tip + a))
    p.drawLine(_P(cx, tip), _P(cx + a, tip + a))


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
    if kind in ("trash", "erase"):
        _bin(p, rect, kind == "erase", phase, corner, pen)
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
