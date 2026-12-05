"""One way to show a place everywhere (tabs, address bar, Place pane, messages): A drive as `C:\\` (with its label after it where there is one), a folder by its name, a full path with the system's separators."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import QDir


def native(path: str) -> str:
    """The full path with the system's separators (C:\\Users on Windows)."""
    return QDir.toNativeSeparators(path) if path else ""


def is_root(path: str) -> bool:
    return bool(path) and Path(path).parent == Path(path)


def shown_label(text: str) -> str:
    """A name as a tab, button or menu item shows it: Qt reads "&" there as the mark of a shortcut key ("$dir & x" would show as "$dir _x"), so it is doubled."""
    return text.replace("&", "&&")


def place_name(path: str) -> str:
    """A folder's own name; a drive as C: (or / on Linux and macOS)."""
    if not path:
        return ""
    if is_root(path):
        root = native(str(Path(path))).rstrip("/" + chr(92))
        return root or "/"  # a drive as Z: (Linux and macOS: /)
    return Path(path).name


# The largest count each place shows before it caps (9999+), so a field keeps its width: the status line, copies and moves.
LIMITS = {"status": 9999, "transfer": 999999}


def capped(n: int, where: str | None) -> str:
    """`n` as shown in `where`: past its limit "9999+" (the default) or the whole number ("extend": the field may overflow), as one chose or the theme has it (Settings: count_cap)."""
    limit = LIMITS.get(where or "")
    if not limit or n <= limit:
        return str(n)
    from . import theme as _theme

    style = _theme.load_settings().get("count_cap") or _theme.THEME_COUNT_CAP.get(_theme.load_theme(), "plus")
    return str(n) if style == "extend" else f"{limit}+"


def count(n: int, word: str, plural: str | None = None, where: str | None = None) -> str:
    """0 item, 1 item, 2 items: The singular up to one; capped in `where` (status, transfer)."""
    from .i18n import t

    return t(f"{capped(n, where)} {word if n <= 1 else (plural or word + 's')}")


def kind_of(name: str) -> str:
    """A file's kind for counting: its extension in capitals ("PDF"), or ""."""
    stem, dot, ext = name.rpartition(".")
    return ext.upper() if dot and stem and 0 < len(ext) <= 8 else ""


def describe_choice(files: list[str], folders: list[str], *, names_up_to: int = 0, by_type: bool = True,
                    kinds_max: int = 3) -> str:
    """The count of a choice, for the status line (size, pages, date added by the caller):

      1 PDF file                   2 PNG files
      2 files (1 PDF, 1 PNG)       9 files (4 PDF, 3 PNG, 2 other)
      2 PDF files, 1 folder        3 files (Invoice.pdf, a.png, b.png)

    Names (instead of the kinds) when there are at most `names_up_to` items (0: never); kinds only with `by_type`, at most `kinds_max` of them before "other"."""
    total = len(files) + len(folders)
    if total and total <= names_up_to:
        if not files:
            return count(len(folders), "folder") + " (" + ", ".join(Path(f).name or f for f in folders) + ")"
        if folders:
            return f"{count(total, 'item')} (" + ", ".join(Path(f).name or f for f in folders + files) + ")"
        return count(len(files), "file") + " (" + ", ".join(Path(f).name for f in files) + ")"
    parts = []
    if files:
        kinds: dict[str, int] = {}
        for f in files:
            k = kind_of(Path(f).name)
            kinds[k] = kinds.get(k, 0) + 1
        if not by_type:
            parts.append(count(len(files), "file"))
        elif len(kinds) == 1 and "" not in kinds:
            parts.append(count(len(files), next(iter(kinds)) + " file"))
        elif len(kinds) == 1:
            parts.append(count(len(files), "file"))
        else:
            ranked = sorted(((n, k) for k, n in kinds.items() if k), key=lambda t: (-t[0], t[1]))
            shown = ranked[:kinds_max]
            rest = len(files) - sum(n for n, _ in shown)
            bits = [f"{n} {k}" for n, k in shown] + ([f"{rest} other"] if rest else [])
            parts.append(count(len(files), "file") + " (" + ", ".join(bits) + ")")
    if folders:
        parts.append(count(len(folders), "folder"))
    return ", ".join(parts) or "0 item"
