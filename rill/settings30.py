"""The settings added in Rill 30, as one table (no Qt here): key, kind, default, label, the choices or range, and a note for the settings file. theme.py merges DEFAULTS and SECTIONS into its own; feature_dialog.py draws the dialog from GROUPS; docs/CUSTOMIZE.md is checked against it by a test.

Kinds: "choice" (arg: ((label, value), ...)), "int" (arg: (smallest, largest, unit)), "limit" (a number or Auto; the table is limits.LIMITS), "bool", "list" (words, one for each line), "text".
A value of None means the theme's default (THEME_DEFAULTS, then the plain default); a timing or a display choice has both.
"""

from __future__ import annotations

from typing import NamedTuple


class Spec(NamedTuple):
    key: str
    kind: str
    default: object
    label: str
    arg: object
    note: str


_YES = ((("Yes"), True), (("No"), False))

GROUPS: tuple = (
    ("Limit", (
        Spec("undo_limit", "limit", "auto", "Undo depth", None, "number or auto: steps of Undo and Redo"),
        Spec("undo_persist_mb", "limit", "auto", "Saved undo history", None, "number or auto: MB written to disk when the history is kept"),
        Spec("archive_max_files", "limit", "auto", "Largest extraction, files", None, "number or auto: members one extraction may write"),
        Spec("archive_max_gb", "limit", "auto", "Largest extraction, size", None, "number or auto: gigabytes one extraction may write"),
        Spec("thumb_disk", "limit", "auto", "Thumbnail cache", None, "number or auto: pictures kept on disk"),
        Spec("transfers_at_once", "limit", "auto", "Transfers at once", None, "number or auto: copies and moves that run together"),
    )),
    ("Security", (
        Spec("require_pq", "bool", False, "Require post-quantum", None, "refuse a connection whose key exchange is not post-quantum"),
        Spec("show_key_exchange", "bool", True, "Show key exchange", None, "name the negotiated key exchange of a connection"),
    )),
    ("Private mode", (
        Spec("private_flag", "bool", True, "Private windows switch the desktop flag", None, "a private window open raises the flag file of the desktop (the clipboard manager then takes nothing)"),
        Spec("clipboard_private_mode", "choice", "off", "Clipboard in private mode", (("Off", "off"), ("Skip", "skip"), ("Once", "once")), "off, skip (the clipboard manager takes nothing from a private window) or once"),
        Spec("clipboard_private_folders", "list", [], "Private folders", None, "folders whose copies a clipboard manager does not keep"),
    )),
    ("Cascade", (
        Spec("column_width_px", "int", None, "Column width", (120, 480, "px"), "pixels of a cascade column; null: the theme's (220 for every theme, so switching themes never changes it)"),
        Spec("name_fit", "choice", None, "Names too long for a column", (("Theme's own", None), ("Shortened at the end", "end"), ("Shortened in the middle", "middle"), ("Two lines", "wrap"), ("Widen the column", "widen")),
             "a name wider than its column: end or middle (an ellipsis), wrap (two lines) or widen (the column grows up to Widest column); the chevron always stays in view; null: the theme's"),
        Spec("chevron_place", "choice", None, "Chevron placed", (("Theme's own", None), ("Pinned at the right", "right"), ("Right after the name", "after"), ("Hidden for long names", "long_hidden"), ("On hover only", "hover")),
             "where a folder's chevron stands: right (always at the edge), after (just after the name), long_hidden (not drawn when the name is long) or hover (only under the pointer); the open folder's always shows; null: the theme's"),
        Spec("chevron_fill", "choice", None, "Chevron fill", (("Theme's own", None), ("Open filled, others outline", "open"), ("All filled", "filled"), ("All outline", "outline")),
             "filled or outline for the shapes that can be both (triangle, rounded triangle, leaf, dot); null: the theme's (the dot: open filled)"),
        Spec("name_widen_max", "int", 400, "Widest column", (200, 800, "px"), "the most a column widens to when Names too long for a column is Widen the column"),
    )),
    ("Filter", (
        Spec("filter_mode", "choice", "plain", "Filter mode", (("Plain", "plain"), ("Wildcard", "wildcard"), ("Regular expression", "regex")), "plain, wildcard or regex"),
        Spec("filter_case", "bool", False, "Filter case sensitive", None, "match upper and lower case apart"),
        Spec("filter_delay_ms", "int", None, "Filter delay", (0, 2000, "ms"), "milliseconds after typing before the list narrows; null: the theme's"),
    )),
    ("Location bar", (
        Spec("location_complete", "bool", True, "Complete the location", None, "offer the folders under the typed path"),
        Spec("location_delay_ms", "int", None, "Completion delay", (0, 2000, "ms"), "milliseconds after typing before the choices show; null: the theme's"),
        Spec("location_max", "int", 12, "Choices shown", (3, 50, "choices"), "most choices shown below the location bar"),
    )),
    ("Selection", (
        Spec("check_boxes", "choice", "hover", "Check boxes", (("Never", "never"), ("On hover", "hover"), ("Always", "always")), "never, hover or always; always turns on the selection mode"),
        Spec("selection_key", "bool", True, "Ctrl+Space starts the selection mode", None, "Ctrl+Space enters the selection mode, Esc leaves"),
    )),
    ("Undo", (
        Spec("undo_keep", "bool", False, "Keep undo across restarts", None, "write the undo history to disk when Rill closes (a window that keeps no trace never does)"),
    )),
    ("Service menu", (
        Spec("service_menus", "bool", True, "Service menus", None, "show the actions of KDE service-menu files under More options"),
        Spec("service_menu_dirs", "list", [], "Service menu folders", None, "more folders with service-menu .desktop files"),
        Spec("custom_keys", "text", {}, "Custom keys", None, "command id to key, e.g. {extract_here: Ctrl+E}"),
    )),
    ("Information", (
        Spec("info_panel", "bool", False, "Information panel", None, "show the panel that follows the chosen item"),
        Spec("info_checksum", "bool", False, "Checksum in the information panel", None, "work out SHA-256 for a small file"),
        Spec("info_checksum_mb", "int", 16, "Checksum up to", (1, 4096, "MB"), "the largest file that gets a checksum in the panel"),
    )),
    ("Search", (
        Spec("search_contents", "bool", False, "Search inside files", None, "look for the text inside files of the chosen types"),
        Spec("search_types", "list", ["txt", "md", "py", "csv", "json", "html", "log"], "Content file types", None, "extensions searched inside"),
        Spec("search_archives", "bool", True, "Search inside archives", None, "expand archives temporarily to search their members"),
        Spec("search_skip_folders", "list", [".git", "node_modules", "__pycache__"], "Skipped folders", None, "folder names a search skips"),
        Spec("search_skip_types", "list", [], "Skipped file types", None, "extensions a search skips"),
        Spec("search_max_mb", "int", 20, "Largest file searched", (1, 4096, "MB"), "bigger files are not read for contents"),
        Spec("saved_searches", "text", {}, "Saved searches", None, "name to search"),
    )),
    ("Automatic", (
        Spec("auto_rules", "text", [], "Automatic rules", None, "list of {pattern, action: compress|expand|encrypt|hide, min_mb, folder}"),
        Spec("auto_hide_sensitive", "bool", False, "Hide sensitive items", None, "hide a file whose name or text looks sensitive"),
    )),
    ("Timing", (
        Spec("hover_stack_ms", "int", None, "Rest before the stack menu", (0, 5000, "ms"), "milliseconds the pointer rests on the stack button before its menu comes; null: the theme's"),
        Spec("hover_clipboard_ms", "int", None, "Rest before the clipboard menu", (0, 5000, "ms"), "milliseconds the pointer rests on the clipboard button before its menu comes; null: the theme's"),
        Spec("flash_ms", "int", None, "Flash of an item", (0, 3000, "ms"), "milliseconds an item flashes after it is made or found; 0 none; null: the theme's"),
        Spec("row_fade_ms", "int", None, "Fade of a transfer row", (0, 3000, "ms"), "milliseconds a row fades in or out; 0 at once; null: the theme's"),
        Spec("window_grow_ms", "int", None, "Growth of the status window", (0, 3000, "ms"), "milliseconds the status window takes to grow or shrink; 0 at once; null: the theme's"),
        Spec("message_stay_ms", "int", None, "Stay of a message", (0, 60000, "ms"), "milliseconds a status message stays before the line goes quiet; null: the theme's"),
        Spec("server_message_ms", "int", None, "Stay of a server message", (0, 60000, "ms"), "milliseconds a message of a server tab stays; null: the theme's"),
        Spec("glint_frame_ms", "int", None, "Frame of the glints", (10, 500, "ms"), "milliseconds between the frames of the corner glints and twinkles; more is calmer and lighter on the machine; null: the theme's"),
        Spec("progress_frame_ms", "int", None, "Frame of the progress scene", (10, 500, "ms"), "milliseconds between the frames of a theme's progress bar scene; null: the theme's"),
        Spec("motion_frame_ms", "int", None, "Frame of badges and chevrons", (10, 500, "ms"), "milliseconds between the frames of the moving badges and chevrons; null: the theme's"),
        Spec("loading_slow_ms", "int", None, "Wait before Loading shows", (0, 10000, "ms"), "milliseconds a listing may take before the tab says it is loading; null: the theme's"),
    )),
    ("Transfer channel", (
        Spec("transfer_channel", "bool", False, "Transfer channel", None, "let a program on this computer (a clipboard manager) list, pause, slow, rank and cancel the copies and moves, over a local socket"),
    )),
    ("Download", (
        Spec("web_peek", "bool", True, "Look before downloading", None, "ask a link's type and size first (the first bytes only) before the whole file comes"),
        Spec("web_max_mb", "int", 200, "Largest download", (1, 100000, "MB"), "a link whose size is told and larger is not downloaded"),
    )),
    ("Archive", (
        Spec("archive_browse", "bool", True, "Archives as folders", None, "open an archive as a folder, in place"),
        Spec("split_part_mb", "int", 19, "Part size of a split", (1, 4096, "MB"), "megabytes of each part (19 stays under a repository's 20)"),
    )),
    ("Window", (
        Spec("title_drag", "bool", True, "Join a window by its title bar", None, "hold the dragged window over another one to join its tabs to it"),
        Spec("title_drag_delay_ms", "int", None, "Title-bar drag delay", (0, 5000, "ms"), "hold the title bar this long to drag a tab to another window; null: the theme's"),
    )),
    # edition: remote
    ("Remote", (
        Spec("remote_icon", "choice", "theme", "Remote icon", (("Theme's own", "theme"), ("Clipboard", "clipboard"), ("Computer", "computer")), "icon of the window and marker of a remote place"),
        Spec("server_name_style", "choice", "number", "Server name", (("Number", "number"), ("Greek letter", "greek"), ("Custom name", "name"), ("User and host", "userhost")), "number, greek, name or userhost"),
        Spec("server_names", "text", {}, "Server names", None, "name of a saved location to its custom name"),
        Spec("clipboard_source", "bool", True, "Clipboard shows the source", None, "the clipboard icon shows the number of the server the item came from"),
        Spec("number_background", "choice", None, "Number behind the list", (("Theme's own", None), ("On", "on"), ("Off", "off")), "the server's number faint behind its file list: null (off in every theme), on or off"),
    )),
    # edition: end
    ("Notice", (
        Spec("notify_mode", "choice", "network", "Notices", (("Off", "off"), ("Network transfers", "network"), ("All transfers", "all")), "off, network (network transfers only) or all"),
        Spec("notify_failures_only", "bool", False, "Notices for failures only", None, "no notice when a transfer goes well"),
        Spec("notify_quiet_start", "text", "", "Quiet from", None, "HH:MM; no notices until the end of the quiet hours"),
        Spec("notify_quiet_end", "text", "", "Quiet until", None, "HH:MM"),
        Spec("notify_text", "bool", False, "Names in notices", None, "show file names in a notice (a plain title otherwise)"),
    )),
)

# What a theme chooses when the setting is None; a theme not named uses PLAIN.
THEME_DEFAULTS: dict = {
    "name_fit": {"Retro Light": "end", "Retro Dark": "end", "Neon": "end", "Peacock": "middle"},
    "filter_delay_ms": {"Retro Light": 0, "Retro Dark": 0, "Neon": 80, "Glass": 200, "Peacock": 200},
    "location_delay_ms": {"Retro Light": 0, "Retro Dark": 0, "Neon": 80, "Glass": 200},
    "title_drag_delay_ms": {"Retro Light": 250, "Retro Dark": 250, "Neon": 400, "Glass": 700, "Peacock": 700},
    # Late-1990s desktops did not animate; Neon is quick; Glass and the picture themes unhurried.
    "hover_stack_ms": {"Retro Light": 200, "Retro Dark": 200, "Neon": 250, "Glass": 450},
    "hover_clipboard_ms": {"Retro Light": 250, "Retro Dark": 250, "Neon": 300, "Glass": 550},
    "flash_ms": {"Retro Light": 0, "Retro Dark": 0, "Neon": 160, "Glass": 360, "Peacock": 340, "Ruby": 340},
    "row_fade_ms": {"Retro Light": 0, "Retro Dark": 0, "Neon": 240, "Glass": 500, "Peacock": 500},
    "window_grow_ms": {"Retro Light": 0, "Retro Dark": 0, "Neon": 120, "Glass": 280},
    "message_stay_ms": {"Retro Light": 8000, "Retro Dark": 8000, "Neon": 3500},
    "server_message_ms": {"Retro Light": 15000, "Retro Dark": 15000, "Neon": 7000},
    "glint_frame_ms": {"Retro Light": 100, "Retro Dark": 100, "Neon": 40, "Glass": 60},
    "progress_frame_ms": {"Retro Light": 100, "Retro Dark": 100, "Neon": 40},
    "motion_frame_ms": {"Retro Light": 100, "Retro Dark": 100, "Neon": 40},
    "loading_slow_ms": {"Retro Light": 200, "Retro Dark": 200, "Neon": 300},
}
PLAIN: dict = {"chevron_place": "right", "chevron_fill": "theme", "column_width_px": 220, "name_fit": "middle", "filter_delay_ms": 120, "location_delay_ms": 150, "title_drag_delay_ms": 500, "hover_stack_ms": 350, "hover_clipboard_ms": 450, "flash_ms": 260,
               "row_fade_ms": 400, "window_grow_ms": 220, "message_stay_ms": 5000, "server_message_ms": 10000, "loading_slow_ms": 400, "glint_frame_ms": 50, "progress_frame_ms": 60, "motion_frame_ms": 50}

# Groups of this table that Settings > Layout draws (not Settings > Feature).
SHOWN_ELSEWHERE = ("Cascade",)

DEFAULTS: dict = {s.key: s.default for _t, specs in GROUPS for s in specs}
SECTIONS: tuple = tuple((title, tuple((s.key, s.note) for s in specs)) for title, specs in GROUPS)
SPECS: dict = {s.key: s for _t, specs in GROUPS for s in specs}


def value(settings: dict, key: str, theme: str = "Basic Light"):
    """A setting in effect: the one set, else the theme's own, else the plain default."""
    v = settings.get(key, DEFAULTS.get(key))
    if v is not None:
        return v
    return THEME_DEFAULTS.get(key, {}).get(theme, PLAIN.get(key))
