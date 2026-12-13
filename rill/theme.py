"""Light/Dark/System skin, applied as a QPalette rather than a stylesheet so native widget chrome (scrollbars, checkboxes, the column view's own drawing) stays correct instead of being half-overridden. Also holds the other small persisted settings (currently just show_hidden), since one plain settings.yaml is simpler to find and hand-edit than several.
"""

from __future__ import annotations

from pathlib import Path

import yaml

_LOADER = getattr(yaml, "CSafeLoader", yaml.SafeLoader)  # libyaml's reader where there is one
from PySide6.QtGui import QColor, QPalette

THEMES = ("Basic Light", "Basic Dark", "Retro Light", "Retro Dark", "Neon", "Glass", "Marble", "Iceberg", "Ruby", "Panda", "Peacock", "Temple")


def _load_palettes() -> dict:
    """The shared theme data (assets/themes/palettes.json, a copy of shared/themes): colors, pictures and what each theme chooses by default."""
    import json

    from .resources import asset_path

    return json.loads(Path(asset_path("themes/palettes.json")).read_text(encoding="utf-8"))


PALETTES = _load_palettes()


# Selection colors of four themes that the shared file gives lighter than white letters read on (contrast under 4.5); Rill keeps its darker ones.
_SELECTION_KEEP = {"Neon": (190, 24, 160), "Glass": (30, 100, 200), "Iceberg": (40, 105, 190), "Ruby": (200, 40, 78)}


def _colors(name: str) -> dict:
    """window, base, text, highlight, highlighted_text and dim of a theme, as the arguments of _palette."""
    t = PALETTES["themes"][name]
    out = {k: tuple(t[k]) for k in ("window", "base", "text", "highlight", "highlighted_text", "dim")}
    out["highlight"] = _SELECTION_KEEP.get(name, out["highlight"])
    return out


def _under(name: str) -> QColor:
    return QColor(*PALETTES["themes"][name]["under"])


CASCADE_DIRECTIONS = ("ltr", "rtl", "ttb")
# Sort key -> QFileSystemModel column
SORT_COLUMNS = {"name": 0, "size": 1, "type": 2, "modified": 3}
# A theme's variants (sub-themes): The same colours, with other spacing and letters. Each theme names its own; the user may pick another.
VARIANTS = {
    "Compact": {"density": "compact", "font": "Nirmala UI Semilight", "font_size": 9},
    "Regular": {"density": "comfortable", "font": None, "font_size": None},
    "Spacious": {"density": "spacious", "font": None, "font_size": 10},
}
# How open folders along the path are marked, by theme (Layout can choose another): soft band, full highlight, a bar at the edge, or none.
THEME_TRAIL = {"Retro": "full", "Neon": "bar"}
# How a long folder name fits on a copy's row (Layout can choose another): shortened in the middle, at the end, scrolling, or in full.
THEME_FOLDER_FIT = {"Retro": "scroll", "Neon": "scroll"}
# A count past its place's limit (9999 in the status line, 999999 for copies): "plus" shows 9999+, "extend" the whole number (the field may overflow).
THEME_COUNT_CAP = {"Retro Light": "extend", "Retro Dark": "extend"}
# How long a finished copy's row stays, in seconds ("inf": until closed; 0: gone at once); a theme not named here keeps it 5 s.
THEME_DONE_STAY = {"Retro Light": "inf", "Retro Dark": "inf", "Neon": 2, "Iceberg": 8, "Peacock": 8, "Marble": 10}
# What the status line adds for several files chosen (Settings: status_totals): pages in all (PDFs), the latest change. A theme not named here shows both.
THEME_STATUS_TOTALS = {"Retro Light": ["pages"], "Retro Dark": ["pages"]}
# A theme's own file and folder pictures: a shipped pack, and a colour it is tinted toward (None: as drawn). A theme not named here uses the system's.
THEME_ICONS = {"Retro Light": ("flat", None), "Retro Dark": ("flat", None), "Ruby": ("flat", "#b0213b"), "Peacock": ("flat", "#0f6e6e"),
               "Iceberg": ("flat", "#3d7fc4"), "Panda": ("flat", "#3a3a3c"), "Neon": ("flat", "#ff2bd6"), "Temple": ("flat", "#7a4a22")}
# How round a theme's corners are (windows, tabs, panels), in pixels; Settings: corner_radius overrides it.
THEME_CORNERS = dict(PALETTES["corners"])
# A badge's motion under "Theme's own" (Settings > badge_motion): It tells a badge from a name's letters.
THEME_BADGE_MOTION = {"Basic Light": "pulse", "Basic Dark": "pulse", "Retro": "bounce", "Neon": "glow", "Glass": "glow",
                      "Marble": "pulse", "Iceberg": "glow", "Ruby": "glow", "Panda": "bounce", "Peacock": "glow", "Temple": "pulse"}
# The chevron each theme draws by default (Layout can choose another).
# The line between tabs: none where the tab's mark shows where it ends, faint where tabs are boxes.
THEME_DIVIDER = {"Basic Light": "faint", "Basic Dark": "faint", "Retro": "line", "Neon": "none", "Glass": "none",
                 "Marble": "faint", "Iceberg": "none", "Ruby": "faint", 
                 "Panda": "faint", "Peacock": "faint", "Temple": "faint"}
# The backing of New tab, New window and Clipboard (the tabs' own colour), where the bar behind them is a picture.
TAB_CHIP = dict(PALETTES["chip"])
# A rule for every theme: the part of a list with nothing in it looks unused (washed toward the window's colour, lighter in dark themes), so the items read as the live part.
def empty_wash(palette):
    from PySide6.QtGui import QColor

    base = QColor(palette.base().color())
    if base.lightness() < 128:
        # Dark lists: the window's own dark (as outside the tabs), so the empty part sinks back rather than turning grey.
        c = QColor(palette.window().color())
        c.setAlpha(170)
        return c
    # Light lists: grey enough to read as unused on any tint (pink, cream, blue); the items keep the list's own colour.
    return QColor(110, 110, 104, 92)


def paint_empty(widget, used_bottom: int, used_right: int | None = None) -> None:
    """Washes a view's empty part: below `used_bottom` (and right of `used_right`, for items flowing side by side)."""
    from PySide6.QtCore import QRect
    from PySide6.QtGui import QPainter

    vp = widget.viewport()
    r = vp.rect()
    area = QRect(r.left(), used_bottom, r.width(), r.bottom() - used_bottom + 1) if used_right is None else \
        QRect(used_right, r.top(), r.right() - used_right + 1, r.height())
    if area.width() <= 0 or area.height() <= 0:
        return
    p = QPainter(vp)
    p.fillRect(area, empty_wash(widget.palette()))
    p.end()


# Scroll bars in the themes drawn on a picture (the picture behind a plain scroll bar drew as black): their own quiet groove and handle.
_STONE_SCROLL = ("QScrollBar:vertical {{ background: {groove}; width: 10px; margin: 0; }}"
                 "QScrollBar:horizontal {{ background: {groove}; height: 10px; margin: 0; }}"
                 "QScrollBar::handle {{ background: {handle}; border-radius: 4px; min-height: 24px; min-width: 24px; margin: 1px; }}"
                 "QScrollBar::handle:hover {{ background: {hover}; }}"
                 "QScrollBar::add-line, QScrollBar::sub-line {{ width: 0; height: 0; }}"
                 "QScrollBar::add-page, QScrollBar::sub-page {{ background: transparent; }}"
                 "QAbstractScrollArea::corner {{ background: transparent; }}")
def chip_ink(theme: str):
    """Ink for what sits on the theme's backing: dark on a light one, light on a dark one (a rule for every theme). None where there is no backing."""
    import re

    from PySide6.QtGui import QColor

    chip = TAB_CHIP.get(theme)
    if not chip:
        return None
    m = re.match(r"rgba?\((\d+),\s*(\d+),\s*(\d+)", chip)
    c = QColor(*map(int, m.groups())) if m else QColor(chip)
    return QColor(24, 24, 24) if c.lightness() > 140 else QColor(246, 246, 240)


# Themes whose toolbar is a coloured bar: their icons' ink there.
TOOLBAR_INK = {}


def backing_css(theme: str) -> str:
    """Where a picture is behind them: the status line and the pane titles on the tabs' own colour, their text in the lists' ink."""
    chip = TAB_CHIP.get(theme)
    if not chip:
        return ""
    ink = chip_ink(theme)
    return (f"QWidget#statusArea {{ background: {chip}; border-radius: 4px; }}"
            f" QWidget#statusArea QLabel {{ color: {ink.name()}; }}"
            f" QDockWidget::title {{ background: {chip}; border-radius: 4px; }}"
            # Place's headings too, so they read over any picture.
            f" QLabel#placeHeading {{ background: {chip}; color: {ink.name()}; border-radius: 4px; padding: 1px 14px 1px 2px; }}")


# The toolbar's buttons under the pointer: a faint tint (never the colours turned over), a little larger, or nothing.
THEME_HOVER: dict = {}  # every theme tints; Enlarge is a choice (it nudges the toolbar)
HOVER_CSS = {
    "tint": " QToolBar QToolButton:hover, QMenuBar QToolButton:hover { background: rgba(128,128,128,0.16); border: none; border-radius: 5px; }"
            " QToolBar QToolButton:pressed, QMenuBar QToolButton:pressed { background: rgba(128,128,128,0.28); }",
    "enlarge": " QToolBar QToolButton:hover, QMenuBar QToolButton:hover { background: transparent; border: none; }",
    "none": " QToolBar QToolButton:hover, QMenuBar QToolButton:hover { background: transparent; border: none; }",
}


# How an open folder's chevron moves, by theme (still, pulse or turn).
THEME_MOTION = {"Neon": "pulse", "Peacock": "turn", "Ruby": "glitter", "Glass": "turn", "Iceberg": "turn"}
# The mark of a private window on its tabs and title, by theme (Settings > Layout > Private mark changes it): a mask or a hush.
THEME_PRIVATE_MARK = {"Basic Light": "🥷", "Basic Dark": "🥷", "Neon": "🥷", "Glass": "🤫", "Iceberg": "😷", "Ruby": "🤐", "Marble": "🎭", "Peacock": "🎭",
                      "Panda": "🙈", "Temple": "🤫", "Retro Light": "🕶", "Retro Dark": "🕶"}
# How a private window says so, by theme, in its title and on its tabs: "text" writes (Private), "icon" shows the emoji. Simple by default: one or the other, never both, always after the name. The basic and retro themes write it; the rest show the emoji (Peacock and Ruby write it on tabs, as their colours are already many).
_TEXT_THEMES = ("Basic Light", "Basic Dark", "Retro Light", "Retro Dark")
THEME_PRIVATE_TITLE = {name: "text" for name in _TEXT_THEMES}
THEME_PRIVATE_TAB = {name: "text" for name in _TEXT_THEMES + ("Peacock", "Ruby")}
PRIVATE_MARKS = ("🥷", "🎭", "😷", "🤫", "🤐", "🙈", "🕶", "🔒", "👁‍🗨")
# What "Theme's default" clears: every choice a theme makes unless told.
THEME_OWNED = ("variant", "arrow_shape", "trail", "chevron_motion", "tab_divider", "hover_effect", "folder_name_fit", "icon_pack")


THEME_CHEVRON = {"Peacock": "dot", "Retro": "triangle", "Neon": "chevron", "Glass": "chevron", "Iceberg": "chevron", "Ruby": "rounded", "Panda": "dot", "Temple": "rounded"}
THEME_VARIANT = {k: v.capitalize() for k, v in PALETTES["mode"].items()}
DEFAULTS: dict = {
    "theme": "Basic Light",
    "show_hidden": False,
    "cascade_direction": "ltr",
    "folder_icon_path": None,
    "bookmark_icon_path": None,
    "show_tooltips": True,
    "show_status_bar": True,
    "sort_by": "name",
    "sort_descending": False,
    "scrollbar_position": "bottom",
    "sidebar_position": "left",
    "band_lines": 4,
    "split_orientation": "side by side",
    "popups": "temporary",
    "button_style": "icon",
    "button_colors": "colorful",
    "status_window": "attached",
    "status_details": ["pages", "image size"],
    "tab_position": "top",
    "status_position": "bottom",
    "double_click_action": "open",
    "ask_in": "status line",
    "confirm_delete": False,
    "confirm_permanent": True,
    "confirm_close": True,
    "language": "en-US",
    "sounds": True,
    "sound_for": {},
    "menu_font": None,
    "menu_font_size": None,
    "on_clash": "ask",
    "icon_size": 16,
    "font": None,
    "clipboard_effect": "theme",
    "transfer_club": False,
    "split_on_choice": True,
    "corner_radius": None,  # how round the corners are, in pixels (0: square); None: the theme's own (THEME_CORNERS)
    "badge_place": "name",  # where a badge stands: name (between icon and name), icon (left of it) or after (right of the name)
    "badge_motion": "theme",  # a badge's effect: theme, halo, glow, pulse, bounce, glitter or none
    "bookmark_place": "end",  # the bookmark ribbon: end (of the row), after (the name), icon (left of it) or none
    "corners": "round",
    "background_effects": True,
    "icon_boost": None,  # brightness and contrast of the file and folder pictures, 50 to 200 (None: the theme's own)
    "background_strength": None,  # how strong a theme's picture behind the window is, 0 to 100 (None: the theme's own, quieter; Marble keeps its own)  # a theme's moving background (Peacock's sway; the glints of Ruby, Glass, Iceberg)
    "section_out": "panel",  # a section of Place moved out: panel (inside the window) or pane (docked or floating)  # the window's and the tabs' corners: round, small or square
    "done_rows": "while",  # a finished copy's row: stay, while (done_seconds, then gone) or vanish
    "done_seconds": 5,
    "done_fade": "fade",  # how it goes: fade or at once
    "row_appear": "fade",  # a new copy's row: fade (in) or at once
    "progress_bar_shown": True,  # the bar itself; its number: progress_label (none hides it) and progress_number (fraction or percent)
    "tab_buttons_shown": "hover",  # a tab's Move out and Close: shown on hover (as on a section of Place) or always  # two or more folders chosen: each further one opens in a branch, so the view splits  # two or more copies and moves summed up in one row (a click shows each)  # copying lights the clipboard button: theme, shimmer, glow, glitter or none
    "font_for": {},  # a font chosen per language: {"bn": {"family": ..., "size": ...}}
    "font_size": None,
    "background": None,
    "chevron_color": None,
    "chevron_open_color": None,
    "chevron_by_depth": False,
    "chevron_motion": None,
    "folder_name_fit": None,
    "folder_name_length": 22,
    "chevron_size": 1.0,
    "private_mark": None,        # a private window's mark on its tabs and title (None: the theme's; "" for none)
    "private_mark_place": "after",  # before or after the tab's name
    "private_style": None,       # beside the name: icon (the emoji), text ("(Private)") or both (None: the theme's, for the title and the tabs)
    "private_dates": None,       # the dates of a copy from a private window: None (the theme's), "unspecified", "fixed", "random", "copy"
    "private_date_fixed": "1985-06-15 12:00",  # "fixed": the date and time given (2001-02-03 04:05)
    "private_date_range": "1980s",  # "random": 1980s, 1990s, 2000s, year (the past 365 days) or from..to (2001-01-01..2001-12-31)
    # edition: remote
    "remote_mark": None,         # a remote tab's mark on its name and the title (None: the usual one; "" for none)
    "remote_mark_place": "after",  # before or after the tab's name
    "remote_style": None,        # text ("(Remote)"), icon (the emoji) or both (None: text)
    "number_background": None,   # the server number large and faint behind a list: None (off in every theme), "on", "off"
    "number_on_clip": "on",      # the server number on the clipboard mark of the toolbar, "on" or "off"
    "number_place": "above",     # on the mark "above" the arrow, or "beside" it in a button of its own
    "local_number": None,        # what a local place shows where a server shows its number: None (the theme's), "none", "zero"
    "number_size": "medium",     # "small", "medium" or "large", for the number on the mark and behind the list
    # edition: end
    "icon_style": "line",
    "arrow_shape": None,
    "progress_style": "theme",
    "settings_version": 2,  # raised when an old default is carried over (see load_settings)
    "click_middle": "tab",
    "click_ctrl": "branch",
    "wheel_ctrl": "zoom",
    "click_alt": "properties",
    "button_back": "back",
    "button_forward": "forward",
    "at_start": "last",
    "new_tab_opens": "same",
    "new_tab_folder": None,
    "closed_windows": [],
    "recent_max": 10,
    "recent_scope": "window",
    "badges_max": 4,
    "thumbnails": True,
    "page_count": True,
    "status_names": 0,
    "status_by_type": True,
    "trail": None,
    "name_pattern": "{name} ({n}){ext}",
    "transfer_detail": "folders",
    "tab_buttons": "follow",
    "tab_buttons_style": "row",
    "icon_pack": None,
    "address_overflow": "scroll",
    "session": None,
    "welcome_seen": False,
    "progress_fill": "gradient",
    "progress_reverse": False,
    "progress_label": "after",
    "progress_number": "fraction",  # percent (75 %) or fraction (3/4, stacked)
    "progress_effect": "none",
    "progress_color_a": None,
    "progress_color_b": None,
    "show_window": False,
    "density": "comfortable",
    "variant": None,
    "address_file": True,
    "rename_keeps_extension": True,
    "opacity": None,
    "place_expand": "in place",
    "show_place": True,
    "show_toolbar": True,
    "group_by": "none",
    "slider_orientation": "vertical",
    "hide_names": [],
    "toolbar_icon_size": None,
    "place_icon_size": None,
    "window_strip": "click",
    "tip_files": "newest",
    "show_icons": True,
    "folder_sizes": False,
    "preview_picture": None,
    "preview_text": None,
    "preview_document": None,
    "preview_other": "say",
    "detail_fields": ["size", "modified"],
    "admin_rights": "ask",       # administrator rights for one operation that failed for lack of rights: "ask" (each time) or "never" (no offer)
    "hover_effect": None,
    "tab_divider": None,
    "place_folded": [],
    "pattern": "",
    "details": "none",
    "status_shown": "always",
    "status_buttons": "hover",
    "show_status_line": True,
    "status_totals": None,
    "done_stay": None,
    "count_cap": None,
    "private_max_minutes": 0,
    "private_idle_minutes": 0,
    "shortcut_opens_target": True,
    "archive_opens_as_folder": True,
    "archive_ask_mb": 20,
    "show_menu_bar": True,
    "foreground": None,
    "hide_extensions": False,
}
from .settings30 import DEFAULTS as _DEFAULTS30, SECTIONS as _SECTIONS30  # noqa: E402

DEFAULTS.update(_DEFAULTS30)

DEFAULT_THEME = DEFAULTS["theme"]

# The settings file in sections, each key with a short note at its end (condensed: one line per setting, easy to change by hand).
SECTIONS: tuple = (
    ("Look", (
        ("theme", f"{', '.join(THEMES)}"),
        ("variant", "Compact, Regular or Spacious; null: The theme's own"),
        ("density", "compact, comfortable or spacious (the variant sets it)"),
        ("font", "family for names; null: The system's"),
        ("font_size", "points; null: The system's"),
        ("foreground", "text color, e.g. \"#202020\"; null: the theme's"),
        ("background", "list color; null: The theme's"),
        ("opacity", "window opacity in percent; null: Solid"),
        ("icon_size", "16 to 64 (Ctrl+Wheel)"),
        ("icon_style", "line (drawn for the theme) or system"),
        ("icon_pack", "folder of file and folder pictures; system: The system's; null: The theme's"),
        ("thumbnails", "pictures and PDFs shown as their icons"),
        ("arrow_shape", "chevron: Triangle, chevron, double, plus, dot; null: The theme's"),
        ("chevron_color", "closed folders' chevron; null: The text color"),
        ("chevron_open_color", "open folder's chevron; null: The highlight"),
        ("chevron_by_depth", "a hue per column"),
        ("chevron_motion", "open folder's chevron: Still, pulse, turn or glitter (empty: Theme's)"),
        ("folder_name_fit", "a copy's folder names when long: middle, end, scroll or full (empty: Theme's)"),
        ("folder_name_length", "letters of a folder name shown on a copy's row"),
        ("trail", "open folders on the path: Soft, full, bar, none; null: The theme's"),
        ("folder_icon_path", "PNG for the window icon; null: Rill's"),
        ("bookmark_icon_path", "PNG for the bookmark icon; null: Rill's"),
    )),
    ("Layout", (
        ("cascade_direction", "ltr, rtl or ttb"),
        ("band_lines", "rows per folder, top to bottom (2 to 12)"),
        ("scrollbar_position", "top or bottom"),
        ("sidebar_position", "Place: Left, right, top or bottom"),
        ("tab_position", "top, bottom, left or right"),
        ("tab_buttons", "follow (after the last tab) or end (always in view)"),
        ("tab_buttons_style", "row (side by side) or one (the others on hover)"),
        ("status_position", "bottom or top"),
        ("shortcut_opens_target", "a shortcut opened: where it points, in a new tab (false: its own program)"),
        ("archive_ask_mb", "an archive larger than this (MB) is asked about before it is unpacked"),
        ("archive_opens_as_folder", "an archive opened: unpacked in a temporary place and shown as a folder in a new tab"),
        ("private_max_minutes", "a private window closes after this many minutes open (0: never); a minute before, it asks"),
        ("private_idle_minutes", "a private window closes after this many minutes without use (0: never)"),
        ("count_cap", "a count past its limit (9999 status line, 999999 copies): plus (9999+) or extend (whole number); null: The theme's"),
        ("done_stay", "a finished copy's row stays: seconds, inf (until closed) or 0 (gone at once); null: The theme's"),
        ("status_totals", "several files chosen: [pages, latest] (pages in all, the latest change); empty list: none; null: The theme's"),
        ("status_buttons", "the status line's own window and close buttons: hover (shown with the pointer over it), always or never"),
        ("status_shown", "always, needed, never (questions and copies only) or questions (questions only; copies run unseen)"),
        ("address_overflow", "scroll or collapse (into the « list)"),
        ("address_file", "a chosen file's name in the address bar too"),
        ("transfer_detail", "copy rows: Folders (from and to) or short"),
        ("details", "size and date: None, beside or below the name"),
        ("place_expand", "Place folders: In place or beside"),
    )),
    ("Show", (
        ("show_hidden", "hidden items"),
        ("hide_extensions", "names without their extension"),
        ("show_tooltips", "size and date when the pointer rests on an item"),
        ("show_status_bar", "the counts in the status line"),
        ("show_place", "the Place pane"),
        ("show_toolbar", "the toolbar"),
        ("show_menu_bar", "the menu bar (Ctrl+M)"),
        ("show_window", "the Window section (other programs)"),
    )),
    ("Order", (
        ("sort_by", "name, modified, size or type (folders first)"),
        ("sort_descending", "Z to A, newest or largest first"),
        ("tab_divider", "the line between tabs: None, faint or line (empty: The theme's)"),
        ("hover_effect", "toolbar buttons under pointer: Tint, enlarge or none (empty: Theme's)"),
        ("admin_rights", "administrator rights for one operation that failed for lack of rights: Ask each time or never offer"),
        ("detail_fields", "what Details shows: Size, modified, created, type, pages, author"),
        ("folder_sizes", "folder size in Details (reads everything inside)"),
        ("preview_picture", "types File preview shows as picture (empty: Png jpg gif ...)"),
        ("preview_text", "types shown as text (empty: Txt md csv ...)"),
        ("preview_document", "types shown page by page (empty: Pdf)"),
        ("preview_other", "other files: Say (No preview) or nothing"),
        ("show_icons", "icons beside names (false: Names only)"),
        ("tip_files", "Place tooltip lists newest, largest or no files"),
        ("window_strip", "other programs' windows beside status counts: Click, double or off"),
        ("toolbar_icon_size", "toolbar icon size in pixels (empty: 24)"),
        ("place_icon_size", "Place icon size in pixels (empty: 16)"),
        ("hide_names", "names and types hidden (wildcards: *.log, temp*)"),
        ("status_details", "What the status line tells of one file (each costs a little reading): pages (PDF), image size, characters (text), words (Markdown)"),
        ("button_colors", "Alright and Cancel: colorful (a green tick, a red cross, in the theme's manner) or theme (its ink alone)"),
        ("status_window", "The status line: attached (in the window), window (its own), or headless (its own, without a title bar)"),
        ("button_style", "Alright and Cancel as an icon (a tick, a cross; the word in the tooltip), text, or both"),
        ("popups", "temporary (Search closes on a click elsewhere, a finished copy's row goes) or permanent (Search is a window with a title bar and its folder; finished rows stay until closed)"),
        ("split_orientation", "a split tab's two views: Side by side, or one over the other"),
        ("slider_orientation", "icon size sliders: Vertical (as the wheel turns) or horizontal"),
        ("place_folded", "sections of Place folded to their headings"),
        ("group_by", "none, type, size, modified, bookmark or regex (the pattern)"),
        ("pattern", "a regular expression for Sorting and Grouping by Pattern (its first bracketed part decides)"),
    )),
    ("Mouse", (
        ("double_click_action", "on a file: Open or properties"),
        ("click_middle", "on a folder: Tab, branch, properties or none"),
        ("click_ctrl", "on a folder: Tab, branch, properties or none"),
        ("click_alt", "on an item: Properties or none"),
        ("wheel_ctrl", "zoom or none"),
        ("button_back", "back, forward or none"),
        ("button_forward", "forward, back or none"),
    )),
    ("Behavior", (
        ("at_start", "last (tabs from last time) or home"),
        ("new_tab_opens", "a new tab opens: same (this tab's folder), home, drives, or folder (new_tab_folder)"),
        ("closed_windows", "windows closed lately (their tabs' folders), for Reopening closed window after a restart"),
        ("new_tab_folder", "the folder a new tab opens when new_tab_opens is folder"),
        ("ask_in", "status line or dialogs"),
        ("on_clash", "a name taken: Ask, replace, skip, newer, larger or both"),
        ("confirm_delete", "ask before Move to Recycle Bin"),
        ("confirm_permanent", "ask before Delete permanently"),
        ("confirm_close", "ask before closing a window of several tabs"),
        ("rename_keeps_extension", "Rename selects the name, not the extension"),
        ("name_pattern", "duplicate names: {name} {ext} {n}"),
        ("recent_max", "folders Recent keeps"),
        ("recent_scope", "window (each window its own Recent) or shared"),
        ("badges_max", "bookmark badges drawn beside a name before +more"),
        ("page_count", "a PDF's pages in the status line"),
        ("status_names", "names in the status line for at most this many chosen items (0: Never, a count)"),
        ("status_by_type", "count chosen files by type (2 files: 1 PDF, 1 PNG)"),
        ("sounds", "Sounds on or off"),
        ("menu_font", "The menus' font (null: the window's)"),
        ("menu_font_size", "The menus' font size in points (null: the window's)"),
        ("sound_for", "An action's own tone, by action (done, delete, erase, new, pin, error, open, close, ask): Chime, Swish, Crunch, Pop, Tick, Buzz, Rise, Fall, Ding-dong, None"),
        ("language", "en-US"),
    )),
    ("Progress bar", (
        ("progress_style", "theme (the theme's own scene), bar, ring, hourglass or percent"),
        ("progress_fill", "gradient or rainbow"),
        ("progress_reverse", "rainbow from violet to red"),
        ("progress_label", "after, before, inside or none"),
        ("progress_effect", "none, bubbles, glitter or smoke"),
        ("progress_color_a", "start color; null: The theme's"),
        ("progress_color_b", "end color; null: The theme's"),
    )),
    ("Kept by Rill", (
        ("session", "tabs open at the last close"),
        ("welcome_seen", "the welcome page was shown once"),
    )),
)
SECTIONS = SECTIONS + _SECTIONS30
_COMMENTS: dict = {k: note for _title, keys in SECTIONS for k, note in keys}


def _known(key: str) -> bool:
    """A setting the app keeps: One with a default, or a pane switch (show_<section>)."""
    return key in DEFAULTS or key.startswith("show_")


def _dump_commented(data: dict) -> str:
    """The settings as YAML in sections, one line per key, each with its note after it; keys without a section (a pane's show_<name>) last."""
    lines = ["# Rill settings: edit by hand if you like; Rill keeps its own notes here.", ""]
    placed = set()

    def one(key):
        value = yaml.safe_dump({key: data[key]}, sort_keys=False, default_flow_style=True, width=10_000).strip()
        value = value[1:-1] if value.startswith("{") and value.endswith("}") else value
        note = _COMMENTS.get(key)
        return f"{value}  # {note}" if note else value

    for title, keys in SECTIONS:
        present = [k for k, _ in keys if k in data]
        if not present:
            continue
        lines.append(f"# -- {title} --")
        lines += [one(k) for k in present]
        lines.append("")
        placed.update(present)
    rest = sorted(k for k in data if k not in placed)
    if rest:
        lines.append("# -- Sections and panes shown --")
        lines += [one(k) for k in rest]
    return "\n".join(lines).rstrip() + "\n"


def _dark_palette() -> QPalette:
    palette = QPalette()
    window = QColor(45, 45, 48)
    base = QColor(24, 24, 24)
    text = QColor(245, 245, 245)
    highlight = QColor(32, 112, 200)

    palette.setColor(QPalette.Window, window)
    palette.setColor(QPalette.WindowText, text)
    palette.setColor(QPalette.Base, base)
    palette.setColor(QPalette.AlternateBase, window)
    palette.setColor(QPalette.ToolTipBase, text)
    palette.setColor(QPalette.ToolTipText, base)  # dark letters on the light tip
    palette.setColor(QPalette.Text, text)
    palette.setColor(QPalette.Button, window)
    palette.setColor(QPalette.ButtonText, text)
    palette.setColor(QPalette.BrightText, QColor(255, 80, 80))
    palette.setColor(QPalette.Highlight, highlight)
    palette.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(150, 150, 150))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(150, 150, 150))
    palette.setColor(QPalette.PlaceholderText, QColor(170, 170, 170))
    palette.setColor(QPalette.Link, QColor(100, 170, 255))
    return palette


def _palette(window, base, text, highlight, highlighted_text=(255, 255, 255), dim=(140, 140, 140)) -> QPalette:
    p = QPalette()
    w, b, t, h = (QColor(*c) for c in (window, base, text, highlight))
    for role, c in ((QPalette.Window, w), (QPalette.WindowText, t), (QPalette.Base, b), (QPalette.AlternateBase, w),
                    (QPalette.ToolTipBase, b), (QPalette.ToolTipText, t), (QPalette.Text, t), (QPalette.Button, w),
                    (QPalette.ButtonText, t), (QPalette.Highlight, h), (QPalette.HighlightedText, QColor(*highlighted_text))):
        p.setColor(role, c)
    p.setColor(QPalette.Disabled, QPalette.Text, QColor(*dim))
    p.setColor(QPalette.Disabled, QPalette.WindowText, QColor(*dim))
    p.setColor(QPalette.PlaceholderText, QColor(*dim))
    return p


def _retro_palette() -> QPalette:
    """Retro: The grey and navy of late-1990s desktops."""
    return _palette(**_colors("Retro Light"))


def _retro_dark_palette() -> QPalette:
    """Retro Dark: The same square, bevelled keys in charcoal, light letters, a deep blue selection."""
    return _palette(**_colors("Retro Dark"))


def _neon_palette() -> QPalette:
    """Neon: Near black, with magenta selection and cyan links."""
    p = _palette(**_colors("Neon"))
    p.setColor(QPalette.Link, QColor(0, 240, 255))
    p.setColor(QPalette.Mid, QColor(90, 60, 140))
    return p


def _marble_palette() -> QPalette:
    """Marble: White stone with grey veins behind everything; the lists a little see-through, so the stone shows."""
    from PySide6.QtGui import QBrush, QPixmap

    from .resources import asset_path

    p = _palette(**_colors("Marble"))
    from PySide6.QtGui import QPainter

    stone = QPixmap(asset_path("themes/marble.png"))
    if not stone.isNull():
        # Behind text the veins are softened: The stone at two-thirds strength.
        soft = QPixmap(stone.size())
        soft.fill(_under("Marble"))
        pp = QPainter(soft)
        own = load_settings().get("background_strength")
        pp.setOpacity(0.55 if own is None else max(0, min(100, int(own))) / 100)
        pp.drawPixmap(0, 0, stone)
        pp.end()
        stone = soft
    if not stone.isNull():
        p.setBrush(QPalette.Window, QBrush(stone))
        p.setBrush(QPalette.Button, QBrush(stone))
    p.setColor(QPalette.Base, QColor(255, 255, 255, 205))
    return p


# How strongly a picture theme's background shows (percent, Settings > Look > Picture strength); a theme not named here shows it at 60. Peacock's feathers are busy, so they are fainter behind the lists.
THEME_PICTURE_STRENGTH = {"Peacock": 45}


def picture_strength(theme_name: str) -> int:
    return THEME_PICTURE_STRENGTH.get(theme_name, 60)


def _stone(name: str, fade: float, under: QColor):
    from PySide6.QtGui import QBrush, QPainter, QPixmap

    from .resources import asset_path

    stone = QPixmap(asset_path(name))
    if stone.isNull():
        return None
    soft = QPixmap(stone.size())
    soft.fill(under)
    pp = QPainter(soft)
    # The picture is quieter than drawn (six tenths by default), and Settings: background_strength (0 to 100) moves it either way.
    strength = load_settings().get("background_strength")
    if strength is None:
        strength = picture_strength(Path(name).stem.capitalize())  # the theme's own
    pp.setOpacity(fade * max(0, min(100, int(strength))) / 100)
    pp.drawPixmap(0, 0, stone)
    pp.end()
    return QBrush(soft)



def _iceberg_palette() -> QPalette:
    """Iceberg: Blue-white ice, broken in jagged planes; glints at the corners."""
    p = _palette(**_colors("Iceberg"))
    brush = _stone("themes/iceberg.png", 0.9, _under("Iceberg"))
    if brush:
        p.setBrush(QPalette.Window, brush)
        p.setBrush(QPalette.Button, brush)
    p.setColor(QPalette.Base, QColor(255, 255, 255, 220))
    return p


def _ruby_palette() -> QPalette:
    """Ruby: Deep red cut crystal behind wine-dark lists; rose selection."""
    p = _palette(**_colors("Ruby"))
    brush = _stone("themes/ruby.png", 0.9, _under("Ruby"))
    if brush:
        p.setBrush(QPalette.Window, brush)
        p.setBrush(QPalette.Button, brush)
    p.setColor(QPalette.Base, QColor(34, 6, 12, 205))
    return p


def _panda_palette() -> QPalette:
    """Panda: White fur with black patches; black for what is chosen."""
    p = _palette(**_colors("Panda"))
    brush = _stone("themes/panda.png", 0.9, _under("Panda"))
    if brush:
        p.setBrush(QPalette.Window, brush)
        p.setBrush(QPalette.Button, brush)
    p.setColor(QPalette.Base, QColor(252, 252, 250, 225))
    p.setColor(QPalette.HighlightedText, QColor(250, 250, 248))
    return p



def _peacock_palette() -> QPalette:
    """Peacock: Deep teal, feather eyes behind the lists, gold selection."""
    p = _palette(**_colors("Peacock"))
    brush = _stone("themes/peacock.png", 1.0, _under("Peacock"))
    if brush:
        p.setBrush(QPalette.Window, brush)
        p.setBrush(QPalette.Button, brush)
    p.setColor(QPalette.Base, QColor(8, 30, 36, 130))  # see-through enough for the feathers behind the cascade
    return p


def _temple_palette() -> QPalette:
    """Temple: A carved temple tower (photograph, toned down); ivory lists with dark text, a terracotta selection."""
    p = _palette(**_colors("Temple"))
    brush = _stone("themes/temple.png", 1.0, _under("Temple"))
    if brush:
        p.setBrush(QPalette.Window, brush)
        p.setBrush(QPalette.Button, brush)
    p.setColor(QPalette.Base, QColor(251, 246, 234))  # solid ivory: no picture behind the names
    return p


def _glass_palette() -> QPalette:
    """Glass: Pale and see-through, over the system's blurred backdrop."""
    # Frosted: Pale blue-white panes (the window itself is made a little see-through when this theme is chosen).
    return _palette(**_colors("Glass"))


# Extra drawing for a theme beyond its colors.
THEME_CSS = {
    "Retro": (
        # Raised grey keys lit from the top left, sunk when pressed; square corners, as on late-1990s desktops.
        "QToolBar { background: #d4d0c8; border: none; border-bottom: 1px solid #808080; }"
        "QToolBar QToolButton { border: 2px solid transparent; border-radius: 0px; padding: 1px; }"
        "QToolBar QToolButton:hover { border: 2px outset #dfdfdf; }"
        "QToolBar QToolButton:pressed, QToolBar QToolButton:checked { border: 2px inset #808080; background: #c8c4bc; }"
        "QPushButton { background: #d4d0c8; border: 2px outset #dfdfdf; border-radius: 0px; padding: 3px 12px; color: #000; }"
        "QPushButton:pressed { border: 2px inset #808080; }"
        "QTabBar::tab { background: #d4d0c8; border: 2px outset #dfdfdf; border-bottom: none; border-radius: 0px;"
        " padding: 3px 9px; margin-right: 1px; color: #000; }"
        "QTabBar::tab:selected { background: #e4e1da; margin-top: -2px; }"
        "QLineEdit { background: #ffffff; border: 2px inset #808080; border-radius: 0px; color: #000; }"
        "QMenuBar { background: #d4d0c8; }"
    ),
    "Glass": (
        # A sheen across the bars, as light on a glass pane.
        "QToolBar, QMenuBar { border: none; background: qlineargradient(x1:0, y1:0, x2:0, y2:1,"
        " stop:0 rgba(255,255,255,0.85), stop:0.48 rgba(255,255,255,0.45), stop:0.52 rgba(255,255,255,0.28), stop:1 rgba(255,255,255,0.4)); }"
        "QTabBar::tab { background: rgba(255,255,255,0.35); border: 1px solid rgba(255,255,255,0.7); border-radius: 6px; padding: 5px 10px; margin: 2px; }"
        "QTabBar::tab:selected { background: rgba(255,255,255,0.75); }"
        "QListView, QTreeView { background: qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #fbfdff, stop:0.5 #eef5fd, stop:1 #f7fbff);"
        " border: 1px solid rgba(255,255,255,0.9); border-radius: 4px; }"
        "QDockWidget::title { background: qlineargradient(x1:0, y1:0, x2:0, y2:1, stop:0 #ffffff, stop:1 #dce8f5); }"
        # Menus as frosted glass: the window behind shows through.
        "QMenu { background: rgba(236,244,253,0.74); border: 1px solid rgba(255,255,255,0.95); border-radius: 8px; padding: 4px; }"
        "QMenu::item { background: transparent; padding: 4px 22px 4px 8px; border-radius: 5px; }"
        "QMenu::item:selected { background: rgba(40,120,220,0.32); color: #0b2440; }"
        "QScrollBar:vertical { background: rgba(255,255,255,0.35); width: 10px; margin: 0; }"
        "QScrollBar:horizontal { background: rgba(255,255,255,0.35); height: 10px; margin: 0; }"
        "QScrollBar::handle { background: rgba(40,120,220,0.4); border: 1px solid rgba(255,255,255,0.8); border-radius: 4px; min-height: 24px; min-width: 24px; }"
        "QScrollBar::handle:hover { background: rgba(40,120,220,0.6); }"
        "QScrollBar::add-line, QScrollBar::sub-line { width: 0; height: 0; }"
        "QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }"
    ),
    "Peacock": (
        # The toolbar in the colours of the neck: cobalt shading into teal.
        "QToolBar, QMenuBar { border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:0,"
        " stop:0 #123c9c, stop:0.45 #0d5fa6, stop:0.75 #0b8a8a, stop:1 #2a7d4f); color: #f0f6f2; }"
        "QMenuBar::item { background: transparent; color: #f0f6f2; }"
        "QListView, QTreeView { background: rgba(8,30,36,0.45); border: 1px solid rgba(201,162,39,0.55); }"  # the feathers show through
        "QTabBar::tab { background: rgba(14,70,90,0.85); color: #e8f4ee; border: 1px solid rgba(201,162,39,0.6); border-bottom: none;"
        " border-top-left-radius: 6px; border-top-right-radius: 6px; padding: 5px 10px; }"
        "QTabBar::tab:selected { background: rgba(12,100,110,0.95); }"
        # The status line on a calm band, so its words read over the feathers.
        "StatusArea { background: rgba(8,30,36,0.9); border-top: 1px solid rgba(201,162,39,0.45); }"
        "StatusArea QLabel, StatusArea QLabel#counts { color: #cfe3da; }"
        "QMenu { background: #0c2a30; border: 1px solid rgba(201,162,39,0.6); }"
        "QMenu::item:selected { background: rgba(201,162,39,0.85); color: #14140a; }"
    ),
    "Ruby": (
        "QListView, QTreeView { background: rgba(34,6,12,0.8); border: 1px solid rgba(255,140,160,0.35); border-radius: 3px; color: #f8e8ea; }"
        "QToolBar, QMenuBar { border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
        " stop:0 rgba(120,16,34,0.75), stop:0.48 rgba(80,10,24,0.7), stop:0.5 rgba(160,40,64,0.75), stop:1 rgba(70,8,20,0.7)); }"
        "QMenuBar::item { background: transparent; color: #f8e8ea; }"
        "QTabBar::tab { background: rgba(70,10,22,0.85); color: #f8e8ea; border: 1px solid rgba(255,140,160,0.35); border-bottom: none;"
        " border-top-left-radius: 4px; border-top-right-radius: 4px; padding: 5px 10px; }"
        "QTabBar::tab:selected { background: rgba(120,18,40,0.95); }"
        "QMenu { background: #2a060c; color: #f8e8ea; }"
        + _STONE_SCROLL.format(groove="rgba(40,8,14,0.6)", handle="rgba(255,140,160,0.45)", hover="rgba(255,111,138,0.8)")
    ),
    "Panda": (
        "QListView, QTreeView { background: rgba(252,252,250,0.9); border: 1px solid rgba(20,20,22,0.35); border-radius: 8px; color: #141416; }"
        "QToolBar, QMenuBar { border: none; background: rgba(250,250,248,0.55); }"
        "QMenuBar::item { background: transparent; color: #141416; }"
        "QTabBar::tab { background: rgba(250,250,248,0.85); color: #141416; border: 1px solid rgba(20,20,22,0.3); border-bottom: none;"
        " border-top-left-radius: 10px; border-top-right-radius: 10px; padding: 5px 10px; }"
        "QTabBar::tab:selected { background: #ffffff; }"
        "QMenu { background: #fbfbf9; color: #141416; }"
        "QMenu::item:selected { background: #1a1a1c; color: #fafaf8; }"
        + _STONE_SCROLL.format(groove="rgba(250,250,248,0.5)", handle="rgba(20,20,22,0.45)", hover="rgba(20,20,22,0.8)")
    ),
    "Temple": (
        "QListView, QTreeView { background: #fbf6ea; border: 1px solid rgba(110,78,44,0.7); border-radius: 3px; color: #2e2014; }"
        "QToolBar, QMenuBar { border: none; background: rgba(251,246,234,0.88); }"
        "QMenuBar::item { background: transparent; color: #2e2014; }"
        "QTabBar::tab { background: rgba(251,246,234,0.88); color: #2e2014; border: 1px solid rgba(110,78,44,0.7); border-bottom: none;"
        " border-top-left-radius: 5px; border-top-right-radius: 5px; padding: 5px 10px; }"
        "QTabBar::tab:selected { background: #fffaf0; }"
        "QMenu { background: #fbf6ea; color: #2e2014; border: 1px solid rgba(110,78,44,0.7); }"
        "QMenu::item:selected { background: #964a26; color: #fffaf0; }"
        + _STONE_SCROLL.format(groove="rgba(251,246,234,0.6)", handle="rgba(110,78,44,0.55)", hover="rgba(150,74,38,0.85)")
    ),
    "Iceberg": (
        "QListView, QTreeView { background: rgba(255,255,255,0.88); border: 1px solid rgba(120,170,225,0.9); border-radius: 3px; }"
        "QToolBar, QMenuBar { border: none; background: qlineargradient(x1:0, y1:0, x2:1, y2:1,"
        " stop:0 rgba(255,255,255,0.9), stop:0.45 rgba(205,226,250,0.7), stop:0.5 rgba(255,255,255,0.95), stop:1 rgba(190,215,245,0.7)); }"
        "QTabBar::tab { background: rgba(255,255,255,0.7); border: 1px solid rgba(120,170,225,0.9); border-bottom: none;"
        " border-top-left-radius: 4px; border-top-right-radius: 4px; padding: 5px 10px; }"
        "QTabBar::tab:selected { background: #ffffff; }"
        "QMenu { background: #f5f9fd; color: #1c2430; }"
        + _STONE_SCROLL.format(groove="rgba(255,255,255,0.5)", handle="rgba(120,160,200,0.55)", hover="rgba(90,160,230,0.8)")
    ),
    "Marble": (
        "QListView, QTreeView { background: rgba(255,255,255,0.86); border: 1px solid rgba(160,155,150,0.6); }"
        "QToolBar, QMenuBar { background: rgba(255,255,255,0.6); border: none; }"
        "QTabBar::tab { background: rgba(255,255,255,0.6); border: 1px solid rgba(160,155,150,0.7); border-bottom: none;"
        " border-top-left-radius: 4px; border-top-right-radius: 4px; padding: 5px 10px; }"
        "QTabBar::tab:selected { background: rgba(255,255,255,0.92); }"
        "QMenu { background: #f6f3ee; color: #2a2622; }"
        + _STONE_SCROLL.format(groove="rgba(255,255,255,0.5)", handle="rgba(140,132,124,0.55)", hover="rgba(120,110,100,0.8)")
    ),
}


def _light_palette() -> QPalette:
    # Qt's own "standard" palette follows the OS theme (including Windows dark mode) rather than giving a guaranteed-light one, so "Basic Light" needs its own explicit palette the same way "Basic Dark" has one.
    palette = QPalette()
    window = QColor(240, 240, 240)
    base = QColor(255, 255, 255)
    text = QColor(20, 20, 20)
    highlight = QColor(32, 112, 200)

    palette.setColor(QPalette.Window, window)
    palette.setColor(QPalette.WindowText, text)
    palette.setColor(QPalette.Base, base)
    palette.setColor(QPalette.AlternateBase, window)
    palette.setColor(QPalette.ToolTipBase, base)
    palette.setColor(QPalette.ToolTipText, text)
    palette.setColor(QPalette.Text, text)
    palette.setColor(QPalette.Button, window)
    palette.setColor(QPalette.ButtonText, text)
    palette.setColor(QPalette.BrightText, QColor(200, 0, 0))
    palette.setColor(QPalette.Highlight, highlight)
    palette.setColor(QPalette.HighlightedText, QColor(255, 255, 255))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(140, 140, 140))
    palette.setColor(QPalette.Disabled, QPalette.WindowText, QColor(140, 140, 140))
    return palette


def _keep_selection_visible(palette: QPalette) -> QPalette:
    """Shows the selected folder in the full highlight color even when its column does not have keyboard focus (Qt otherwise fades it to grey)."""
    for role in (QPalette.Highlight, QPalette.HighlightedText):
        palette.setColor(QPalette.Inactive, role, palette.color(QPalette.Active, role))
    return palette


# Keeps a selected row in the full highlight color.
_SELECTION_CSS = ("QListView::item:selected { background: palette(highlight); color: palette(highlighted-text); }"
                  # Compact menu bar: the names close together.
                  " QMenuBar::item { padding: 3px 7px; }"
                  # Separators faint: they group, they do not draw the eye.
                  # The tab in front: Bold in every theme (each theme adds its mark).
                  " QTabBar::tab:selected { font-weight: 600; }"
                  # Menus drawn by the style sheet in every theme (so their marks are the theme's, not the built-in boxes).
                  " QFrame#searchPopup { background: palette(base); border: 1px solid rgba(128, 128, 128, 0.45); }"
                  " QMenu { background: palette(window); border: 1px solid rgba(128, 128, 128, 0.45); padding: 3px; }"
                  " QMenu::item { padding: 4px 22px 4px 8px; background: transparent; }"
                  " QMenu::item:selected { background: palette(highlight); color: palette(highlighted-text); }"
                  " QMenu::item:disabled { color: palette(placeholder-text); }"
                  " QLabel#counts { color: palette(placeholder-text); }"
                  " QToolBar::separator { width: 1px; height: 1px; background: rgba(128, 128, 128, 0.35); margin: 6px 5px; }"
                  " QMenu::separator { height: 1px; background: rgba(128, 128, 128, 0.3); margin: 3px 8px; }")


# Retro Dark: Retro's drawing in charcoal (the light bevel, the dark bevel and the faces turned dark).
RETRO_DARK_COLORS = (("#000000", "#e8e8e8"), ("#ffffff", "#202020"), ("#d4d0c8", "#3c3c3c"), ("#dfdfdf", "#6a6a6a"), ("#808080", "#161616"),
                     ("#c8c4bc", "#2e2e2e"), ("#e4e1da", "#4a4a4a"), ("#e0ddd6", "#4a4a4a"), ("#000;", "#e8e8e8;"))


def retro_dark(css: str) -> str:
    for a, b in RETRO_DARK_COLORS:
        css = css.replace(a, b)
    return css


THEME_CSS["Retro Light"] = THEME_CSS["Retro"]
THEME_CSS["Retro Dark"] = retro_dark(THEME_CSS["Retro"])
for _d in (THEME_TRAIL, THEME_BADGE_MOTION, THEME_DIVIDER, THEME_CHEVRON, THEME_FOLDER_FIT):
    if "Retro" in _d:
        _d["Retro Light"] = _d["Retro Dark"] = _d["Retro"]

# The selected tab's mark: A bar in the theme's accent along its open edge.
TAB_MARK = {"Ruby": "#ff6f8a", "Panda": "#1a1a1c", "Peacock": "#e0b62e", "Temple": "#a0522d", "Neon": "#ff2bd6", "Glass": "#2878dc", "Iceberg": "#5aa0e6",
            "Marble": "#786e64", "Retro": "#0a246a", "Retro Light": "#0a246a", "Retro Dark": "#5b86ff", "Basic Light": "#2a82da", "Basic Dark": "#2a82da", "(System)": "#2a82da"}


_CURRENT = ["Basic Light"]
_MENU_FILTER: list = []


def _glass_menus(app) -> None:
    """Glass menus are see-through: Each menu's window allows transparency, set as the menu is first prepared (before it has a window of its own)."""
    if _MENU_FILTER:
        return
    from PySide6.QtCore import QEvent, QObject, Qt
    from PySide6.QtWidgets import QMenu

    class _Filter(QObject):
        def eventFilter(self, obj, event):
            if event.type() == QEvent.Polish and isinstance(obj, QMenu) and load_theme() == "Glass" and not obj.property("glass"):
                obj.setProperty("glass", True)
                obj.setAttribute(Qt.WA_TranslucentBackground, True)
                obj.setWindowFlags(obj.windowFlags() | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
            return False

    f = _Filter(app)
    app.installEventFilter(f)
    _MENU_FILTER.append(f)


def done_stay(setting) -> object:
    """How long a finished copy's row stays: one's own choice, else what older settings said (done_rows, done_seconds), else the theme's."""
    own = setting("done_stay", None)
    if own is not None:
        return own
    old = setting("done_rows", "while")
    if old == "stay":
        return "inf"
    if old == "vanish":
        return 0
    if setting("done_seconds", 5) not in (5, None):
        return setting("done_seconds", 5)
    return THEME_DONE_STAY.get(load_theme(), 5)


class Theme:
    """The look one window wears: its name, palette and style sheet (a window holds its own, so windows may differ)."""

    def __init__(self, name: str) -> None:
        self.name = name
        self.palette = None
        self.sheet = ""


ACTIVE: list = [None]  # the name of the theme of the window being handled or painted (None: no window yet, the saved one)
ACTIVE_WINDOW: list = [None]


def activate(win) -> None:
    """The theme-bound state of the program (chevron, bookmark mark, badge motion, progress, trail) set for `win`, until another window is handled."""
    if ACTIVE_WINDOW[0] is win:
        return
    ACTIVE_WINDOW[0] = win
    ACTIVE[0] = win.theme.name
    win._theme_globals()


def last_theme(path: Path | None = None) -> str:
    """The theme chosen last, which a new window starts with."""
    return load_settings(path)["theme"]


def apply_theme(app, name: str, defer_sheet: bool = False, window=None) -> None:
    """The theme on the application (no window yet) or on `window` alone: its sheet and palette are the window's own."""
    _CURRENT[0] = name
    _glass_menus(app)
    mark = TAB_MARK.get(name, "#2a82da")
    _hover = load_settings().get("hover_effect") or THEME_HOVER.get(name, "tint")
    sheet = (" QMenuBar { border: none; }"  # no line below the menu bar (the items, drawn over it, cut it)
             + _SELECTION_CSS + HOVER_CSS.get(_hover, HOVER_CSS["tint"]) + THEME_CSS.get(name, "") +
             f" QTabBar::tab:selected:top {{ border-bottom: 3px solid {mark}; }}"
             f" QTabBar::tab:selected:bottom {{ border-top: 3px solid {mark}; }}"
             f" QTabBar::tab:selected:left {{ border-right: 3px solid {mark}; }}"
             f" QTabBar::tab:selected:right {{ border-left: 3px solid {mark}; }}")
    if window is not None:
        _apply_to_window(app, window, name, sheet, defer_sheet)
        return
    # The window's own part (its arrows) stays; each change of the sheet restyles every widget, so an unchanged one is not set again.
    old = app.styleSheet()
    if "/*arrows*/" in old:
        sheet += "/*arrows*/" + old.split("/*arrows*/", 1)[1]
    if defer_sheet:
        # The window sets it together with its own part (the arrows) right after: one restyle of every widget, not two.
        app.setProperty("rill_theme_sheet", sheet.split("/*arrows*/")[0])
    elif sheet != old:
        app.setStyleSheet(sheet)
    # One style for every mode, so scrollbars and spacing look the same in each; (Windows' native style ignores custom colors, so it is not used.)
    # Once only: Setting the style again restyles every widget (seconds), and with a style sheet on, the style reports another name.
    if not app.property("rill_fusion"):
        app.setStyle("Fusion")
        app.setProperty("rill_fusion", True)
    palettes = {"Basic Dark": _dark_palette, "Retro": _retro_palette, "Retro Light": _retro_palette, "Retro Dark": _retro_dark_palette, "Neon": _neon_palette,
                "Glass": _glass_palette, "Marble": _marble_palette, "Iceberg": _iceberg_palette, "Ruby": _ruby_palette, "Panda": _panda_palette,
                "Peacock": _peacock_palette, "Temple": _temple_palette}
    app.setPalette(_solid_controls(_keep_selection_visible(palettes.get(name, _light_palette)())))


def _apply_to_window(app, window, name: str, sheet: str, defer_sheet: bool) -> None:
    if not app.property("rill_fusion"):
        app.setStyle("Fusion")
        app.setProperty("rill_fusion", True)
    shown = name
    palettes = {"Basic Dark": _dark_palette, "Retro": _retro_palette, "Retro Light": _retro_palette, "Retro Dark": _retro_dark_palette, "Neon": _neon_palette,
                "Glass": _glass_palette, "Marble": _marble_palette, "Iceberg": _iceberg_palette, "Ruby": _ruby_palette, "Panda": _panda_palette,
                "Peacock": _peacock_palette, "Temple": _temple_palette}
    pal = _solid_controls(_keep_selection_visible(palettes.get(shown, _light_palette)()))
    window.theme.name, window.theme.palette, window.theme.sheet = name, pal, sheet
    ACTIVE[0] = name
    window.setPalette(pal)
    if defer_sheet:
        return  # the window sets it with its own parts (arrows, bands) right after
    window._set_window_sheet()


def _solid_controls(p: QPalette) -> QPalette:
    """A picture behind a button or a drop-down draws as black: buttons take the picture's average colour, solid (a rule for every theme), and the window's picture carries that colour too for whatever asks it."""
    from PySide6.QtCore import Qt as _Qt
    from PySide6.QtGui import QBrush

    for role in (QPalette.Window, QPalette.Button):
        br = p.brush(role)
        tex = br.texture()
        if tex.isNull():
            continue
        avg = tex.toImage().scaled(1, 1, _Qt.IgnoreAspectRatio, _Qt.SmoothTransformation).pixelColor(0, 0)
        if role == QPalette.Button:
            p.setColor(QPalette.Button, avg.lighter(108) if avg.lightness() > 128 else avg.lighter(125))
        else:
            nb = QBrush(br)
            nb.setColor(avg)
            p.setBrush(QPalette.Window, nb)
    return p


def carry_over_old_settings() -> None:
    """The program was called tabbedfm: Its settings, bookmarks and Recent move over once, the first time Rill starts."""
    import shutil

    new = theme_path().parent
    old = new.parent.parent / "tabbedfm" / "tabbedfm"
    if not new.exists() and old.is_dir():
        shutil.copytree(old, new)


def theme_path() -> Path:
    from PySide6.QtCore import QStandardPaths

    config_dir = QStandardPaths.writableLocation(QStandardPaths.AppConfigLocation)
    return Path(config_dir or str(Path.home() / ".rill")) / "rill" / "theme.yaml"


_READ: dict = {}  # path -> (mtime, size, parsed): Read again only once the file changed.


_MERGED: dict = {}  # path -> (mtime, size, the settings after the defaults and the renames): worked out once per change of the file


def load_settings(path: Path | None = None) -> dict:
    """The settings, as a copy the caller may change. Asked for dozens of times while a window is built, so the result is kept until the file changes."""
    path = path or theme_path()
    try:
        st = path.stat()
    except OSError:
        return dict(DEFAULTS)
    key = str(path)
    hit = _MERGED.get(key)
    if hit is None or hit[0] != st.st_mtime_ns or hit[1] != st.st_size:
        merged = _load_settings(path)
        _MERGED[key] = hit = (st.st_mtime_ns, st.st_size, merged)
    import copy

    return {k: (copy.deepcopy(v) if isinstance(v, (dict, list, set)) else v) for k, v in hit[2].items()}


def _load_settings(path: Path) -> dict:
    try:
        st = path.stat()
    except OSError:
        return dict(DEFAULTS)
    key = str(path)
    hit = _READ.get(key)
    if hit is not None and hit[0] == st.st_mtime_ns and hit[1] == st.st_size:
        data = hit[2]
    else:
        try:
            data = yaml.load(path.read_text(encoding="utf-8"), Loader=_LOADER) or {}
        except (yaml.YAMLError, OSError):
            return dict(DEFAULTS)
        if not isinstance(data, dict):
            data = {}
        _READ[key] = (st.st_mtime_ns, st.st_size, data)
    import copy

    data = copy.deepcopy(data)
    merged = dict(DEFAULTS)
    merged.update({k: v for k, v in data.items() if _known(k)})
    # Files written before settings_version 2 hold the old default progress style ("bar", written out at first start): The theme's own scene is the default now. A style chosen later is kept, since the file then says version 2.
    if int(data.get("settings_version", 1) or 1) < 2 and merged.get("progress_style") == "bar":
        merged["progress_style"] = "theme"
    if merged["theme"] == "Retro":  # split in two: Retro Light and Retro Dark
        merged["theme"] = "Retro Light"
    if merged["theme"] == "Basalt":  # removed (alike to Ruby)
        merged["theme"] = "Ruby"
    if merged["theme"] == "Snake":  # removed
        merged["theme"] = "Basic Light"
    if merged["theme"] in ("Watermelon", "Tiger"):  # removed
        merged["theme"] = "Basic Light"
    if merged["theme"] == "Leaf":  # removed (its progress hard to read)
        merged["theme"] = "Basic Light"
    # Renamed: Light and Dark are Basic Light and Basic Dark; System, which follows the computer between them, is (System).
    merged["theme"] = {"Light": "Basic Light", "Dark": "Basic Dark", "System": "Basic Light", "(System)": "Basic Light", "system": "Basic Light"}.get(merged["theme"], merged["theme"])
    if merged["theme"] == "Diamond":  # renamed
        merged["theme"] = "Iceberg"
    if merged["theme"] not in THEMES:
        merged["theme"] = DEFAULTS["theme"]
    if merged["scrollbar_position"] not in ("top", "bottom"):
        merged["scrollbar_position"] = "bottom"
    if merged["tab_position"] not in ("top", "bottom", "left", "right"):
        merged["tab_position"] = "top"
    if merged["status_position"] not in ("top", "bottom"):
        merged["status_position"] = "bottom"
    if merged["sidebar_position"] not in ("left", "right", "top", "bottom"):
        merged["sidebar_position"] = "left"
    try:
        merged["band_lines"] = max(2, min(12, int(merged["band_lines"])))
    except (TypeError, ValueError):
        merged["band_lines"] = DEFAULTS["band_lines"]
    if merged.get("column_width_px") is not None:
        try:
            merged["column_width_px"] = max(120, min(480, int(merged["column_width_px"])))
        except (TypeError, ValueError):
            merged["column_width_px"] = None
    if merged["sort_by"] not in SORT_COLUMNS and merged["sort_by"] not in ("bookmark", "regex"):
        merged["sort_by"] = DEFAULTS["sort_by"]
    if merged["cascade_direction"] not in CASCADE_DIRECTIONS:
        merged["cascade_direction"] = DEFAULTS["cascade_direction"]
    return merged


def save_settings(data: dict, path: Path | None = None) -> None:
    path = path or theme_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    merged = load_settings(path)
    merged.update({k: v for k, v in data.items() if _known(k)})
    path.write_text(_dump_commented(merged), encoding="utf-8")
    _READ.pop(str(path), None)
    _MERGED.pop(str(path), None)


def load_theme(path: Path | None = None) -> str:
    """The theme of the window being handled or painted; the saved one before any window is."""
    if path is None and ACTIVE[0]:
        win = ACTIVE_WINDOW[0]
        if win is None:
            return ACTIVE[0]
        try:
            win.objectName()
            return ACTIVE[0]
        except RuntimeError:  # that window is gone: the saved theme again
            ACTIVE[0] = ACTIVE_WINDOW[0] = None
    return load_settings(path)["theme"]


def save_theme(name: str, path: Path | None = None) -> None:
    save_settings({"theme": name}, path)


def load_show_hidden(path: Path | None = None) -> bool:
    return load_settings(path)["show_hidden"]


def save_show_hidden(show: bool, path: Path | None = None) -> None:
    save_settings({"show_hidden": show}, path)


def load_cascade_direction(path: Path | None = None) -> str:
    return load_settings(path)["cascade_direction"]


def save_cascade_direction(direction: str, path: Path | None = None) -> None:
    save_settings({"cascade_direction": direction}, path)


def ensure_exists(path: Path | None = None) -> Path:
    """Write the defaults if the file does not exist yet, so a fresh install still has a real, plain file to find and hand-edit."""
    path = path or theme_path()
    if not path.is_file():
        save_settings(dict(DEFAULTS), path)
    return path
