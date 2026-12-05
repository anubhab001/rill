"""Peacock: The feather eyes behind the window sway together, as in a breeze: The background tile is cut into rows, each row slid sideways a little on a wave that runs down the rows, and set as this window's background a few times a second (the window alone, not the whole application)."""

from __future__ import annotations

import math
import time

from PySide6.QtCore import QObject, QTimer
from PySide6.QtGui import QBrush, QPainter, QPalette, QPixmap

ROWS = 4  # strips of the tile, each moving on its own
FPS = 7


class PeacockWave(QObject):
    def __init__(self, window) -> None:
        super().__init__(window)
        self.window = window
        self.base = None
        self.timer = QTimer(self, interval=int(1000 / FPS))
        self.timer.timeout.connect(self._step)

    def start(self) -> None:
        brush = self.window.palette().brush(QPalette.Window)
        tile = brush.texture()
        if tile.isNull():
            return
        self.base = QPixmap(tile)
        self.timer.start()

    def stop(self) -> None:
        self.timer.stop()
        self.base = None

    def _step(self) -> None:
        """The background drawn anew: Feather eyes in staggered rows on the dark teal ground, each eye moved whole (never bent) with its row, the rows swaying one after another."""
        if self.base is None or not self.window.isVisible() or self.window.isMinimized():
            return
        from PySide6.QtCore import QPointF
        from PySide6.QtGui import QColor, QPen

        w, h = max(1, self.window.width()), max(1, self.window.height())
        out = QPixmap(w, h)
        out.fill(QColor(10, 34, 38))
        p = QPainter(out)
        p.setRenderHint(QPainter.Antialiasing)
        t = time.monotonic()
        dx, dy = 60.0, 64.0
        for row in range(int(h / dy) + 2):
            # The row sways together: each eye turned a little about its foot (the foot stays, the top moves left and right), the rows one after another.
            angle = 3.0 * math.sin(t * 1.1 - row * 0.7)  # gentle: seen, never pulling the eye
            for col in range(-1, int(w / dx) + 2):
                cx = col * dx + (dx / 2 if row % 2 else 0)
                cy = row * dy
                p.save()
                p.translate(cx, cy + 24)
                p.rotate(angle)
                p.setPen(QPen(QColor(120, 140, 60, 60), 0.6))
                for k in range(-5, 6):
                    a = math.radians(90 + k * 12)
                    p.drawLine(QPointF(0, 0), QPointF(math.cos(a) * 26, -math.sin(a) * 34))
                p.setPen(QPen(QColor(0, 0, 0, 0)))
                for col_, rx, ry in (("#3f6b2e", 15, 19), ("#a8892a", 12, 15.5), ("#1f7f78", 9, 12), ("#1d3f8a", 6.2, 8.2), ("#0b1430", 3.6, 4.8)):
                    p.setBrush(QColor(col_))
                    p.drawEllipse(QPointF(0, -24), rx, ry)
                p.restore()
        p.end()
        pal = self.window.palette()
        pal.setBrush(QPalette.Window, QBrush(out))
        self.window.setPalette(pal)
