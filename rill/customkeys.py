"""Custom keys (Settings > Key): Any command may have a key of one's own, kept in the settings file (custom_keys: command id to key). A key that another command or Rill's fixed keys already use is shown as a clash and is not applied. A service-menu action (servicemenu.py) is a command too (service:<file name>:<action>)."""

from __future__ import annotations

from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QGridLayout, QKeySequenceEdit, QLabel, QScrollArea, QVBoxLayout, QWidget

from .i18n import t

# id: (label, what to call on the tab)
COMMANDS: dict = {
    "new_folder": ("New folder", "_new_folder"),
    "rename": ("Renaming", "_rename_current"),
    "delete": ("Moving to Recycle Bin", "_delete_current"),
    "copy": ("Copying", "_copy_current"),
    "cut": ("Cutting", "_cut_current"),
    "properties": ("Properties", "_properties_current"),
    "refresh": ("Refresh", "refresh"),
    "filter": ("Filter", "open_filter"),
    "selection_mode": ("Selection mode", "toggle_selection_mode"),
    "choose_all": ("Choose all shown", "choose_all_shown"),
    "preview": ("File preview", "preview_current"),
    "undo": ("Undo", "undo"),
    "redo": ("Redo", "redo"),
    "info_panel": ("Information panel", "toggle_info"),
    "search_contents": ("Search inside files", "open_content_search"),
    "extract_here": ("Extract here", "extract_chosen"),
    "compress_zip": ("Compress", "compress_chosen"),
}


def norm(key: str) -> str:
    """A key as Qt writes it (Ctrl+e becomes Ctrl+E); empty for nothing."""
    return QKeySequence(key.strip()).toString() if key and key.strip() else ""


def clashes(mapping: dict, fixed: set[str] | None = None) -> dict[str, str]:
    """{command id: why} for each key that is used twice here or by a fixed key (the keys of keys.py)."""
    if fixed is None:
        from .keys import KEYS

        fixed = {norm(k.strip()) for _g, rows in KEYS for keys, _w in rows for k in keys.split(", ")}
    seen: dict[str, str] = {}
    out: dict[str, str] = {}
    for cid, key in mapping.items():
        k = norm(key)
        if not k:
            continue
        if k in fixed:
            out[cid] = f"{k} is a fixed key"
        elif k in seen:
            out[cid] = f"{k} is also {seen[k]}"
        else:
            seen[k] = cid
    return out


def apply(view, mapping: dict) -> list[str]:
    """Registers the keys on a tab (replacing those it had); returns the ids that were not applied (a clash, an unknown command)."""
    from PySide6.QtCore import Qt

    for sc in getattr(view, "_custom_shortcuts", []):
        sc.setEnabled(False)
        sc.setParent(None)
        sc.deleteLater()
    view._custom_shortcuts = []
    bad = clashes(mapping)
    skipped = []
    for cid, key in mapping.items():
        k = norm(key)
        if not k:
            continue
        if cid in bad or (cid not in COMMANDS and not cid.startswith("service:")):
            skipped.append(cid)
            continue
        fn = _callable(view, cid)
        if fn is None:
            skipped.append(cid)
            continue
        view._custom_shortcuts.append(QShortcut(QKeySequence(k), view, activated=fn, context=Qt.WidgetWithChildrenShortcut))
    return skipped


def _callable(view, cid: str):
    if cid.startswith("service:"):
        return lambda: view.run_service(cid)
    name = COMMANDS[cid][1]
    return getattr(view, name, None)


def label_of(cid: str) -> str:
    return t(COMMANDS[cid][0]) if cid in COMMANDS else cid.split(":", 2)[-1]


class KeyDialog(QDialog):
    """A key for each command; a clash is written beside it. Saved at once (custom_keys); Reset takes them all away."""

    def __init__(self, settings: dict, save, parent=None, extra_ids: list | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(t("Key"))
        self.setSizeGripEnabled(True)
        self._settings, self._save = settings, save
        self._map = dict(settings.get("custom_keys") or {})
        lay = QVBoxLayout(self)
        body = QWidget()
        grid = QGridLayout(body)
        self._edits: dict = {}
        self._notes: dict = {}
        for row, cid in enumerate(list(COMMANDS) + list(extra_ids or [])):
            grid.addWidget(QLabel(label_of(cid)), row, 0)
            ed = QKeySequenceEdit(QKeySequence(self._map.get(cid, "")))
            ed.setMaximumSequenceLength(1)
            ed.keySequenceChanged.connect(lambda seq, c=cid: self._changed(c, seq.toString()))
            grid.addWidget(ed, row, 1)
            note = QLabel("")
            grid.addWidget(note, row, 2)
            self._edits[cid], self._notes[cid] = ed, note
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(body)
        lay.addWidget(scroll)
        buttons = QDialogButtonBox(QDialogButtonBox.Close | QDialogButtonBox.Reset)
        buttons.rejected.connect(self.accept)
        buttons.button(QDialogButtonBox.Reset).clicked.connect(self._reset)
        lay.addWidget(buttons)
        self._show_clashes()

    def _changed(self, cid: str, key: str) -> None:
        if key:
            self._map[cid] = key
        else:
            self._map.pop(cid, None)
        self._settings["custom_keys"] = dict(self._map)
        self._save("custom_keys", dict(self._map))
        self._show_clashes()
        win = self.parent()
        for v in getattr(win, "_each_view", list)():
            apply(v, self._map)

    def _show_clashes(self) -> None:
        bad = clashes(self._map)
        for cid, note in self._notes.items():
            note.setText(t("Clash") + ": " + bad[cid] if cid in bad else "")

    def _reset(self) -> None:
        for cid in list(self._map):
            self._edits[cid].clear()
        self._map.clear()
        self._changed("", "")
