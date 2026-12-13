"""How a remote tab and window are told apart: a mark on the tab name and the title (text, icon or both), a thin band across the top of the tab, and a large faint picture behind the list."""

from __future__ import annotations

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap

from ..i18n import t

BAND = QColor("#1f8a8a")  # Teal
MARKS = ("📋", "🌐", "🖧", "☁", "🛰", "🔗")
DEFAULT_MARK = "📋"
DEFAULT_STYLE = "text"

_numbers: dict[str, int] = {}


def number(key: str) -> int:
    """The number (1 to 99) of a server for this session: each distinct server has its own, the same server shows the same number in every window and tab."""
    if key not in _numbers:
        _numbers[key] = (len(_numbers) % 99) + 1
    return _numbers[key]


GREEK = "αβγδεζηθικλμνξοπρστυφχψω"
STYLES = ("number", "greek", "name", "userhost")


def greek(n: int) -> str:
    """The Greek letter of a server number (1 is α); after the 24 letters the letter is followed by the round (α2, β2 ...)."""
    n = max(1, n) - 1
    return GREEK[n % len(GREEK)] + (str(n // len(GREEK) + 1) if n >= len(GREEK) else "")


def identity(loc, setting) -> int | str:
    """What tells a server apart on the marks (Settings > Remote > Server name): its number (1 to 99), a Greek letter, the custom name given to it (Settings: server_names, by user@host:port; else the name of the saved location), or user@host. A style that has nothing to show falls back to the number."""
    style = setting("server_name_style") or "number"
    key = loc.key()
    if style == "greek":
        return greek(number(key))
    if style == "name":
        names = setting("server_names") or {}
        return str(names.get(key) or loc.name or number(key))
    if style == "userhost":
        return f"{loc.user}@{loc.host}" if loc.user else loc.host
    return number(key)


def mark(setting, where: str = "tab", num: int | None = None) -> str:
    """The mark for a tab name or the title, as Settings say: remote_mark (None: the usual one, "" none), remote_style (text, icon, both); the server's number after it."""
    icon = setting("remote_mark")
    icon = DEFAULT_MARK if icon is None else icon
    style = setting("remote_style") or DEFAULT_STYLE
    words = t("(Remote)") if style in ("text", "both") else ""
    pic = icon if style in ("icon", "both") else ""
    return " ".join(x for x in (words, pic, str(num) if num else "") if x)


def labelled(text: str, setting, where: str = "tab", num: int | None = None) -> str:
    m = mark(setting, where, num)
    if not m or not text:
        return text
    if where == "title" or setting("remote_mark_place") != "before":
        return f"{text} {m}"
    return f"{m} {text}"


# What the remote marks are drawn as (Settings > Remote > Remote icon); a theme may choose the computer.
KIND = ["clipboard"]
THEME_KIND = {"Retro Light": "computer", "Retro Dark": "computer", "Neon": "computer"}


def kind_for(setting, theme_name: str) -> str:
    v = setting("remote_icon") or "theme"
    return THEME_KIND.get(theme_name, "clipboard") if v == "theme" else v


def draw_computer(p: QPainter, rect: QRectF, color: QColor) -> None:
    """A computer: a screen on a foot, with the small square of the remote mark at its bottom right."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    w, h = rect.width(), rect.height()
    pen = QPen(color, max(1.0, w / 14))
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    p.drawRoundedRect(QRectF(rect.left() + w * 0.12, rect.top() + h * 0.14, w * 0.76, h * 0.52), w * 0.06, w * 0.06)
    p.drawLine(QPointF(rect.left() + w * 0.5, rect.top() + h * 0.66), QPointF(rect.left() + w * 0.5, rect.top() + h * 0.82))
    p.drawLine(QPointF(rect.left() + w * 0.3, rect.top() + h * 0.84), QPointF(rect.left() + w * 0.7, rect.top() + h * 0.84))
    p.setBrush(color)
    side = w * 0.2
    p.drawRect(QRectF(rect.left() + w * 0.88 - side * 0.6, rect.top() + h * 0.66 - side * 0.6, side, side))
    p.restore()


def draw(p: QPainter, rect: QRectF, color: QColor, arrow: str | None = None, phase: float = 0.0) -> None:
    """A clipboard (board, clip, two lines of text) with a small square at its bottom right corner, inside `rect`. `arrow` ("up", "down", "move" or "delete", as the status line's clipboard shows them, rill/opmark.py) draws the operation moving over the board (phase 0 to 1)."""
    p.save()
    p.setRenderHint(QPainter.Antialiasing)
    w, h = rect.width(), rect.height()
    pen = QPen(color, max(1.0, w / 14))
    pen.setJoinStyle(Qt.RoundJoin)
    pen.setCapStyle(Qt.RoundCap)
    p.setPen(pen)
    p.setBrush(Qt.NoBrush)
    x0, y0 = rect.left() + w * 0.18, rect.top() + h * 0.14
    bw, bh = w * 0.64, h * 0.80
    p.drawRoundedRect(QRectF(x0, y0, bw, bh), w * 0.08, w * 0.08)
    p.setBrush(color)
    p.drawRoundedRect(QRectF(x0 + bw * 0.28, rect.top() + h * 0.05, bw * 0.44, h * 0.16), w * 0.04, w * 0.04)  # the clip
    p.setBrush(Qt.NoBrush)
    if arrow is None:
        for k in (0, 1):
            y = y0 + bh * (0.36 + 0.2 * k)
            p.drawLine(QPointF(x0 + bw * 0.2, y), QPointF(x0 + bw * (0.8 if k == 0 else 0.55), y))
    p.setBrush(color)
    side = w * 0.2  # the small square, bottom right
    p.drawRect(QRectF(x0 + bw - side * 0.6, y0 + bh - side * 0.6, side, side))
    p.setBrush(Qt.NoBrush)
    if arrow:
        from .. import opmark

        opmark.draw(p, QRectF(x0, y0, bw, bh), {"up": "up", "down": "down"}.get(arrow, arrow), phase, color)
    p.restore()


def icon(color: QColor = BAND, size: int = 32, num: int | None = None, arrow: str | None = None, phase: float = 0.0) -> QIcon:
    """The mark as an icon; with a number, it is drawn beside the clipboard."""
    digits = len(str(num)) if num else 0
    width = size + int(size * 0.55 * digits)
    pm = QPixmap(width, size)
    pm.fill(Qt.transparent)
    p = QPainter(pm)
    if KIND[0] == "computer":
        draw_computer(p, QRectF(0, 0, size, size), color)
        if arrow:
            from .. import opmark

            opmark.draw(p, QRectF(size * 0.18, size * 0.14, size * 0.64, size * 0.5), {"up": "up", "down": "down"}.get(arrow, arrow), phase, color)
    else:
        draw(p, QRectF(0, 0, size, size), color, arrow, phase)
    if num:
        f = QFont()
        f.setBold(True)
        f.setPixelSize(int(size * 0.62))
        p.setFont(f)
        p.setPen(color)
        p.drawText(QRectF(size * 0.92, 0, width - size * 0.92, size), Qt.AlignVCenter | Qt.AlignLeft, str(num))
    p.end()
    return QIcon(pm)


# The server number, shown in three places: on the clipboard mark of the toolbar, beside it, and large and faint behind the list. A theme says whether
# the number belongs behind the list (a plain background carries it; a picture or a busy one does not) and what the local place shows.
PLAIN_THEMES = ("Basic Light", "Basic Dark", "Retro Light", "Retro Dark")
THEME_NUMBER_BACKGROUND: dict = {}  # no theme puts the number behind the list unless Settings > Server number behind the list says so (Rill 30)
THEME_LOCAL_NUMBER = {name: "zero" for name in PLAIN_THEMES}  # the other themes: "none"
SIZES = {"small": 0.8, "medium": 1.0, "large": 1.3}


def number_look(setting, theme_name: str) -> dict:
    """How the server number is shown, from the settings (None: the theme's own) and the theme named. `setting(key, default)` reads a setting.
    Keys: number_background (None, "on", "off"), number_on_clip ("on", "off"), number_place ("above" the arrow on the mark, or "beside" it),
    local_number (None, "none", "zero"), number_size ("small", "medium", "large")."""
    bg = setting("number_background", None)
    local = setting("local_number", None)
    size = setting("number_size", None) or "medium"
    return {
        "background": THEME_NUMBER_BACKGROUND.get(theme_name, False) if bg is None else bg == "on",
        "on_clip": (setting("number_on_clip", None) or "on") == "on",
        "place": setting("number_place", None) or "above",
        "local": THEME_LOCAL_NUMBER.get(theme_name, "none") if local is None else local,
        "size": SIZES.get(size, 1.0),
    }


def look_for(win) -> dict:
    """`number_look` for a window (its settings and its own theme); the theme's defaults for a widget outside any window."""
    settings = getattr(win, "_settings", None)
    theme = getattr(getattr(win, "theme", None), "name", "Basic Light")
    return number_look((lambda k, d=None: settings.get(k, d)) if settings is not None else (lambda k, d=None: d), theme)
