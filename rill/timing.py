"""The timings of the window: each is a number of milliseconds that a setting may give (Settings > Timing) and that a theme gives by default (settings30.THEME_DEFAULTS), with a plain value for a theme that says nothing. Read when they are needed, so a change takes effect at once."""

from __future__ import annotations

from . import settings30


def ms(key: str, settings: dict | None = None, theme: str | None = None) -> int:
    from . import theme as theme_module

    s = settings if settings is not None else theme_module.load_settings()
    name = theme or (theme_module.ACTIVE[0] or theme_module.load_theme())
    return int(settings30.value(s, key, name))


def of(widget, key: str) -> int:
    """A timing for a widget: the settings and the theme of the window it is in (the plain values for a widget outside any window)."""
    win = widget.window()
    theme = getattr(getattr(win, "theme", None), "name", None)
    return ms(key, getattr(win, "_settings", None), theme)
