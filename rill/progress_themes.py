"""Progress drawn in a theme's own manner (Layout > Progress > Style: Theme's own): Panda walks, Iceberg melts down to a flat line as it drifts, Leaf decomposes, Ruby chips, Peacock stacks its feathers. Each draws `frac` (0 to 1) in `rect`; `phase` moves it while it runs. DIRECTION follows the cascade: right to left mirrors the scene (the bar is never upright)."""

from __future__ import annotations

import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import (
    QColor,
    QImage,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPolygonF,
)

DIRECTION = "ltr"  # ltr, rtl (mirrored) or ttb (as ltr)


_PANDA_CACHE: dict = {}

# The panda's outline (assets/panda-side.svg) is a giant panda walking, seen from the side: PhyloPic, by Margot Michaud, CC0 1.0. Places on it are fractions of its width and height. Its coat is painted inside the outline: Black over the shoulders into the fore legs, on the hind legs, the ear, a teardrop patch round the eye, and the nose.
_PANDA_FORE = [(0.56, 0.0), (0.70, 0.0), (0.74, 0.3), (0.80, 0.52), (0.92, 0.6), (0.92, 1.0), (0.47, 1.0), (0.5, 0.62), (0.6, 0.5), (0.6, 0.3)]
_PANDA_FORE_LEGS = [(0.47, 0.6), (0.92, 0.56), (0.92, 1.02), (0.47, 1.02)]
_PANDA_HIND_LEGS = [(-0.02, 0.62), (0.5, 0.62), (0.5, 1.02), (-0.02, 1.02)]
_PANDA_HIPS = {"fore": (0.68, 0.58), "hind": (0.24, 0.6)}


def _panda_sprite(w: int, h: int) -> QImage:
    """The panda in its coat at w by h pixels, made once per size."""
    key = (w, h)
    if key in _PANDA_CACHE:
        return _PANDA_CACHE[key]
    from pathlib import Path as _P

    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImageReader, QRadialGradient

    reader = QImageReader(str(_P(__file__).resolve().parent / "assets" / "panda-side.svg"))
    reader.setScaledSize(QSize(w, h))
    shape = reader.read().convertToFormat(QImage.Format_ARGB32_Premultiplied)
    out = QImage(w, h, QImage.Format_ARGB32_Premultiplied)
    out.fill(Qt.transparent)
    q = QPainter(out)
    q.setRenderHint(QPainter.Antialiasing)
    # A fine grey edge: The outline drawn a pixel out on every side, then the coat inside it.
    edge = QImage(shape)
    e = QPainter(edge)
    e.setCompositionMode(QPainter.CompositionMode_SourceIn)
    e.fillRect(edge.rect(), QColor("#7d776c"))
    e.end()
    for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
        q.drawImage(dx, dy, edge)
    coat = QImage(shape)
    c = QPainter(coat)
    c.setRenderHint(QPainter.Antialiasing)
    c.setCompositionMode(QPainter.CompositionMode_SourceIn)
    g = QRadialGradient(QPointF(w * 0.45, h * 0.15), w * 0.75)
    g.setColorAt(0, QColor("#f7f3ea"))
    g.setColorAt(1, QColor("#d6cdbb"))
    c.fillRect(coat.rect(), g)
    c.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    c.setPen(Qt.NoPen)
    fur = QLinearGradient(QPointF(0, 0), QPointF(0, h))
    fur.setColorAt(0, QColor("#4b4845"))
    fur.setColorAt(0.45, QColor("#252321"))
    fur.setColorAt(1, QColor("#0e0d0c"))
    c.setBrush(fur)
    c.drawPolygon(QPolygonF([QPointF(x * w, y * h) for x, y in _PANDA_FORE]))
    c.drawEllipse(QPointF(w * 0.24, h * 0.7), w * 0.22, h * 0.1)  # the hind legs, black from mid-thigh down
    c.drawRect(QRectF(0, h * 0.7, w * 0.5, h * 0.35))
    c.drawEllipse(QPointF(w * 0.875, h * 0.1), w * 0.055, h * 0.075)  # the ear
    c.save()
    c.translate(w * 0.895, h * 0.33)
    c.rotate(-28)
    c.drawEllipse(QPointF(0, 0), w * 0.04, h * 0.032)  # the eye patch
    c.restore()
    c.drawEllipse(QPointF(w * 0.993, h * 0.455), w * 0.013, h * 0.03)  # the nose
    c.setBrush(QColor("#5a3e28"))
    c.drawEllipse(QPointF(w * 0.9, h * 0.325), max(0.8, w * 0.009), max(0.8, w * 0.009))  # the eye
    c.end()
    c = QPainter(coat)
    c.setRenderHint(QPainter.Antialiasing)
    c.setCompositionMode(QPainter.CompositionMode_SourceAtop)
    shade = QLinearGradient(QPointF(0, h * 0.25), QPointF(0, h))
    shade.setColorAt(0, QColor(0, 0, 0, 0))
    shade.setColorAt(1, QColor(40, 28, 12, 95))
    c.fillRect(coat.rect(), shade)
    rim = QLinearGradient(QPointF(0, 0), QPointF(w * 0.18, 0))
    rim.setColorAt(0, QColor(40, 28, 12, 70))
    rim.setColorAt(1, QColor(0, 0, 0, 0))
    c.fillRect(coat.rect(), rim)
    sheen = QRadialGradient(QPointF(w * 0.38, h * 0.12), w * 0.3)
    sheen.setColorAt(0, QColor(255, 255, 255, 150))
    sheen.setColorAt(1, QColor(255, 255, 255, 0))
    c.fillRect(coat.rect(), sheen)
    c.end()
    q.drawImage(0, 0, coat)
    q.end()
    _PANDA_CACHE.clear() if len(_PANDA_CACHE) > 8 else None
    _PANDA_CACHE[key] = out
    return out


def _panda_side(p: QPainter, s: float, cycle: float) -> None:
    """The panda from the side, facing the way the work goes, its feet at (0, 0) and `s` its height. It walks: Fore and hind legs (parts of the one outline) swing about the hips in turn, and the body rises a little with each step."""
    h = max(8, int(s))
    w = int(h * 1548 / 1067)
    dpr = 2  # drawn at twice the size, for sharp edges
    img = _panda_sprite(w * dpr, h * dpr)
    pose = int(cycle * 4) % 4  # four frames of the walk: hind leg forward, both under, fore leg forward, both under
    swing = (0.0, 1.0, 0.0, -1.0)[pose]
    bob = -(0.0, 1.0, 0.0, 1.0)[pose] * s * 0.025
    target = QRectF(-w * 0.55, -h + bob, w, h)

    def part(poly, angle, hip):
        p.save()
        hx, hy = target.x() + hip[0] * w, target.y() + hip[1] * h
        p.translate(hx, hy)
        p.rotate(angle)
        p.translate(-hx, -hy)
        path = QPainterPath()
        path.addPolygon(QPolygonF([QPointF(target.x() + x * w, target.y() + y * h) for x, y in poly]))
        p.setClipPath(path)
        p.drawImage(target, img)
        p.restore()

    from PySide6.QtGui import QRadialGradient

    p.save()
    p.translate(target.x() + w * 0.48, 0)
    p.scale(1.0, 0.16)
    dark = QRadialGradient(QPointF(0, 0), w * 0.5)
    dark.setColorAt(0, QColor(0, 0, 0, 90))
    dark.setColorAt(1, QColor(0, 0, 0, 0))
    p.setPen(Qt.NoPen)
    p.setBrush(dark)
    p.drawEllipse(QPointF(0, 0), w * 0.5, w * 0.5)
    p.restore()
    # The legs first (each pair turned about its hip, the two pairs in turn), then the body over the tops of the legs.
    part(_PANDA_HIND_LEGS, swing * 12, _PANDA_HIPS["hind"])
    part(_PANDA_FORE_LEGS, -swing * 12, _PANDA_HIPS["fore"])
    body = [(-0.02, -0.02), (1.02, -0.02), (1.02, 0.6), (0.6, 0.63), (0.5, 0.68), (-0.02, 0.68)]
    part(body, 0, (0, 0))


def _panda(p: QPainter, r: QRectF, frac: float, phase: float) -> None:
    # A bamboo track underfoot; the giant panda walks along it as the work goes on.
    h = r.height()
    track = QRectF(r.x(), r.bottom() - h * 0.16, r.width(), h * 0.14)
    g = QLinearGradient(track.topLeft(), track.bottomLeft())
    g.setColorAt(0, QColor("#9ccc65"))
    g.setColorAt(1, QColor("#558b2f"))
    p.setPen(Qt.NoPen)
    p.setBrush(g)
    p.drawRoundedRect(track, track.height() / 2, track.height() / 2)
    p.setPen(QPen(QColor("#33691e"), 1))
    step_len = max(h * 1.4, 12)
    x = track.x() + step_len
    while x < track.right():
        p.drawLine(QPointF(x, track.top()), QPointF(x, track.bottom()))
        x += step_len
    # As tall as the room above the track allows (its head is never cut); it walks steadily at the work's place, legs swinging, a slight bob, no slipping back.
    size = max(6.0, (track.top() - r.top()) * 0.95)
    w = size * 1548 / 1067
    pos = r.x() + w * 0.55 + (r.width() - w) * frac
    stride = size * 0.62  # the legs go through one cycle of four frames for each stride of the way: a panda that stands still does not walk
    cycle = (((r.width() - w) * frac) / stride) % 1.0
    p.save()
    p.translate(pos, track.top() + 1)
    _panda_side(p, size, cycle)
    p.restore()
    # Puffs of dust behind each footfall.
    p.setPen(Qt.NoPen)
    for k in range(3):
        t = (cycle + k / 3) % 1.0
        p.setBrush(QColor(140, 120, 90, int(110 * (1 - t))))
        p.drawEllipse(QPointF(pos - w * 0.5 - t * size * 0.4, track.top() - 1 - t * 2), 1.5 + t * 2, 1.0 + t)


def _iceberg(p: QPainter, r: QRectF, frac: float, phase: float) -> None:
    # A tall iceberg melting as the work goes on: Its top, uneven while it melts (and drifting), sinks to the water line; finished, a flat line.
    h = r.height()
    water_y = r.bottom() - h * 0.18
    p.setPen(Qt.NoPen)
    wg = QLinearGradient(QPointF(0, water_y), QPointF(0, r.bottom()))
    wg.setColorAt(0, QColor("#7fb8e6"))
    wg.setColorAt(1, QColor("#2a6aa8"))
    p.setBrush(wg)
    p.drawRect(QRectF(r.x(), water_y, r.width(), r.bottom() - water_y))
    left = 1.0 - frac
    height = (water_y - r.top()) * left
    drift = phase * 6.0
    top = QPainterPath(QPointF(r.x(), water_y))
    n = max(12, int(r.width() / 6))
    # A glacier's flow: A long slab of ice, a little taller at the source side, its top broken by wedge-shaped crevasses and small ripples; it melts down as the work goes on.
    n = max(40, int(r.width() / 2))
    top.lineTo(QPointF(r.x(), water_y - height * 0.96))
    for k in range(n + 1):
        u = k / n
        x = r.x() + r.width() * u
        body = 1.0 - 0.3 * u  # higher where it comes from
        gap = (u * 7.0 + 0.3) % 1.0  # seven crevasses along it
        wedge = 0.45 * max(0.0, 1.0 - abs(gap - 0.5) / 0.1)  # a V cut into the top
        ripple = 0.03 * math.sin(u * 60.0 + drift * 0.5)
        top.lineTo(QPointF(x, water_y - height * max(0.0, body - wedge + ripple)))
    top.lineTo(QPointF(r.right(), water_y))
    top.closeSubpath()
    ig = QLinearGradient(QPointF(0, r.top()), QPointF(0, water_y))
    ig.setColorAt(0, QColor("#ffffff"))
    ig.setColorAt(1, QColor("#bfe3f5"))
    p.setBrush(ig)
    p.setPen(QPen(QColor("#8fc3e0"), 0.8))
    p.drawPath(top)
    # Waves sent off by the melting ice, running towards the target and dying away as they go; at the end the water lies flat.
    p.setPen(QPen(QColor(255, 255, 255, 170 if frac < 1 else 90), 1))
    amp = (2.2 * math.sin(math.pi * min(1.0, frac * 1.05)) + 0.15) if frac < 1 else 0.0
    path = QPainterPath(QPointF(r.x(), water_y))
    for k in range(int(r.width() / 2) + 1):
        x = r.x() + k * 2
        u = (x - r.x()) / max(1.0, r.width())
        path.lineTo(QPointF(x, water_y + amp * (1.0 - 0.6 * u) * math.sin(x * 0.28 - phase * 9.0)))
    p.setBrush(Qt.NoBrush)
    p.drawPath(path)


def _ruby(p: QPainter, r: QRectF, frac: float, phase: float) -> None:
    # A row of small cut facets: Those ahead pale and clear, those done a deep glinting red; the edge between cuts through a facet, so a part done shows as a part of one.
    h = r.height()
    w = max(5.0, h * 0.55)
    facets = max(4, int(r.width() / w))
    w = r.width() / facets

    def row(top_light, top_dark, line):
        for k in range(facets):
            x = r.x() + k * w
            mid = x + w / 2
            p.setPen(QPen(QColor(line), 0.7))
            p.setBrush(QColor(top_light))
            p.drawPolygon(QPolygonF([QPointF(x, r.center().y()), QPointF(mid, r.top()), QPointF(x + w, r.center().y())]))
            p.setBrush(QColor(top_dark))
            p.drawPolygon(QPolygonF([QPointF(x, r.center().y()), QPointF(mid, r.bottom()), QPointF(x + w, r.center().y())]))

    row("#e9b4c0", "#d896a6", "#a8566a")  # ahead: a muted rose with a darker edge, clear against any background
    edge = r.x() + r.width() * frac
    p.save()
    p.setClipRect(QRectF(r.x(), r.y() - 1, edge - r.x(), h + 2))
    row("#e8314f", "#9c1530", "#4a0a16")  # done: deep red
    # Glints moving over the done part.
    p.setPen(Qt.NoPen)
    for k in range(facets):
        t = math.sin(phase * 4.0 + k * 1.7)
        if t > 0.6:
            mid = r.x() + k * w + w / 2
            p.setBrush(QColor(255, 255, 255, int(255 * (t - 0.6) / 0.4)))
            p.drawEllipse(QPointF(mid - w * 0.1, r.top() + h * 0.3), w * 0.12, h * 0.08)
    p.restore()


def _feather(p: QPainter, tip: QPointF, length: float, width: float, sway: float) -> None:
    """A peacock tail feather lying along the bar: Its shaft running forward (towards where the work goes), the eye at its back end, barbs on both sides."""
    eye = QPointF(tip.x() - length, tip.y() + sway)
    for k in range(14):
        t = k / 13
        x = eye.x() + length * 0.18 + t * length * 0.78
        y = eye.y() + (tip.y() - eye.y()) * (x - eye.x()) / length
        reach = width * (0.9 - 0.6 * t)
        p.setPen(QPen(QColor(120, 140, 60, 150), 0.6))
        p.drawLine(QPointF(x, y), QPointF(x - reach * 0.6, y - reach))
        p.drawLine(QPointF(x, y), QPointF(x - reach * 0.6, y + reach))
    p.setPen(QPen(QColor("#9c8a4a"), 0.9))
    p.drawLine(eye, tip)
    p.setPen(Qt.NoPen)
    for col, f in (("#3f7d3a", 1.0), ("#c9a227", 0.78), ("#2a9d8f", 0.6), ("#1f4fb0", 0.42), ("#0c1838", 0.26)):
        p.setBrush(QColor(col))
        p.drawEllipse(QPointF(eye.x() + width * 0.2, eye.y()), width * 1.05 * f, width * 0.85 * f)


def _eye(p: QPainter, c: QPointF, width: float) -> None:
    p.setPen(Qt.NoPen)
    for col, f in (("#3f7d3a", 1.0), ("#c9a227", 0.78), ("#2a9d8f", 0.6), ("#1f4fb0", 0.42), ("#0c1838", 0.26)):
        p.setBrush(QColor(col))
        p.drawEllipse(c, width * 1.05 * f, width * 0.85 * f)


def _peacock(p: QPainter, r: QRectF, frac: float, phase: float) -> None:
    # The work done as feather eyes in a row; what is left as the bare stem running on to the end, so it is clear how much remains.
    h = r.height()
    width = h * 0.4
    unit = width * 2.2 + h * 0.15
    end = r.x() + r.width() * frac
    y0 = r.center().y()
    p.setPen(QPen(QColor("#9c8a4a"), 1.2))
    p.drawLine(QPointF(max(r.x(), end), y0), QPointF(r.right(), y0))  # the stem still to fill
    p.save()
    p.setClipRect(QRectF(r.x(), r.y() - 2, end - r.x(), h + 4))
    x = r.x() + width * 1.1
    k = 0
    while x - width * 1.1 < end:
        _eye(p, QPointF(x, y0 + math.sin(phase * 3.0 + k * 0.9) * h * 0.04), width)
        x += unit
        k += 1
    p.restore()


def _retro_blocks(p: QPainter, r: QRectF, frac: float, phase: float, dark: bool = False) -> None:
    """Retro: The late-1990s bar, low in resolution: A sunken field (dark edge top and left, light edge bottom and right) filled with square blocks, one more block at a time, no smoothing."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing, False)
    face, light, shade, ink = (("#202020", "#6a6a6a", "#161616", "#5b86ff") if dark else ("#ffffff", "#ffffff", "#808080", "#0a246a"))
    field = QRectF(round(r.x()), round(r.y() + r.height() * 0.15), round(r.width()), round(r.height() * 0.7)).toRect()
    p.fillRect(field, QColor(face))
    p.setPen(QColor(shade))
    p.drawLine(field.topLeft(), field.topRight())
    p.drawLine(field.topLeft(), field.bottomLeft())
    p.setPen(QColor(light if not dark else "#5a5a5a"))
    p.drawLine(field.bottomLeft(), field.bottomRight())
    p.drawLine(field.topRight(), field.bottomRight())
    inner = field.adjusted(3, 3, -2, -2)
    block = max(4, int(inner.height() * 0.62))
    gap = 2
    count = max(0, int((inner.width() + gap) * frac) // (block + gap))
    for k in range(count):
        x = inner.x() + k * (block + gap)
        if x + block > inner.right() + 1:
            break
        p.fillRect(int(x), inner.y(), block, inner.height(), QColor(ink))
    p.restore()


def sparkles(p: QPainter, area: QRectF, phase: float, count: int = 14, size: float = 1.2) -> None:
    """Glitter: Tiny four-pointed sparkles in random colors, each lit and fading in turn (never large enough to hide anything)."""
    import random

    if area.width() <= 0 or area.height() <= 0:
        return
    rnd = random.Random(7)  # the same places each time; only their light changes
    p.save()
    p.setPen(Qt.NoPen)
    for k in range(count):
        x = area.x() + rnd.random() * area.width()
        y = area.y() + rnd.random() * area.height()
        hue = rnd.random()
        a = max(0.0, math.sin(phase * 5.0 + k * 2.3))
        if a < 0.15:
            continue
        c = QColor.fromHsvF(hue, 0.55, 1.0, a)
        r = size * (0.6 + 0.6 * a)
        p.setBrush(c)
        p.drawPolygon(QPolygonF([QPointF(x, y - r * 2), QPointF(x + r * 0.4, y), QPointF(x, y + r * 2), QPointF(x - r * 0.4, y)]))
        p.drawPolygon(QPolygonF([QPointF(x - r * 2, y), QPointF(x, y + r * 0.4), QPointF(x + r * 2, y), QPointF(x, y - r * 0.4)]))
    p.restore()


GLITTER = True  # Ruby and Iceberg glitter over the work done (Settings: progress_glitter)
_GLITTERING = ("Ruby", "Iceberg")


DRAW = {"Panda": _panda, "Iceberg": _iceberg, "Ruby": _ruby, "Peacock": _peacock,
        "Retro Light": _retro_blocks, "Retro Dark": lambda p, r, f, ph: _retro_blocks(p, r, f, ph, dark=True)}


def draw(theme: str, p: QPainter, r: QRectF, frac: float, phase: float) -> bool:
    """Draws the theme's own progress; False if the theme has none."""
    f = DRAW.get(theme)
    if f is None:
        return False
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    if DIRECTION == "rtl":
        # Right to left: The scene mirrored (it travels leftward).
        p.translate(r.left() + r.right(), 0)
        p.scale(-1, 1)
    f(p, r, max(0.0, min(1.0, frac)), phase)
    if GLITTER and theme in _GLITTERING and frac > 0:
        sparkles(p, QRectF(r.x(), r.y(), r.width() * min(1.0, frac), r.height()), phase, count=max(4, int(r.width() * frac / 14)), size=max(0.8, r.height() * 0.05))
    p.restore()
    return True
