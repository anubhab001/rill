"""Every theme's text reads on its backgrounds: WCAG AA (4.5 to 1) for the pairs of its palette."""
import sys

import pytest
from PySide6.QtGui import QColor, QPalette

from rill import theme

PAIRS = (("Text", "Base"), ("WindowText", "Window"), ("ButtonText", "Button"), ("HighlightedText", "Highlight"), ("ToolTipText", "ToolTipBase"))
MINIMUM = 4.5


def _luminance(c: QColor) -> float:
    def lin(v: float) -> float:
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4

    return 0.2126 * lin(c.redF()) + 0.7152 * lin(c.greenF()) + 0.0722 * lin(c.blueF())


def contrast(a: QColor, b: QColor) -> float:
    hi, lo = sorted((_luminance(a), _luminance(b)), reverse=True)
    return (hi + 0.05) / (lo + 0.05)


def _colour(p: QPalette, role) -> QColor:
    """A role's colour; a picture stands for its average colour."""
    brush = p.brush(role)
    tex = brush.texture()
    if tex.isNull():
        return brush.color()
    img = tex.toImage().scaled(1, 1)
    return img.pixelColor(0, 0)


def _palettes():
    return {name: getattr(theme, f) for name, f in (
        ("Basic Dark", "_dark_palette"), ("Retro Light", "_retro_palette"), ("Retro Dark", "_retro_dark_palette"), ("Neon", "_neon_palette"),
        ("Glass", "_glass_palette"), ("Marble", "_marble_palette"), ("Iceberg", "_iceberg_palette"), ("Ruby", "_ruby_palette"),
        ("Panda", "_panda_palette"), ("Peacock", "_peacock_palette"), ("Temple", "_temple_palette"), ("Basic Light", "_light_palette"))}


@pytest.mark.parametrize("name", list(_palettes()))
def test_text_reads_on_every_background(name) -> None:
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    p = _palettes()[name]()
    bad = []
    for fg, bg in PAIRS:
        a, b = _colour(p, getattr(QPalette, fg)), _colour(p, getattr(QPalette, bg))
        if b.alpha() < 255:  # a see-through list lies over the window: its own colour on the window's
            base = _colour(p, QPalette.Window)
            k = b.alphaF()
            b = QColor(*(round(b.getRgb()[i] * k + base.getRgb()[i] * (1 - k)) for i in range(3)))
        got = contrast(a, b)
        if got < MINIMUM:
            bad.append(f"{fg} on {bg}: {got:.2f}")
    assert not bad, bad
