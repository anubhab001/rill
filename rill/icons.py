"""One icon set for the whole window: Every icon drawn the same way (a 24-pixel square, round-ended lines of one weight, no fill except where a shape needs it), in the theme's ink, so the toolbar, the status line and the tabs belong together. icon(name, ink) gives one; NAMES lists them."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QIcon,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QPolygonF,
)

WEIGHT = 1.7
# The arrow everywhere in the window (columns, address bar, Place, menus): "triangle" (filled) or "chevron" (a bent line). Set from Layout.
ARROW_SHAPE = "triangle"
ARROW_FILL = "theme"  # chevron_fill: theme, open, filled or outline
ARROW_SCALE = 1.0  # chevron_size
THEME_KEY = ""  # the theme the pictures are made for (it is in the name of a saved picture, so windows in two themes do not share one)


# A peacock feather's eye, from the outside in: golden green, bronze, turquoise, then the blue kidney with its dark core (the icons and the Peacock background share this drawing).
OCELLUS = ("#c2a93a", "#9a5b2a", "#19b3a5", "#1a3fae", "#0a1440")


def ocellus(p: QPainter, cx: float, cy: float, s: float, barbs: bool = False) -> None:
    """The feather's eye at (cx, cy), `s` its outer half-height; taller than wide, the inner rings lower (as on the feather); `barbs` adds the fine strands around it."""
    p.save()
    if barbs:
        p.setPen(QPen(QColor(96, 140, 52, 150), max(0.6, s * 0.035)))
        for k in range(36):
            a = math.pi * 2 * k / 36
            r0, r1 = s * 0.95, s * (1.55 + 0.25 * math.sin(k * 2.3))
            p.drawLine(QPointF(cx + r0 * 0.8 * math.cos(a), cy + r0 * math.sin(a)), QPointF(cx + r1 * 0.8 * math.cos(a), cy + r1 * math.sin(a)))
    p.setPen(Qt.NoPen)
    for (rx, ry, dy), col in zip(((0.78, 1.0, 0.0), (0.62, 0.8, 0.12), (0.5, 0.64, 0.2), (0.34, 0.44, 0.24)), OCELLUS):
        p.setBrush(QColor(col))
        p.drawEllipse(QPointF(cx, cy + dy * s), rx * s, ry * s)
    # The kidney: a dark core with a notch of turquoise at its foot.
    p.setBrush(QColor(OCELLUS[4]))
    p.drawEllipse(QPointF(cx, cy + 0.2 * s), 0.21 * s, 0.28 * s)
    p.setBrush(QColor(OCELLUS[2]))
    p.drawEllipse(QPointF(cx, cy + 0.6 * s), 0.11 * s, 0.1 * s)
    p.restore()


PEACOCK = {"home": "peahen", "bookmark": "crest", "sort": "beak", "group": "talon", "search": "eye", "clipboard": "nest",
           "snap left": "fan left", "snap right": "fan right", "snap back": "fan back"}


def _star(p: QPainter, cx: float, cy: float, r: float) -> None:
    pts = [QPointF(cx + (r if k % 2 == 0 else r * 0.45) * math.cos(-math.pi / 2 + k * math.pi / 5),
                   cy + (r if k % 2 == 0 else r * 0.45) * math.sin(-math.pi / 2 + k * math.pi / 5)) for k in range(10)]
    p.drawPolygon(QPolygonF(pts))


def _draw(name: str, p: QPainter, ink: QColor, accent: QColor) -> None:
    line = lambda x1, y1, x2, y2: p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
    if name == "back":
        line(15, 5, 8, 12); line(8, 12, 15, 19)
    elif name == "forward":
        line(9, 5, 16, 12); line(16, 12, 9, 19)
    elif name == "up":
        line(5, 15, 12, 8); line(12, 8, 19, 15)
    elif name == "down":
        line(5, 9, 12, 16); line(12, 16, 19, 9)
    elif name in ("replace", "skip"):
        # Coloured, as a travel sticker (not lines): Replace, a small suitcase flying onto a bigger one; Skip, one jumping clear over another and flying on, not landing.
        if name == "replace":
            _suitcase(p, QRectF(2.0, 3.0, 8.0, 6.0), "#3b8fd9")
            _trail(p, QPointF(10.5, 6.0), QPointF(17.5, 5.0), QPointF(16.5, 11.0), arrow=True)
            _suitcase(p, QRectF(10.0, 13.0, 12.0, 8.5), "#e07b28")
        else:
            _suitcase(p, QRectF(7.0, 14.0, 9.0, 7.0), "#e07b28")
            _trail(p, QPointF(1.5, 18.0), QPointF(11.5, 1.0), QPointF(19.0, 9.5), arrow=False)
            _suitcase(p, QRectF(16.0, 6.0, 7.0, 5.0), "#3b8fd9")
    elif name == "newer":
        # Keep newer: A clock.
        p.drawEllipse(QPointF(12, 12), 8.5, 8.5)
        line(12, 12, 12, 6.5); line(12, 12, 16, 14)
    elif name == "skip":
        # Skip: An arrow hopping over a box.
        p.drawRoundedRect(QRectF(8.5, 14, 7, 6.5), 1.2, 1.2)
        path = QPainterPath(QPointF(3, 17))
        path.quadTo(QPointF(12, 2), QPointF(20.5, 15.5))
        p.drawPath(path)
        line(20.5, 15.5, 18.0, 15.0); line(20.5, 15.5, 21.0, 13.0)
    elif name == "all":
        # For all: Three suitcases stacked, each a little behind the last.
        for k, (x, y) in enumerate(((9, 4), (6, 8.5), (3, 13))):
            p.save()
            p.setOpacity(0.45 + 0.275 * k)
            p.drawRoundedRect(QRectF(x, y, 12, 7.5), 1.5, 1.5)
            p.restore()
    elif name.startswith("snap "):
        # Snap: A screen, the half the window goes to next filled (Back: a smaller window in the middle). Filled with the pen's own brush, so a theme's look (gradient, glow) covers it as it does the lines.
        step = name.split(" ", 1)[1]
        p.drawRoundedRect(QRectF(2.5, 5, 19, 14), 2.5, 2.5)
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(_pen_brush(p))
        if step == "back":
            p.setOpacity(0.55)
            p.drawRoundedRect(QRectF(7, 8.5, 10, 7), 1.5, 1.5)
        else:
            p.drawRoundedRect(QRectF(5 if step == "left" else 12.5, 7.5, 6.5, 9), 1.5, 1.5)
        p.restore()
    elif name.startswith("fan "):
        # Peacock's Snap: The tail spread as a fan, split down the middle;
        # the half the window goes to next has its eyes full, the other faint.
        import math

        step = name.split(" ", 1)[1]
        base = QPointF(12, 21)
        brush = _pen_brush(p)
        for k in range(9):
            ang = math.radians(180 - 22.5 * k)
            side = "left" if k < 4 else ("right" if k > 4 else "mid")
            lit = step != "back" and side == step
            tip = QPointF(base.x() + 9.5 * math.cos(ang), base.y() - 15 * math.sin(ang))
            p.save()
            p.setOpacity(1.0 if lit else 0.4)
            p.setPen(QPen(brush, 1.1, Qt.SolidLine, Qt.RoundCap))
            p.drawLine(base, tip)
            if side != "mid":
                p.setPen(Qt.NoPen)
                p.setBrush(brush)
                p.drawEllipse(tip, 2.1, 2.1)
            p.restore()
    elif name == "home":
        p.drawPolyline(QPolygonF([QPointF(4, 12), QPointF(12, 4.5), QPointF(20, 12)]))
        p.drawPolyline(QPolygonF([QPointF(6.5, 10.5), QPointF(6.5, 19.5), QPointF(17.5, 19.5), QPointF(17.5, 10.5)]))
        p.drawRect(QRectF(10.5, 14, 3, 5.5))
    elif name == "bookmark":
        # A ribbon bookmark, the notch at its foot: drawn in lines like every other toolbar icon (not filled).
        p.setBrush(Qt.NoBrush)
        p.drawPolygon(QPolygonF([QPointF(7, 3.5), QPointF(17, 3.5), QPointF(17, 20.5), QPointF(12, 16), QPointF(7, 20.5)]))
    elif name == "sort":
        for k, length in enumerate((11, 8, 5)):
            line(4, 7 + k * 5, 4 + length, 7 + k * 5)
        line(18.5, 5, 18.5, 19); line(15.5, 16, 18.5, 19.5); line(21.5, 16, 18.5, 19.5)
    elif name == "group":
        for y in (4, 13.5):
            p.drawRoundedRect(QRectF(4, y, 16, 7), 2, 2)
            line(8, y + 3.5, 16, y + 3.5)
    elif name == "size":
        p.drawRoundedRect(QRectF(3.5, 13, 6, 6), 1, 1)
        p.drawRoundedRect(QRectF(11.5, 5, 9, 14), 1.5, 1.5)
    elif name == "details":
        for y in (5, 13.5):
            p.drawRoundedRect(QRectF(4, y, 4, 4), 1, 1)
            line(11, y + 0.5, 20, y + 0.5); line(11, y + 4.5, 17, y + 4.5)
    elif name == "search":
        p.drawEllipse(QRectF(4.5, 4.5, 10.5, 10.5)); line(14, 14, 19.5, 19.5)
    elif name == "menu":
        for y in (7, 12, 17):
            line(5, y, 19, y)
    elif name == "new tab":
        path = QPainterPath()
        path.moveTo(3, 19); path.lineTo(3, 9); path.quadTo(3, 6, 6, 6); path.lineTo(13, 6); path.quadTo(16, 6, 16, 9); path.lineTo(16, 12)
        p.drawPath(path); line(3, 19, 12, 19)
        line(18, 13, 18, 21); line(14, 17, 22, 17)
    elif name.startswith("eye"):
        # An eye with lids, tilted a little, its iris a peacock feather's eye (Search in the Peacock theme); "eye:0.4" is two-fifths open (a blink).
        o = float(name.split(":")[1]) if ":" in name else 1.0
        pen = p.pen()
        p.save()
        p.translate(12, 12)
        p.rotate(-12)
        h = 7.5 * max(o, 0.04)
        lid = QPainterPath()
        lid.moveTo(-10.5, 0)
        lid.quadTo(0, -h * 1.45, 10.5, 0)
        lid.quadTo(0, 7.5 * 1.45, -10.5, 0)
        p.setClipPath(lid)
        ocellus(p, 0, -1.5, 7.2)
        p.setClipping(False)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
        p.drawPath(lid)
        # The upper lid heavier, with three lashes.
        upper = QPainterPath()
        upper.moveTo(-10.5, 0)
        upper.quadTo(0, -h * 1.45, 10.5, 0)
        p.setPen(QPen(pen.brush(), WEIGHT * 1.5, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawPath(upper)
        p.setPen(QPen(pen.brush(), WEIGHT * 0.8, Qt.SolidLine, Qt.RoundCap))
        top = -h * 0.72
        for x, dx in ((-5, -1.6), (0, 0), (5, 1.6)):
            p.drawLine(QPointF(x, top + (abs(x) * 0.05)), QPointF(x + dx, top - 2.6))
        p.restore()
        p.setPen(pen)
    elif name == "nest":
        # A nest of woven twigs holding two eggs (Home in the Peacock theme).
        pen = p.pen()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#f3ead6"))
        p.drawEllipse(QPointF(9.3, 10.8), 3.4, 4.2)
        p.setBrush(QColor("#d9e8e0"))
        p.drawEllipse(QPointF(14.6, 11.2), 3.2, 4.0)
        bowl = QPainterPath()
        bowl.moveTo(2.5, 12.5)
        bowl.quadTo(12, 11, 21.5, 12.5)
        bowl.quadTo(19.5, 21.5, 12, 21.5)
        bowl.quadTo(4.5, 21.5, 2.5, 12.5)
        p.setBrush(QColor("#8a5a2b"))
        p.drawPath(bowl)
        p.setPen(QPen(QColor("#c89a5c"), 1.1, Qt.SolidLine, Qt.RoundCap))
        for x1, y1, x2, y2 in ((3.5, 14, 13, 19.5), (7, 13, 19, 18.5), (11, 12.6, 20.5, 15), (4, 17, 12, 13), (9, 20.5, 20, 13.5), (2, 12.2, 9, 12.6), (15, 12.4, 22.5, 12.0)):
            p.drawLine(QPointF(x1, y1), QPointF(x2, y2))
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
    elif name == "peahen":
        # A peahen (Home in the Peacock theme): brown body, the metallic green neck, a small crest of three plumes.
        pen = p.pen()
        p.setPen(Qt.NoPen)
        body = QPainterPath()
        body.moveTo(4, 20.5)
        body.quadTo(5, 13, 12, 13.5)
        body.quadTo(19.5, 14, 21, 20.5)
        body.closeSubpath()
        p.setBrush(QColor("#8a6a48"))
        p.drawPath(body)
        neck = QPainterPath()
        neck.moveTo(9.5, 14.5)
        neck.quadTo(8.5, 10, 10.5, 7.5)
        neck.lineTo(13.5, 8)
        neck.quadTo(12.5, 11, 14, 14.5)
        neck.closeSubpath()
        p.setBrush(QColor("#2f8f6a"))
        p.drawPath(neck)
        p.setBrush(QColor("#7a5a3a"))
        p.drawEllipse(QPointF(12, 6.8), 2.6, 2.3)
        p.setBrush(QColor("#d9c7a0"))
        p.drawPolygon(QPolygonF([QPointF(14.3, 6.4), QPointF(17.2, 7.2), QPointF(14.3, 7.9)]))
        p.setBrush(QColor("#0b1b2e"))
        p.drawEllipse(QPointF(12.8, 6.4), 0.6, 0.6)
        p.setPen(QPen(QColor("#5a4a30"), 0.7))
        for dx in (-1.6, 0, 1.6):
            p.drawLine(QPointF(11.6, 4.8), QPointF(11.6 + dx, 2.0))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#2f8f6a"))
        for dx in (-1.6, 0, 1.6):
            p.drawEllipse(QPointF(11.6 + dx, 1.8), 0.75, 0.75)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
    elif name == "crest":
        # A peacock's crest (Bookmark in the Peacock theme): Five thin stalks fanning up, each with a small blue-green fan at its tip.
        pen = p.pen()
        tips = ((5.5, 6.5), (8.5, 4.2), (12, 3.4), (15.5, 4.2), (18.5, 6.5))
        p.setPen(QPen(ink, 1.0, Qt.SolidLine, Qt.RoundCap))
        for x, y in tips:
            p.drawLine(QPointF(12, 21), QPointF(x, y + 1.6))
        p.setPen(Qt.NoPen)
        for x, y in tips:
            p.setBrush(QColor(20, 120, 140))
            p.drawEllipse(QPointF(x, y), 1.7, 2.0)
            p.setBrush(QColor(40, 170, 90))
            p.drawEllipse(QPointF(x, y + 0.3), 0.8, 1.0)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
    elif name == "palace":
        # A palace (Bookmark in the Marble theme), in lines: A dome with its finial, a pediment, four columns, two steps.
        from PySide6.QtCore import QRectF as _R

        p.drawArc(_R(8, 5, 8, 7), 0, 180 * 16)
        line(12, 5, 12, 3)
        line(5, 12.5, 19, 12.5); line(5, 12.5, 12, 9.5); line(19, 12.5, 12, 9.5)
        for x in (7, 10.3, 13.7, 17):
            line(x, 13.5, x, 18.5)
        line(4.5, 19, 19.5, 19); line(3.5, 21, 20.5, 21)
    elif name == "feather":
        # A peacock feather (Bookmark in the Peacock theme): the shaft, barbs along it, the eye at its tip.
        pen = p.pen()
        p.setPen(QPen(QColor("#d9c98a"), 1.1, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(QPointF(5, 21.5), QPointF(15.5, 9))
        p.setPen(QPen(QColor(110, 160, 60), 0.8, Qt.SolidLine, Qt.RoundCap))
        for t in (0.25, 0.4, 0.55, 0.7):
            x, y = 5 + 10.5 * t, 21.5 - 12.5 * t
            p.drawLine(QPointF(x, y), QPointF(x - 3.2, y - 2.0))
            p.drawLine(QPointF(x, y), QPointF(x + 2.0, y + 3.0))
        p.save()
        p.translate(16, 8)
        p.rotate(40)
        ocellus(p, 0, 0, 6.2)
        p.restore()
        p.setPen(pen)
    elif name.startswith("beak"):
        # A peacock's head with its beak, which opens to pick things up (Sorting in the Peacock theme); "beak:1" wide open.
        o = float(name.split(":")[1]) if ":" in name else 0.15
        pen = p.pen()
        gap = 0.4 + 3.2 * o
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#d9b44a"))
        p.drawPolygon(QPolygonF([QPointF(12, 10.6), QPointF(21.5, 12 - gap), QPointF(12, 12.6)]))
        p.setBrush(QColor("#b08d2c"))
        p.drawPolygon(QPolygonF([QPointF(12, 12.9), QPointF(20.5, 13.2 + gap), QPointF(12, 14.6)]))
        p.setPen(QPen(QColor("#d8ecff"), 0.8))
        p.setBrush(QColor("#2f80e0"))
        p.drawEllipse(QPointF(8.5, 12.5), 5.2, 5.6)
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#ffffff"))
        p.drawEllipse(QPointF(9.8, 11.2), 1.6, 1.1)
        p.setBrush(QColor("#0a1440"))
        p.drawEllipse(QPointF(10.2, 11.3), 0.75, 0.75)
        p.setPen(QPen(QColor("#1a6fc4"), 0.7))
        for dx in (-2.0, 0, 2.0):
            p.drawLine(QPointF(8, 7.2), QPointF(8 + dx, 3.4))
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#19b3a5"))
        for dx in (-2.0, 0, 2.0):
            p.drawEllipse(QPointF(8 + dx, 3.1), 0.9, 0.9)
        p.setBrush(Qt.NoBrush)
        # What it sorts: three bars, longest first, under the beak.
        p.setPen(QPen(QColor("#d9b44a"), 1.6, Qt.SolidLine, Qt.RoundCap))
        for k, length in enumerate((8.0, 5.5, 3.0)):
            y = 16.5 + k * 2.6
            p.drawLine(QPointF(13.5, y), QPointF(13.5 + length, y))
        p.setPen(pen)
    elif name == "talon":
        # A bird's foot holding a cluster of three (Grouping in the Peacock theme).
        line(9, 7, 9, 14)
        for x2 in (3.5, 9, 14.5):
            line(9, 14, x2, 20.5)
        line(9, 10.5, 12.5, 7.5)
        pen = p.pen()
        p.setPen(Qt.NoPen)
        p.setBrush(QColor("#19b3a5"))
        for x, y in ((17.0, 6.0), (20.2, 8.4), (16.6, 9.8)):
            p.drawEllipse(QPointF(x, y), 1.9, 1.9)
        p.setBrush(Qt.NoBrush)
        p.setPen(pen)
    elif name == "sun":
        pen = p.pen()
        p.setPen(QPen(accent.darker(120), WEIGHT, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.drawEllipse(QRectF(8, 8, 8, 8))
        for k in range(8):
            a = k * math.pi / 4
            line(12 + 6.3 * math.cos(a), 12 + 6.3 * math.sin(a), 12 + 9.5 * math.cos(a), 12 + 9.5 * math.sin(a))
        p.setPen(pen)
    elif name == "new window":
        p.drawRoundedRect(QRectF(8, 4, 12, 10), 2, 2); line(8, 7, 20, 7)
        p.drawRoundedRect(QRectF(4, 10, 12, 10), 2, 2); line(4, 13, 16, 13)
    elif name == "clipboard":
        p.drawRoundedRect(QRectF(5, 5, 14, 16), 2, 2)
        p.drawRoundedRect(QRectF(9, 3, 6, 4), 1.5, 1.5)
        line(8.5, 11, 15.5, 11); line(8.5, 14.5, 15.5, 14.5); line(8.5, 18, 12.5, 18)
    elif name == "detach":
        p.drawRoundedRect(QRectF(4, 8, 12, 12), 2, 2)
        line(11, 4, 20, 4); line(20, 4, 20, 13); line(12, 12, 20, 4)
    elif name == "terminal":
        # A console: its frame, a prompt and a cursor.
        p.drawRoundedRect(QRectF(3.5, 5, 17, 14), 2.5, 2.5)
        p.drawPolyline(QPolygonF([QPointF(7, 9.5), QPointF(10, 12), QPointF(7, 14.5)]))
        line(12, 15, 16.5, 15)
    elif name == "crumb":
        # Between the address bar's folders: always a plain angle (a separator, not an opener, whatever chevron the theme draws).
        # A heavier stroke: Drawn small, a thin one all but vanished.
        pen = p.pen()
        pen.setWidthF(pen.widthF() * 1.6)
        p.setPen(pen)
        p.drawPolyline(QPolygonF([QPointF(9.5, 6), QPointF(15, 12), QPointF(9.5, 18)]))
    elif name in ("arrow right", "arrow down"):
        pts = [QPointF(9, 6), QPointF(15.5, 12), QPointF(9, 18)] if name == "arrow right" else [QPointF(6, 9), QPointF(12, 15.5), QPointF(18, 9)]
        opened = name == "arrow down"
        if ARROW_SCALE != 1.0:
            mid = QPointF(12, 12)
            pts = [mid + (q - mid) * min(1.5, ARROW_SCALE) for q in pts]
        solid = {"filled": True, "outline": False, "open": opened, "theme": (opened if ARROW_SHAPE == "dot" else True)}.get(ARROW_FILL, True)
        if ARROW_SHAPE == "triangle":
            p.setBrush(ink if solid else Qt.NoBrush)
            p.drawPolygon(QPolygonF(pts))
            p.setBrush(Qt.NoBrush)
        elif ARROW_SHAPE == "double":
            p.drawPolyline(QPolygonF(pts))
            shift = QPointF(-4, 0) if not opened else QPointF(0, -4)
            p.drawPolyline(QPolygonF([q + shift for q in pts]))
        elif ARROW_SHAPE == "plus":
            p.drawRoundedRect(QRectF(6, 6, 12, 12), 2, 2)
            line(9, 12, 15, 12)
            if not opened:
                line(12, 9, 12, 15)
        elif ARROW_SHAPE == "rounded":
            p.setPen(QPen(ink, 2.6 if solid else 1.6, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.setBrush(ink if solid else Qt.NoBrush)
            c = QPointF(12, 12)
            p.drawPolygon(QPolygonF([c + (q - c) * 0.82 for q in pts]))
            p.setBrush(Qt.NoBrush)
        elif ARROW_SHAPE == "leaf":
            tip, a, b = pts[1], pts[0], pts[2]
            back = (a + b) / 2
            path = QPainterPath(back)
            path.quadTo(a, tip)
            path.quadTo(b, back)
            p.setBrush(ink if solid else Qt.NoBrush)
            p.drawPath(path)
            p.setBrush(Qt.NoBrush)
        elif ARROW_SHAPE == "arrow":
            tip, a, b = pts[1], pts[0], pts[2]
            back = (a + b) / 2
            line(back.x() - (tip.x() - back.x()) * 0.35, back.y() - (tip.y() - back.y()) * 0.35, tip.x(), tip.y())
            p.drawPolyline(QPolygonF([(a + tip) / 2, tip, (b + tip) / 2]))
        elif ARROW_SHAPE == "dot":
            p.setBrush(ink if solid else Qt.NoBrush)  # open: a filled disc; closed: a ring only
            p.drawEllipse(QPointF(12, 12), 3.6 * min(1.5, ARROW_SCALE), 3.6 * min(1.5, ARROW_SCALE))
            p.setBrush(Qt.NoBrush)
        else:
            p.drawPolyline(QPolygonF(pts))
    elif name == "close hover":
        # A faint circle in the theme's own ink behind the cross (a red disc clashed with soft themes such as Panda).
        soft = QColor(ink)
        soft.setAlpha(46)
        p.setPen(Qt.NoPen)
        p.setBrush(soft)
        p.drawEllipse(QRectF(3, 3, 18, 18))
        p.setPen(QPen(ink, WEIGHT * 1.1, Qt.SolidLine, Qt.RoundCap))
        line(8.5, 8.5, 15.5, 15.5); line(15.5, 8.5, 8.5, 15.5)
    elif name == "close":
        line(7, 7, 17, 17); line(17, 7, 7, 17)
    elif name == "tab close":
        # A tab's close button at rest: A small, fine cross, quiet.
        p.save()
        p.setOpacity(0.6)
        p.setPen(QPen(p.pen().brush(), WEIGHT * 0.8, Qt.SolidLine, Qt.RoundCap))
        line(8.5, 8.5, 15.5, 15.5); line(15.5, 8.5, 8.5, 15.5)
        p.restore()
    elif name == "tab close hover":
        # Under the pointer: A round chip in the theme's mark, the cross cut out of it (the tab shows through).
        p.save()
        p.setPen(Qt.NoPen)
        p.setBrush(ink)
        p.drawEllipse(QRectF(3.5, 3.5, 17, 17))
        p.setCompositionMode(QPainter.CompositionMode_Clear)
        p.setPen(QPen(QColor(0, 0, 0), WEIGHT * 1.05, Qt.SolidLine, Qt.RoundCap))
        line(8.8, 8.8, 15.2, 15.2); line(15.2, 8.8, 8.8, 15.2)
        p.restore()
    elif name == "pause":
        line(9, 6, 9, 18); line(15, 6, 15, 18)
    elif name == "resume":
        p.drawPolygon(QPolygonF([QPointF(8, 5.5), QPointF(18.5, 12), QPointF(8, 18.5)]))
    elif name == "check":
        line(5, 12.5, 10, 17.5); line(10, 17.5, 19, 7)
    elif name in ("radio on", "radio off"):
        # One of several: a ring, with a dot when chosen.
        p.drawEllipse(QPointF(12, 12), 7, 7)
        if name == "radio on":
            pen = p.pen()
            p.setPen(Qt.NoPen)
            p.setBrush(pen.brush())
            p.drawEllipse(QPointF(12, 12), 3.6, 3.6)
            p.setBrush(Qt.NoBrush)
            p.setPen(pen)
    elif name == "refresh":
        p.drawArc(QRectF(5, 5, 14, 14), 40 * 16, 290 * 16)
        line(17, 3.5, 17.5, 8.5); line(17.5, 8.5, 12.5, 8)
    elif name == "hush":
        # Not asking again: A speech bubble struck through, a small cross beside it (Close, quietly).
        p.drawRoundedRect(QRectF(3.5, 4, 13, 9), 3, 3)
        p.drawPolyline(QPolygonF([QPointF(7, 13), QPointF(6, 16.5), QPointF(10, 13)]))
        line(3, 15.5, 17, 3.5)
        line(15.5, 15.5, 20.5, 20.5); line(20.5, 15.5, 15.5, 20.5)
    elif name == "revert":
        # Refresh turned the other way (mirrored), with a small dot at its centre: Back as it was, never mistaken for Refresh.
        p.drawArc(QRectF(5, 5, 14, 14), 140 * 16, -290 * 16)
        line(7, 3.5, 6.5, 8.5); line(6.5, 8.5, 11.5, 8)
        p.save()
        p.setBrush(p.pen().brush())
        p.drawEllipse(QPointF(12, 12), 1.3, 1.3)
        p.restore()
    elif name == "box out":
        # From: An open box, an arrow leaving it upwards.
        p.drawPolyline(QPolygonF([QPointF(4, 12), QPointF(4, 20), QPointF(20, 20), QPointF(20, 12)]))
        line(12, 16, 12, 4); line(8, 8, 12, 4); line(16, 8, 12, 4)
    elif name == "box in":
        # To: An open box, an arrow going down into it.
        p.drawPolyline(QPolygonF([QPointF(4, 12), QPointF(4, 20), QPointF(20, 20), QPointF(20, 12)]))
        line(12, 3, 12, 16); line(8, 12, 12, 16); line(16, 12, 12, 16)
    elif name == "speed":
        # A speedometer: The dial's arc, its marks, and the needle.
        p.drawArc(QRectF(3, 5, 18, 18), 0, 180 * 16)
        for ang in (30, 90, 150):
            import math as _m

            r = _m.radians(ang)
            line(12 + 9 * _m.cos(r), 14 - 9 * _m.sin(r), 12 + 7 * _m.cos(r), 14 - 7 * _m.sin(r))
        line(12, 14, 17, 8.5)
        p.save()
        p.setBrush(p.pen().brush())
        p.drawEllipse(QPointF(12, 14), 1.4, 1.4)
        p.restore()
    elif name == "history":
        line(7, 10, 12, 15); line(12, 15, 17, 10)
    elif name == "delete":
        line(5, 7, 19, 7); line(10, 7, 10.5, 4.5); line(10.5, 4.5, 13.5, 4.5); line(13.5, 4.5, 14, 7)
        p.drawPolyline(QPolygonF([QPointF(6.5, 7), QPointF(7.5, 20), QPointF(16.5, 20), QPointF(17.5, 7)]))
        line(10.5, 10.5, 10.5, 16.5); line(13.5, 10.5, 13.5, 16.5)
    elif name == "delete forever":
        # The bin with a cross: gone for good, not to the recycle bin.
        line(5, 7, 19, 7); line(10, 7, 10.5, 4.5); line(10.5, 4.5, 13.5, 4.5); line(13.5, 4.5, 14, 7)
        p.drawPolyline(QPolygonF([QPointF(6.5, 7), QPointF(7.5, 20), QPointF(16.5, 20), QPointF(17.5, 7)]))
        line(9.5, 10.5, 14.5, 16.5); line(14.5, 10.5, 9.5, 16.5)
    elif name == "copy":
        p.drawRoundedRect(QRectF(8, 8, 11, 12), 2, 2)
        p.drawPolyline(QPolygonF([QPointF(5, 16), QPointF(5, 5), QPointF(14, 5)]))
    elif name == "cut":
        p.drawEllipse(QRectF(4, 14, 6, 6)); p.drawEllipse(QRectF(14, 14, 6, 6))
        line(9, 15, 16, 4); line(15, 15, 8, 4)
    elif name == "paste":
        p.drawRoundedRect(QRectF(4, 5, 12, 15), 2, 2); p.drawRoundedRect(QRectF(7.5, 3, 5, 4), 1, 1)
        p.drawRoundedRect(QRectF(11, 11, 9, 10), 1.5, 1.5)
    elif name == "move":
        line(4, 12, 19, 12); line(15, 8, 19.5, 12); line(15, 16, 19.5, 12)
    elif name == "rename":
        p.drawRoundedRect(QRectF(3.5, 8, 17, 8), 2, 2); line(14, 5, 14, 19); line(12, 5, 16, 5); line(12, 19, 16, 19)
    elif name == "folder":
        path = QPainterPath()
        path.moveTo(3.5, 7); path.lineTo(9, 7); path.lineTo(11, 9); path.lineTo(20.5, 9); path.lineTo(20.5, 19); path.lineTo(3.5, 19); path.closeSubpath()
        p.drawPath(path)
    elif name == "undo":
        p.drawArc(QRectF(6, 7, 13, 12), 0, 180 * 16); line(6, 13, 3.5, 10); line(6, 13, 8.5, 10.5)
    elif name == "redo":
        p.drawArc(QRectF(5, 7, 13, 12), 0, 180 * 16); line(18, 13, 20.5, 10); line(18, 13, 15.5, 10.5)
    else:
        p.drawEllipse(QRectF(6, 6, 12, 12))


NAMES = ("terminal", "sun", "back", "forward", "up", "down", "home", "bookmark", "sort", "group", "size", "details", "search", "menu",
         "new tab", "new window", "clipboard", "detach", "close", "refresh", "history", "delete", "copy", "cut",
         "paste", "move", "rename", "folder", "undo", "redo")


def _suitcase(p: QPainter, r: QRectF, body: str) -> None:
    """A filled suitcase: Its body, two straps, a handle on top."""
    from PySide6.QtGui import QColor

    p.save()
    base = QColor(body)
    p.setPen(QPen(base.darker(160), 0.9))
    p.setBrush(base)
    p.drawRoundedRect(r, 1.4, 1.4)
    p.setPen(QPen(base.darker(140), max(0.9, r.width() / 9)))
    for k in (0.3, 0.7):
        x = r.left() + r.width() * k
        p.drawLine(QPointF(x, r.top() + 0.6), QPointF(x, r.bottom() - 0.6))
    p.setPen(QPen(QColor("#4a3a30"), 1.1))
    p.setBrush(Qt.NoBrush)
    w = r.width() * 0.36
    cx = r.center().x()
    p.drawPolyline(QPolygonF([QPointF(cx - w / 2, r.top()), QPointF(cx - w / 2, r.top() - 1.6),
                              QPointF(cx + w / 2, r.top() - 1.6), QPointF(cx + w / 2, r.top())]))
    p.restore()


def _trail(p: QPainter, start: QPointF, bend: QPointF, end: QPointF, *, arrow: bool) -> None:
    """The path a suitcase flies: dashed; an arrowhead where it lands."""
    from PySide6.QtGui import QColor

    p.save()
    pen = QPen(QColor("#6b7a8c"), 1.2, Qt.DashLine, Qt.RoundCap)
    pen.setDashPattern([2.2, 1.6])
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    path = QPainterPath(start)
    path.quadTo(bend, end)
    p.drawPath(path)
    if arrow:
        p.setPen(QPen(QColor("#6b7a8c"), 1.3, Qt.SolidLine, Qt.RoundCap))
        p.drawLine(end, end + QPointF(-1.9, -1.7))
        p.drawLine(end, end + QPointF(1.6, -1.8))
    p.restore()


def _pen_brush(p: QPainter):
    """The brush the pen draws with (the ink, or a theme's gradient)."""
    return p.pen().brush()


# The bookmark mark of the theme in use beside a bookmarked item: "ribbon", or the toolbar's own picture ("crest" for Peacock, "palace" for Marble).
BOOKMARK_MARK = "ribbon"
THEME_BOOKMARK = {"Peacock": "crest", "Marble": "palace"}


def ribbon_outline(p, rect, ink) -> None:
    """The bookmark mark beside a bookmarked item: The toolbar's ribbon in outline (a badge is a filled shape, so the two read apart); Peacock's crest, Marble's palace."""
    from PySide6.QtCore import QPointF as _P

    if BOOKMARK_MARK != "ribbon":
        p.save()
        p.setRenderHint(p.RenderHint.Antialiasing)
        p.translate(rect.x(), rect.y())
        p.scale(rect.height() / 24, rect.height() / 24)
        p.setPen(QPen(ink, 1.3, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        _draw(BOOKMARK_MARK, p, ink, ink)
        p.restore()
        return

    p.save()
    p.setRenderHint(p.RenderHint.Antialiasing)
    pen = QPen(ink, 1.3)
    pen.setJoinStyle(Qt.RoundJoin)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    k = rect.height() / 24
    x0, y0 = rect.x(), rect.y()
    p.drawPolygon(QPolygonF([_P(x0 + 7 * k, y0 + 3 * k), _P(x0 + 17 * k, y0 + 3 * k), _P(x0 + 17 * k, y0 + 21 * k), _P(x0 + 12 * k, y0 + 16.5 * k), _P(x0 + 7 * k, y0 + 21 * k)]))
    p.restore()


def icon(name: str, ink: QColor, accent: QColor | None = None, size: int = 24, look: str = "plain") -> QIcon:
    """The icon `name` in the given ink (and accent, for the bookmark star),
    with a theme's look: plain; glow (Neon); engraved (Marble);
    gloss (Glass, Iceberg); pixel (Retro); iridescent (Peacock)."""
    accent = accent or QColor("#e0a020")
    if look == "iridescent":
        name = PEACOCK.get(name, name)
    elif look == "engraved" and name == "bookmark":
        name = "palace"  # Marble's bookmark

    def layer(pen_brush, shift=(0.0, 0.0), width=WEIGHT, s=size):
        pix = QPixmap(s, s)
        pix.fill(Qt.transparent)
        p = QPainter(pix)
        p.setRenderHint(QPainter.Antialiasing, look != "pixel")
        p.scale(s / 24, s / 24)
        p.translate(*shift)
        p.setPen(QPen(pen_brush, width, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
        p.setBrush(Qt.NoBrush)
        _draw(name, p, ink, accent)
        p.end()
        return pix

    if look == "pixel":
        small = layer(ink, s=12, width=WEIGHT * 1.3)
        return QIcon(small.scaled(size, size, Qt.IgnoreAspectRatio, Qt.FastTransformation))
    out = QPixmap(size, size)
    out.fill(Qt.transparent)
    p = QPainter(out)
    if look == "glow":
        halo = QColor(accent)
        halo.setAlpha(90)
        p.drawPixmap(0, 0, layer(halo, width=WEIGHT * 3.2))
        p.drawPixmap(0, 0, layer(ink))
    elif look == "engraved":
        light, dark = QColor(255, 255, 255, 150), QColor(0, 0, 0, 120)
        p.drawPixmap(0, 0, layer(light, (0.7, 0.7)))
        p.drawPixmap(0, 0, layer(dark, (-0.5, -0.5)))
        p.drawPixmap(0, 0, layer(ink))
    elif look == "iridescent":
        from PySide6.QtGui import QLinearGradient

        g = QLinearGradient(0, 0, 24, 24)
        # The feather's eye: light cobalt, teal, then gold (light enough to read on the dark teal bars).
        g.setColorAt(0.0, QColor("#8cb8ff"))
        g.setColorAt(0.5, QColor("#5fe0cf"))
        g.setColorAt(1.0, QColor("#ecc94b"))
        from PySide6.QtGui import QBrush

        p.drawPixmap(0, 0, layer(QBrush(g)))
    else:
        p.drawPixmap(0, 0, layer(ink))
        if look == "gloss":
            from PySide6.QtGui import QLinearGradient

            sheen = QLinearGradient(0, 0, 0, size)
            sheen.setColorAt(0.0, QColor(255, 255, 255, 170))
            sheen.setColorAt(0.45, QColor(255, 255, 255, 0))
            p.setCompositionMode(QPainter.CompositionMode_SourceAtop)
            p.fillRect(0, 0, size, size // 2, sheen)
    p.end()
    return QIcon(out)


def png(name: str, ink: QColor, size: int = 16) -> str:
    """The icon saved as a small picture (for style sheets, which name files): A cached file per name, colour and arrow shape."""
    from pathlib import Path

    from PySide6.QtCore import QStandardPaths

    folder = Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or ".") / "rill-icons"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f"{name.replace(' ', '-')}-{ink.name(QColor.HexArgb)[1:]}-{ARROW_SHAPE}-{THEME_KEY}-{size}.png"
    if not path.exists():
        icon(name, ink, size=size).pixmap(size, size).save(str(path))
    return path.as_posix()


# A theme's look for its icons.
LOOKS = {"Neon": "glow", "Marble": "engraved", "Glass": "gloss", "Iceberg": "gloss", "Ruby": "gloss", "Panda": "plain",
         "Retro": "plain", "Retro Light": "plain", "Retro Dark": "plain", "Peacock": "iridescent", "Temple": "engraved"}  # Retro: flat icons
ACCENTS = {"Neon": QColor(255, 43, 214), "Peacock": QColor(201, 162, 39), "Ruby": QColor(255, 111, 138)}


def ink_for(palette) -> QColor:
    """Soft on light themes, bright on dark ones."""
    dark = palette.windowText().color().lightness() > 128
    return QColor(228, 228, 234) if dark else QColor(72, 76, 84)
