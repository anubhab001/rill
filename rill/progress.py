"""One way to show how far something has got, for copies and moves and for how full a disk is. All of it in the theme's colours unless chosen:

- STYLE: bar, ring, hourglass, or the percentage alone.
- FILL: a two-colour gradient (COLORS; the same colour twice for a plain
  fill; None for the theme's highlight, light to deep) or a rainbow
  (REVERSE turns it violet to red).
- LABEL: the percentage after the shape, before it, inside a bar, or none.
- EFFECT: none, bubbles rising, glitter, or smoke drifting off the front
  (animated; copies only).

Set from View > Layout."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import (
    QColor,
    QConicalGradient,
    QFont,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QRadialGradient,
)
from PySide6.QtWidgets import QSizePolicy, QWidget

STYLE = "bar"
FILL = "gradient"
COLORS: tuple[str, str] | None = None
REVERSE = False
LABEL = "after"
NUMBER = "percent"  # how the share is written: "percent" (75 %) or "fraction" (3/4, the share over a hundred in lowest terms, stacked)
NUMBERS = (("Percent", "percent"), ("Fraction", "fraction"))
EFFECT = "none"

STYLES = (("Theme's own", "theme"), ("Bar", "bar"), ("Ring", "ring"), ("Hourglass", "hourglass"), ("Percentage only", "percent"))
THEME = ""  # the theme shown (its own progress, where it has one: progress_themes)
FILLS = (("Two-color gradient", "gradient"), ("Rainbow", "rainbow"))
LABELS = (("After", "after"), ("Before", "before"), ("Inside bar", "inside"), ("(None)", "none"))
# (Bubbles stay in Elysium; Rill keeps the quieter effects.)
EFFECTS = (("(None)", "none"), ("Glitter", "glitter"), ("Smoke", "smoke"))
_RAINBOW = ("#e0453c", "#e08a3c", "#e0cf3c", "#4caf50", "#2f8fd8", "#4b4fcf", "#8a4ce0")


def _ends(palette, warn: bool) -> tuple[QColor, QColor]:
    if warn:
        return QColor("#f08a84"), QColor("#c9302c")
    if COLORS:
        return QColor(COLORS[0]), QColor(COLORS[1])
    h = palette.highlight().color()
    return h.lighter(150), h.lighter(108)


def _brush(rect: QRectF, palette, warn: bool, conical: bool = False):
    stops = list(_RAINBOW[::-1] if REVERSE else _RAINBOW) if FILL == "rainbow" and not warn else list(_ends(palette, warn))
    g = QConicalGradient(rect.center(), 90) if conical else QLinearGradient(rect.topLeft(), rect.topRight())
    for k, c in enumerate(stops):
        g.setColorAt(k / (len(stops) - 1), QColor(c))
    return g


def fraction_of(frac: float) -> tuple[int, int]:
    """The share as a fraction in lowest terms: 50 % is 1/2, 75 % is 3/4, 30 % is 3/10 (a percent over a hundred, divided by their greatest common divisor)."""
    from math import gcd

    x = int(round(max(0.0, min(1.0, frac)) * 100))
    if x == 0:
        return 0, 1
    g = gcd(x, 100)
    return x // g, 100 // g


def _text(p: QPainter, rect: QRectF, palette, label: str, align) -> None:
    p.setPen(palette.text().color())
    if label.startswith("\x00frac:"):
        # A stacked fraction: The numerator over a rule over the denominator, in smaller letters, set where the percent would be.
        num, den = label[len("\x00frac:"):].split("/")
        from .i18n import digits

        num, den = digits(num), digits(den)
        f = p.font()
        small = QFont(f)
        small.setPointSizeF(max(6.0, f.pointSizeF() * 0.72))
        p.save()
        p.setFont(small)
        fm = p.fontMetrics()
        # As wide as the widest it can be (100), so the fraction does not shift as its digits change.
        w = max(fm.horizontalAdvance(num), fm.horizontalAdvance(den), fm.horizontalAdvance(digits("100"))) + 4
        if align & Qt.AlignRight:
            x = rect.right() - w
        elif align & Qt.AlignHCenter:
            x = rect.center().x() - w / 2
        else:
            x = rect.x()
        mid = rect.center().y()
        if den == digits("1"):  # a whole: 0 or 1, no rule
            p.drawText(QRectF(x, rect.y(), w, rect.height()), Qt.AlignCenter, num)
        else:
            p.drawText(QRectF(x, mid - fm.height(), w, fm.height()), Qt.AlignHCenter | Qt.AlignBottom, num)
            p.drawLine(QPointF(x + 1, mid), QPointF(x + w - 1, mid))
            p.drawText(QRectF(x, mid, w, fm.height()), Qt.AlignHCenter | Qt.AlignTop, den)
        p.restore()
        return
    # A percent kept as wide as 100%: figure spaces (each a digit wide) before a shorter number, so it never shifts.
    import re

    m = re.match(r"^(\d{1,2})%$", label)
    if m:
        label = " " * (3 - len(m.group(1))) + label
    p.drawText(rect, align | Qt.AlignVCenter, label)


def paint(p: QPainter, rect: QRectF, frac: float, palette, *, warn: bool = False, label: str = "", phase: float = 0.0, effects: bool = False) -> None:
    """Draws `frac` (0 to 1) in `rect`; `warn` (a disk nearly full) reddens it."""
    frac = max(0.0, min(1.0, frac))
    if not label:
        if NUMBER == "fraction":
            n, d = fraction_of(frac)
            label = f"\x00frac:{n}/{d}"
        else:
            label = f"{frac * 100:.0f} %"
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    show_label = LABEL != "none" and rect.height() >= 10
    label_w = p.fontMetrics().horizontalAdvance("100 %") + 8 if show_label and LABEL in ("after", "before") else 0
    if STYLE == "percent":
        _text(p, rect, palette, label, Qt.AlignLeft)
        p.restore()
        return
    if STYLE == "theme":
        from .progress_themes import DRAW, draw

        if THEME in DRAW and not warn:
            shape = QRectF(rect)
            if show_label and LABEL in ("after", "before"):
                if LABEL == "before":
                    _text(p, QRectF(rect.x(), rect.y(), label_w - 6, rect.height()), palette, label, Qt.AlignRight)
                    shape.adjust(label_w, 0, 0, 0)
                else:
                    # Right-aligned in a fixed width: The % sign stays where it is as the number grows (5 %, 50 %, 100 %).
                    _text(p, QRectF(rect.right() - label_w + 6, rect.y(), label_w - 6, rect.height()), palette, label, Qt.AlignRight)
                    shape.adjust(0, 0, -label_w, 0)
            # The scene on a light panel of its own, with a fine edge: It stands out from a background of the theme's own colours (the leaf, the iceberg). Retro draws its own sunken field.
            p.save()
            if THEME.startswith("Retro"):
                p.setOpacity(0.0)
            from PySide6.QtGui import QColor as _C
            from PySide6.QtGui import QPen as _P

            panel = QRectF(shape).adjusted(-2, -1, 2, 1)
            p.setPen(_P(_C(0, 0, 0, 60), 1))
            p.setBrush(_C(255, 255, 255, 205))
            p.drawRoundedRect(panel, 5, 5)
            p.restore()
            draw(THEME, p, shape, frac, phase)
            p.restore()
            return
    shape = QRectF(rect)
    compact = STYLE in ("ring", "hourglass")  # "theme" without one of its own: the bar below
    shape_w = rect.height() * (1.0 if STYLE == "ring" else 0.62) + 2 if compact else None
    if not show_label:
        pass  # A bar too thin for a number (the drive rows) has none
    elif LABEL == "before":
        _text(p, QRectF(rect.x(), rect.y(), label_w - 6, rect.height()), palette, label, Qt.AlignRight)
        shape.adjust(label_w, 0, 0, 0)
    elif LABEL == "after":
        at = rect.x() + shape_w + 4 if compact else rect.right() - label_w + 6
        _text(p, QRectF(at, rect.y(), label_w - (0 if compact else 6), rect.height()), palette, label, Qt.AlignLeft if compact else Qt.AlignRight)
        if not compact:
            shape.adjust(0, 0, -label_w, 0)
    track = palette.mid().color()
    track = track.lighter(135) if palette.window().color().lightness() > 128 else track.darker(150)
    if STYLE == "ring":
        d = min(shape.height(), shape.width())
        r = QRectF(shape.x(), shape.center().y() - d / 2, d, d).adjusted(2, 2, -2, -2)
        width = max(2.0, d * 0.18)
        p.setPen(QPen(track, width))
        p.drawEllipse(r)
        pen = QPen(_brush(r, palette, warn, conical=True), width, Qt.SolidLine, Qt.RoundCap)
        p.setPen(pen)
        p.drawArc(r, 90 * 16, -int(360 * 16 * frac))
    elif STYLE == "hourglass":
        h = shape.height()
        w = h * 0.62
        x, y = shape.x() + 1, shape.y()
        glass = QPainterPath()
        glass.moveTo(x, y); glass.lineTo(x + w, y); glass.lineTo(x + w / 2 + 0.6, y + h / 2)
        glass.lineTo(x + w, y + h); glass.lineTo(x, y + h); glass.lineTo(x + w / 2 - 0.6, y + h / 2); glass.closeSubpath()
        lv = y + h / 2 * frac
        top = QPainterPath()
        top.moveTo(x + (lv - y) / (h / 2) * w / 2, lv); top.lineTo(x + w - (lv - y) / (h / 2) * w / 2, lv); top.lineTo(x + w / 2, y + h / 2); top.closeSubpath()
        bl = y + h - h / 2 * frac
        bottom = QPainterPath()
        bottom.moveTo(x, y + h); bottom.lineTo(x + w, y + h)
        bottom.lineTo(x + w - (y + h - bl) / (h / 2) * w / 2, bl); bottom.lineTo(x + (y + h - bl) / (h / 2) * w / 2, bl); bottom.closeSubpath()
        p.setPen(Qt.NoPen)
        p.setBrush(_brush(QRectF(x, y, w, h), palette, warn))
        if frac < 1:
            p.drawPath(top)
        p.drawPath(bottom)
        p.setPen(QPen(palette.text().color(), 1.0))
        p.setBrush(Qt.NoBrush)
        p.drawPath(glass)
    else:
        radius = min(shape.height() / 2, 4)
        p.setPen(Qt.NoPen)
        p.setBrush(track)
        p.drawRoundedRect(shape, radius, radius)
        done = QRectF(shape.x(), shape.y(), max(shape.height(), shape.width() * frac), shape.height()) if frac > 0 else None
        if done is not None:
            # A rainbow spans the filled part (every colour shows); a gradient the track.
            p.setBrush(_brush(done if FILL == "rainbow" else shape, palette, warn))
            p.drawRoundedRect(done, radius, radius)
            if effects and EFFECT != "none":
                _effect(p, done, palette, phase)
        if show_label and LABEL == "inside":
            _text(p, shape, palette, label, Qt.AlignHCenter)
    p.restore()


def _effect(p: QPainter, done: QRectF, palette, phase: float) -> None:
    """Bubbles rising through the fill, glitter on it, or smoke off its front."""
    rnd = random.Random(7)
    p.save()
    p.setClipRect(done.adjusted(-30, -12, 30, 12) if EFFECT == "smoke" else done)
    light = QColor(palette.highlightedText().color())
    for k in range(18):
        u = rnd.random()
        x = done.x() + u * done.width()
        if EFFECT == "bubbles":
            y = done.bottom() - ((phase * (0.4 + rnd.random()) + rnd.random()) % 1.0) * done.height()
            c = QColor(light)
            c.setAlpha(150)
            p.setPen(QPen(c, 0.8))
            p.setBrush(Qt.NoBrush)
            r = 0.8 + rnd.random() * 1.6
            p.drawEllipse(QPointF(x, y), r, r)
        elif EFFECT == "glitter":
            tw = 0.5 + 0.5 * math.sin(phase * 6 + k * 1.7)
            c = QColor(light)
            c.setAlpha(int(220 * tw))
            p.setPen(QPen(c, 1.0))
            y = done.y() + rnd.random() * done.height()
            s = 1.5 + 1.5 * tw
            p.drawLine(QPointF(x - s, y), QPointF(x + s, y))
            p.drawLine(QPointF(x, y - s), QPointF(x, y + s))
        elif EFFECT == "smoke" and k < 8:
            t = (phase * 0.5 + rnd.random()) % 1.0
            cx = done.right() + t * 22 - 6
            cy = done.center().y() - t * 9 + math.sin(phase * 3 + k) * 2
            g = QRadialGradient(QPointF(cx, cy), 4 + t * 8)
            c = QColor(palette.mid().color())
            c.setAlpha(int(110 * (1 - t)))
            g.setColorAt(0, c)
            c2 = QColor(c)
            c2.setAlpha(0)
            g.setColorAt(1, c2)
            p.setPen(Qt.NoPen)
            p.setBrush(g)
            p.drawEllipse(QPointF(cx, cy), 4 + t * 8, 4 + t * 8)
    p.restore()


class ProgressView(QWidget):
    """A copy's or move's progress, drawn as chosen in Layout (animated when an effect is chosen)."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._frac = 0.0
        self._label = ""
        self._phase = 0.0
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick)
        from . import timing

        self._clock.start(max(10, timing.of(self, "progress_frame_ms")))
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self._scene = None  # whether the last size was for a theme's scene

    def _height(self) -> int:
        """A theme's scene (the panda, the iceberg, ...) needs room to be seen; a plain bar does not."""
        from .progress_themes import DRAW

        if STYLE == "theme" and THEME in DRAW:
            return 22 if THEME.startswith("Retro") else 34
        return 18

    def sizeHint(self):
        from PySide6.QtCore import QSize

        return QSize(120, self._height())

    def minimumSizeHint(self):
        from PySide6.QtCore import QSize

        return QSize(40, self._height())

    def _tick(self) -> None:
        scene = self._height() > 18
        if scene != self._scene:  # the style or the theme changed: the row takes the new height
            self._scene = scene
            self.updateGeometry()
        if (EFFECT != "none" or STYLE == "theme") and self.isVisible():
            self._phase += 0.03
            self.update()

    fraction_changed = None  # called after each change (the status line's summary of clubbed work)

    def set_fraction(self, frac: float, label: str = "") -> None:
        if self.fraction_changed is not None:
            from PySide6.QtCore import QTimer as _T

            _T.singleShot(0, self.fraction_changed)
        self._frac, self._label = frac, label
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        r = QRectF(self.rect()).adjusted(1, 3, -1, -3)
        paint(p, r, self._frac, self.palette(), label=self._label, phase=self._phase, effects=True)
        p.end()
