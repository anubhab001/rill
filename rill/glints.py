"""Light on glass: A layer over the whole window that draws a soft glint at each corner (one at a time flares, as a facet catching the light), a faint still reflection across the top, a few points of light that twinkle with the spikes a telescope gives a star (six long, two short), and a band of sheen that drifts across now and then. It passes every click and key through, and costs nothing when the theme has no glass."""

from __future__ import annotations

import math
import random

from PySide6.QtCore import QEvent, QPointF, Qt, QTimer
from PySide6.QtGui import QColor, QLinearGradient, QPainter, QPen, QRadialGradient
from PySide6.QtWidgets import QWidget


class Glints(QWidget):
    def __init__(self, window) -> None:
        super().__init__(window)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.setAttribute(Qt.WA_NoSystemBackground)
        self._t = 0.0
        self._flare = [0.0, 0.0, 0.0, 0.0]
        self._sheen = -1.0
        # Twinkles: (x, y as parts of the window, phase, brightness now).
        self._stars = [[random.random(), random.random(), random.random() * 6.28, 0.0] for _ in range(7)]
        self._clock = QTimer(self)
        self._clock.timeout.connect(self._tick)
        self._clock.start(self._frame())
        window.installEventFilter(self)
        self.cover()

    def _frame(self) -> int:
        from . import timing

        return max(10, timing.of(self, "glint_frame_ms"))

    def cover(self) -> None:
        self.setGeometry(self.parentWidget().rect())
        self.raise_()

    def eventFilter(self, obj, event) -> bool:
        if event.type() in (QEvent.Resize, QEvent.ChildAdded):
            self.cover()
        return False

    def setVisible(self, on: bool) -> None:
        super().setVisible(on)
        if on:
            self._clock.start(self._frame())
        else:
            self._clock.stop()

    def _tick(self) -> None:
        self._t += 0.05
        for k in range(4):
            self._flare[k] = max(0.0, self._flare[k] - 0.04)
        if random.random() < 0.015:
            self._flare[random.randrange(4)] = 1.0
        for star in self._stars:
            star[3] = max(0.0, star[3] - 0.03)
            if star[3] == 0.0 and random.random() < 0.005:
                star[0], star[1], star[3] = random.random(), random.random(), 1.0
        if self._sheen < 0 and random.random() < 0.004:
            self._sheen = 0.0
        elif self._sheen >= 0:
            self._sheen += 0.012
            if self._sheen > 1.3:
                self._sheen = -1.0
        self.update()

    def paintEvent(self, event) -> None:
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        p.setOpacity(0.4)  # a quiet sparkle: seen, never distracting
        w, h = self.width(), self.height()
        corners = [QPointF(0, 0), QPointF(w, 0), QPointF(0, h), QPointF(w, h)]
        for k, c in enumerate(corners):
            glow = 0.12 + 0.4 * self._flare[k] + 0.05 * math.sin(self._t * 1.3 + k)
            r = 70 + 50 * self._flare[k]
            g = QRadialGradient(c, r)
            g.setColorAt(0.0, QColor(255, 255, 255, int(200 * glow)))
            g.setColorAt(0.35, QColor(230, 242, 255, int(90 * glow)))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.setBrush(g)
            p.setPen(Qt.NoPen)
            p.drawEllipse(c, r, r)
            if self._flare[k] > 0.05:
                # A four-pointed sparkle at the flaring corner.
                cx = c.x() + (14 if c.x() == 0 else -14)
                cy = c.y() + (14 if c.y() == 0 else -14)
                a = int(255 * self._flare[k])
                p.setPen(QColor(255, 255, 255, a))
                s = 10 * self._flare[k] + 4
                p.drawLine(QPointF(cx - s, cy), QPointF(cx + s, cy))
                p.drawLine(QPointF(cx, cy - s), QPointF(cx, cy + s))
                p.setPen(QColor(255, 255, 255, a // 2))
                p.drawLine(QPointF(cx - s * 0.5, cy - s * 0.5), QPointF(cx + s * 0.5, cy + s * 0.5))
                p.drawLine(QPointF(cx - s * 0.5, cy + s * 0.5), QPointF(cx + s * 0.5, cy - s * 0.5))
                p.setPen(Qt.NoPen)
        # The reflection: a pale band across the upper part, as the sky on a pane.
        refl = QLinearGradient(QPointF(0, 0), QPointF(w * 0.35, h * 0.55))
        refl.setColorAt(0.0, QColor(255, 255, 255, 0))
        refl.setColorAt(0.42, QColor(255, 255, 255, 0))
        refl.setColorAt(0.5, QColor(255, 255, 255, 26))
        refl.setColorAt(0.56, QColor(255, 255, 255, 8))
        refl.setColorAt(0.6, QColor(255, 255, 255, 0))
        p.fillRect(self.rect(), refl)
        for sx, sy, ph, b in self._stars:
            if b <= 0.02:
                continue
            cx, cy = sx * w, sy * h
            core = QRadialGradient(QPointF(cx, cy), 6 + 6 * b)
            core.setColorAt(0.0, QColor(255, 255, 255, int(230 * b)))
            core.setColorAt(1.0, QColor(210, 230, 255, 0))
            p.setPen(Qt.NoPen)
            p.setBrush(core)
            p.drawEllipse(QPointF(cx, cy), 6 + 6 * b, 6 + 6 * b)
            # Six long spikes at 60 degrees, two short ones across.
            for k in range(6):
                a = math.pi / 2 + k * math.pi / 3
                length = (10 + 12 * b)
                g = QLinearGradient(QPointF(cx, cy), QPointF(cx + length * math.cos(a), cy + length * math.sin(a)))
                g.setColorAt(0.0, QColor(255, 255, 255, int(200 * b)))
                g.setColorAt(1.0, QColor(220, 235, 255, 0))
                p.setPen(QPen(g, 1.2))
                p.drawLine(QPointF(cx, cy), QPointF(cx + length * math.cos(a), cy + length * math.sin(a)))
            p.setPen(QPen(QColor(255, 255, 255, int(120 * b)), 1.0))
            p.drawLine(QPointF(cx - 7 * b - 3, cy), QPointF(cx + 7 * b + 3, cy))
            p.setPen(Qt.NoPen)
        if self._sheen >= 0:
            x = -0.3 * w + self._sheen * 1.6 * w
            g = QLinearGradient(QPointF(x - 120, 0), QPointF(x + 120, h * 0.6))
            g.setColorAt(0.0, QColor(255, 255, 255, 0))
            g.setColorAt(0.5, QColor(255, 255, 255, 38))
            g.setColorAt(1.0, QColor(255, 255, 255, 0))
            p.fillRect(self.rect(), g)
        p.end()
