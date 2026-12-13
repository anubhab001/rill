"""Settings > Mouse... and Settings > Behavior...: What each click and wheel does; questions, confirmations, renaming and what opens at start.
Each choice is saved as soon as it changes; Reset puts the dialog's own choices back to the defaults."""

from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from .operations import CLASH_CHOICES

# Branches are parked (rill/TODO.md): Not offered for now.
_FOLDER = (("Opening in new tab", "tab"), ("Show properties", "properties"), ("Nothing", "none"))
# Gesture: (label, its choices, default).
MOUSE = {
    "double_click_action": ("Double click on file", (("Open file", "open"), ("Show properties", "properties")), "open"),
    "click_middle": ("Middle click on folder", _FOLDER, "tab"),
    "click_ctrl": ("Ctrl+click on folder", _FOLDER, "none"),  # as Explorer: adds to the selection
    "click_alt": ("Alt+click on item", (("Show properties", "properties"), ("Nothing", "none")), "properties"),
    "wheel_ctrl": ("Ctrl+Wheel", (("Icon size", "zoom"), ("Nothing", "none")), "zoom"),
    "button_back": ("Mouse backward button", (("Back", "back"), ("Forward", "forward"), ("Nothing", "none")), "back"),
    "button_forward": ("Mouse forward button", (("Forward", "forward"), ("Back", "back"), ("Nothing", "none")), "forward"),
}

BEHAVIOR = {
    "at_start": "last",
    "ask_in": "status line",
    "on_clash": "ask",
    "confirm_delete": False,
    "confirm_permanent": True,
    "admin_rights": "ask",
    "confirm_close": True,
    "rename_keeps_extension": True,
    "place_expand": "in place",
    "recent_max": 10,
    "recent_scope": "window",
    "window_strip": "click",
    "tip_files": "newest",
    "show_icons": True,
    "folder_sizes": False,
    "preview_other": "say",
    "badges_max": 4,
    "badge_place": "name",
    "badge_motion": "theme",
    "bookmark_place": "end",
    "clipboard_effect": "theme",
    "transfer_club": False,
    "split_on_choice": True,
    "background_effects": True,
    "background_strength": None,
    "icon_boost": None,
    "thumbnails": True,
    "page_count": True,
    "status_names": 0,
    "status_by_type": True,
    "name_pattern": "{name} ({n}){ext}",
    "icon_style": "line",
    "language": "en-US",
}
DEFAULTS = {**{k: v[2] for k, v in MOUSE.items()}, **BEHAVIOR, "sounds": True}


class _Dialog(QDialog):
    def __init__(self, title: str, settings: dict, save, keys, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setSizeGripEnabled(True)
        self._settings, self._save, self._keys = settings, save, keys
        self.layout_ = QVBoxLayout(self)

    def finish(self) -> None:
        buttons = QDialogButtonBox(QDialogButtonBox.Close | QDialogButtonBox.Reset)
        buttons.rejected.connect(self.accept)
        buttons.button(QDialogButtonBox.Reset).clicked.connect(self._reset)
        self.layout_.addWidget(buttons)

    def combo(self, key, items) -> QComboBox:
        c = QComboBox()
        for label, value in items:
            c.addItem(label, value)
        c.setCurrentIndex(max(0, c.findData(self._settings.get(key, DEFAULTS[key]))))
        c.currentIndexChanged.connect(lambda _i, k=key, c=c: self._set(k, c.currentData()))
        return c

    def _config_dir(self):
        from . import theme

        return theme.theme_path().parent

    def _open_language_folder(self) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        from . import i18n

        d = i18n.user_dir(self._config_dir())
        d.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(d)))

    def _write_language(self) -> None:
        from PySide6.QtWidgets import QInputDialog

        from . import i18n

        code, ok = QInputDialog.getText(self, "Write translation to file", "Language code (e.g. bn, ja, ko, en-GB, fr):",
                                        text=self._settings.get("language", "en-US") if self._settings.get("language") != "en-US" else "")
        if not ok or not code.strip():
            return
        code = code.strip()
        name = i18n.languages(self._config_dir()).get(code, (code, None))[0]
        path = i18n.write_template(i18n.user_dir(self._config_dir()) / f"{code}.yaml", code, name)
        self._open_language_folder()
        QInputDialog.getText(self, "Written", "Fill in words in this file, then choose language again:",
                             text=str(path))

    def slider(self, key, low, high, own) -> QWidget:
        """A slider with its number and a button back to the theme's own value (`own()` gives it); the value None in the settings means the theme's."""
        from PySide6.QtWidgets import QSlider

        box = QWidget()
        row = QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        s = QSlider(Qt.Horizontal)
        s.setRange(low, high)
        shown = QLabel()
        shown.setMinimumWidth(34)
        reset = QPushButton("Theme's own")
        cur = self._settings.get(key)
        s.setValue(int(own() if cur is None else cur))
        shown.setText(f"{s.value()}")
        reset.setEnabled(cur is not None)

        def moved(v: int) -> None:
            shown.setText(f"{v}")
            reset.setEnabled(True)
            if not s.isSliderDown():  # while dragging, nothing is redrawn; on letting go it is
                self._set(key, v)

        def back() -> None:
            self._set(key, None)
            s.blockSignals(True)
            s.setValue(int(own()))
            s.blockSignals(False)
            shown.setText(f"{s.value()}")
            reset.setEnabled(False)

        s.valueChanged.connect(moved)
        s.sliderReleased.connect(lambda: self._set(key, s.value()))
        reset.clicked.connect(back)
        s.setObjectName(f"slider_{key}")
        row.addWidget(s, 1)
        row.addWidget(shown)
        row.addWidget(reset)
        box.slider = s
        return box

    def check(self, key, text) -> QCheckBox:
        b = QCheckBox(text)
        b.setChecked(bool(self._settings.get(key, DEFAULTS[key])))
        b.toggled.connect(lambda on, k=key: self._set(k, on))
        return b

    def _set(self, key, value) -> None:
        self._settings[key] = value
        self._save(key, value)
        if key in ("background_strength", "icon_boost") and hasattr(self.parent(), "_apply_look_strength"):
            self.parent()._apply_look_strength(key)
        if key == "place_expand" and hasattr(self.parent(), "sidebar"):
            self.parent().sidebar.expand_mode = value
        if key == "name_pattern":
            from . import operations

            operations.name_pattern = value or operations.NAME_PATTERNS[0][1]
        if key == "thumbnails":
            from .iconpack import provider

            provider().thumbnails = bool(value)
            if hasattr(self.parent(), "_rebuild_all_tabs"):
                self.parent()._rebuild_all_tabs()
        if key == "recent_max" and hasattr(self.parent(), "sidebar"):
            self.parent().sidebar.recent_max = int(value)
            self.parent().sidebar._fill_recent()
        if key == "background_effects":
            from . import theme as _theme

            name = _theme.load_theme()
            for w in QApplication.topLevelWidgets():
                if hasattr(w, "_set_wave"):
                    w._settings["background_effects"] = bool(value)
                    w._set_wave(name == "Peacock")
                    w._set_glints(name in ("Glass", "Iceberg", "Ruby"))
        if key == "show_icons":
            from .file_view import _DirectoryArrowDelegate

            _DirectoryArrowDelegate.show_icons = bool(value)
            if hasattr(self.parent(), "_rebuild_all_tabs"):
                self.parent()._rebuild_all_tabs()
        if key == "folder_sizes":
            from .file_view import _DirectoryArrowDelegate

            _DirectoryArrowDelegate.folder_sizes = bool(value)
        if key == "tip_files" and hasattr(self.parent(), "sidebar"):
            self.parent().sidebar.tip_files = value
        if key == "window_strip":
            from .statusbar import StatusArea

            StatusArea.strip_mode = value
            for v in getattr(self.parent(), "_each_view", list)():
                v.status._strip_key = None
                v.status.fill_strip()
        if key == "recent_scope" and hasattr(self.parent(), "sidebar"):
            self.parent().sidebar.recent_scope = value
        if key in ("badge_place", "bookmark_place", "badge_motion"):
            from .file_view import _Marks

            setattr(_Marks, key, value)
            if key == "badge_motion":
                from . import theme as _theme

                _Marks.badge_motion = _theme.THEME_BADGE_MOTION.get(_theme.load_theme(), "pulse") if value == "theme" else value
            for w in QApplication.topLevelWidgets():
                w.update()
                for child in w.findChildren(QWidget):
                    child.update()
        if key == "badges_max":
            from .file_view import _DirectoryArrowDelegate

            _DirectoryArrowDelegate.badges_max = int(value)
        if key == "language":

            from . import i18n

            win = self.parent()
            if hasattr(win, "language_changed"):
                win.language_changed(value)  # every window, as the language menu does
            else:
                i18n.install(QApplication.instance(), value, self._config_dir())
        if key == "icon_style" and hasattr(self.parent(), "_tint_toolbar"):
            self.parent()._tint_toolbar()

    def _reset(self) -> None:
        for k in self._keys:
            self._set(k, DEFAULTS[k])
        self.accept()


class MouseDialog(_Dialog):
    """One gesture at a time, chosen on the left, its action on the right;
    every pair is listed underneath."""

    def __init__(self, settings: dict, save, parent=None) -> None:
        super().__init__("Mouse", settings, save, list(MOUSE), parent)
        row = QHBoxLayout()
        self.gesture = QComboBox()
        for key, (label, _c, _d) in MOUSE.items():
            self.gesture.addItem(label, key)
        self.action = QComboBox()
        arrow = QLabel("→")
        arrow.setAlignment(Qt.AlignCenter)
        arrow.setStyleSheet("color: palette(highlight); font-size: 16px; padding: 0 6px;")
        row.addWidget(self.gesture, 1)
        row.addWidget(arrow)
        row.addWidget(self.action, 1)
        self.layout_.addLayout(row)
        self.pairs = QLabel()
        self.pairs.setTextFormat(Qt.RichText)
        self.pairs.setStyleSheet("padding: 8px 2px;")
        self.layout_.addWidget(self.pairs)
        self.gesture.currentIndexChanged.connect(self._show_gesture)
        self.action.currentIndexChanged.connect(self._chosen)
        self._show_gesture()
        self.finish()

    def _show_gesture(self) -> None:
        key = self.gesture.currentData()
        self.action.blockSignals(True)
        self.action.clear()
        for label, value in MOUSE[key][1]:
            self.action.addItem(label, value)
        self.action.setCurrentIndex(max(0, self.action.findData(self._settings.get(key, MOUSE[key][2]))))
        self.action.blockSignals(False)
        self._list()

    def _chosen(self) -> None:
        self._set(self.gesture.currentData(), self.action.currentData())
        self._list()

    def _list(self) -> None:
        rows = []
        for key, (label, choices, default) in MOUSE.items():
            value = self._settings.get(key, default)
            name = next((t for t, v in choices if v == value), value)
            bold = key == self.gesture.currentData()
            cell = f"<b>{label}</b>" if bold else label
            rows.append(f"<tr><td>{cell}</td><td style='padding: 0 10px; color: palette(highlight)'>→</td><td>{name}</td></tr>")
        self.pairs.setText("<table>" + "".join(rows) + "</table>")


class BehaviorDialog(_Dialog):
    def __init__(self, settings: dict, save, parent=None) -> None:
        super().__init__("Behavior", settings, save, list(BEHAVIOR) + ["on_clash", "name_pattern", "shortcut_opens_target", "archive_opens_as_folder", "archive_ask_mb", "new_tab_opens"], parent)
        start = QGroupBox("Start")
        f0 = QFormLayout(start)
        f0.addRow("At start", self.combo("at_start", (("Tabs and windows from last time", "last"), ("Home folder", "home"))))
        f0.addRow("New tab opens", self.combo("new_tab_opens", (("This tab's folder", "same"), ("Home folder", "home"), ("Disk drives", "drives"), ("Chosen folder (settings file)", "folder"))))

        ask = QGroupBox("Question and confirmation")
        f2 = QFormLayout(ask)
        f2.addRow("Asking in", self.combo("ask_in", (("Status line", "status line"), ("Dialog boxes", "dialogs"))))
        f2.addRow("Administrator rights", self.combo("admin_rights", (("Ask each time", "ask"), ("Never offer", "never"))))
        for key, text in (("confirm_delete", "Move to Recycle Bin confirmation"), ("confirm_permanent", "Permanent delete confirmation"),
                          ("confirm_close", "Confirmation on closing a multi-tab window"),
                          ("rename_keeps_extension", "Renaming of name only, not extension")):
            f2.addRow(self.check(key, text))

        general = QGroupBox("General")
        f3 = QFormLayout(general)
        f3.addRow("Folders in Place", self.combo("place_expand", (("Unfold in place", "in place"), ("List beside", "beside"))))
        f3.addRow(self.check("shortcut_opens_target", "Shortcut opens where it points, in a new tab"))
        f3.addRow(self.check("archive_opens_as_folder", "Archive (zip, tar) opens as a folder in a new tab"))
        f3.addRow("Archive asked about above", self.combo("archive_ask_mb", (("5 MB", 5), ("20 MB", 20), ("100 MB", 100), ("500 MB", 500), ("Never asked", 10 ** 9))))
        f3.addRow(self.check("thumbnails", "Thumbnail for picture, PDF and text file"))
        f3.addRow(self.check("page_count", "PDF page count in status line"))
        f3.addRow("Names in status line", self.combo("status_names", (("Never (count: 1 PDF file)", 0), ("For one item", 1),
                                                                         ("Up to 3 items", 3), ("Up to 5 items", 5), ("Up to 10 items", 10))))
        f3.addRow(self.check("status_by_type", "File count by type (2 files: 1 PDF, 1 PNG)"))
        f3.addRow("Folders kept in Recent", self.combo("recent_max", tuple((f"{n} folders", n) for n in (5, 10, 20, 30, 50))))
        prev = self._behavior_rest(f3)
        # Copy and move: How a pasted or duplicated item is named (was under the Clipboard, which keeps only what was copied).
        naming = QGroupBox("Naming")
        fn = QFormLayout(naming)
        fn.addRow("Name already taken", self.combo("on_clash", tuple((label, key) for key, label in CLASH_CHOICES)))
        BehaviorDialog._names_row(self, fn)
        from PySide6.QtWidgets import QScrollArea, QTabWidget

        pages = QTabWidget()
        pages.setStyleSheet("QTabBar::tab { padding: 5px 16px; }")  # room on both sides of each name
        for title, groups in (("Start/Questions", (start, ask)), ("General", (general,)), ("Copy/Move", (naming,)), ("Preview", (prev,))):
            inner = QWidget()
            lay = QVBoxLayout(inner)
            lay.setSpacing(14)  # groups apart, not touching
            for g in groups:
                lay.addWidget(g)
            lay.addStretch()
            scroll = QScrollArea()
            scroll.setWidgetResizable(True)
            scroll.setFrameShape(QScrollArea.NoFrame)
            scroll.setWidget(inner)
            pages.addTab(scroll, title)
        self.layout_.addWidget(pages)
        self.finish()
        self.resize(self.sizeHint().width(), min(560, self.sizeHint().height()))

    def _names_row(self, form) -> None:
        # Duplicate names: a choice, or a pattern of one's own ({name} {ext} {n}).
        from .operations import NAME_PATTERNS

        names = QComboBox()
        names.setEditable(True)
        for label, pattern in NAME_PATTERNS:
            names.addItem(label, pattern)
        current = self._settings.get("name_pattern", DEFAULTS["name_pattern"])
        k = names.findData(current)
        if k >= 0:
            names.setCurrentIndex(k)
        else:
            names.setEditText(current)
        names.setToolTip("Pattern of your own: {name} name, {ext} extension (with its dot), {n} 2, 3 ...")
        names.currentIndexChanged.connect(lambda i, c=names: self._set("name_pattern", c.itemData(i)))
        names.lineEdit().editingFinished.connect(
            lambda c=names: c.findText(c.currentText()) < 0 and self._set("name_pattern", c.currentText()))
        form.addRow("Duplicate name", names)

    def _behavior_rest(self, f3) -> QGroupBox:
        """The rest of General, and File preview (returned)."""
        f3.addRow(self.check("folder_sizes", "Folder size in Details (reads everything inside, in background)"))
        from .preview import DOCUMENTS, PICTURES, TEXTS

        prev = QGroupBox("File preview (Space)")
        fp = QFormLayout(prev)
        for key, label, default in (("preview_picture", "Picture", PICTURES), ("preview_text", "Text", TEXTS),
                                    ("preview_document", "Document", DOCUMENTS)):
            box = QLineEdit(self._settings.get(key) or " ".join(default))
            box.setToolTip("Types this reader shows, separated by spaces")
            box.editingFinished.connect(lambda b=box, k=key: self._set(k, b.text().strip() or None))
            fp.addRow(label, box)
        fp.addRow("Other files", self.combo("preview_other", (("Say No preview", "say"), ("Nothing", "nothing"))))
        f3.addRow(self.check("show_icons", "Icons beside names (Off: Names only)"))
        f3.addRow("Place tooltip lists", self.combo("tip_files", (("Newest files", "newest"), ("Largest files", "largest"), ("No files", "none"))))
        f3.addRow("Recent of", self.combo("recent_scope", (("This window (as in web browser)", "window"), ("Every window", "shared"))))
        f3.addRow("Badges beside name", self.combo("badges_max", tuple((f"At most {n}, then +more", n) for n in (1, 2, 3, 4, 6, 8))))
        f3.addRow("Badge position", self.combo("badge_place", (("Between icon and name", "name"), ("Left of icon", "icon"), ("Right of name", "after"))))
        f3.addRow("Badge effect", self.combo("badge_motion", (("Theme's own", "theme"), ("Halo", "halo"), ("Glow", "glow"), ("Pulse", "pulse"), ("Bounce", "bounce"),
                                                              ("Glitter", "glitter"), ("(None)", "none"))))
        from . import theme as _theme_

        f3.addRow("Picture strength", self.slider("background_strength", 0, 100, lambda: _theme_.picture_strength(_theme_.load_theme())))
        f3.addRow("Icon strength", self.slider("icon_boost", 50, 200, lambda: __import__("rill.iconpack", fromlist=["x"]).boost_for(_theme_.load_theme())))
        f3.addRow(self.check("background_effects", "Background effects (Peacock's sway; Ruby, Glass and Iceberg glints)"))
        f3.addRow(self.check("transfer_club", "Copies and moves clubbed in one row (a click shows each)"))
        f3.addRow("Clipboard on copy", self.combo("clipboard_effect", (("Theme's own", "theme"), ("Shimmer", "shimmer"), ("Glow", "glow"), ("Glitter", "glitter"), ("(None)", "none"))))
        f3.addRow("Bookmark mark", self.combo("bookmark_place", (("Right end of row", "end"), ("Right of name", "after"), ("Left of icon", "icon"), ("(None)", "none"))))
        f3.addRow("Toolbar icon", self.combo("icon_style", (("Line (one set, drawn for theme)", "line"), ("(System)", "system"))))
        from . import i18n

        langs = i18n.languages(self._config_dir())
        f3.addRow("Language", self.combo("language", tuple((name, code) for code, (name, _f) in langs.items())))
        more = QHBoxLayout()
        b1 = QPushButton("Write translation to file...")
        b1.setToolTip("Every word Rill has shown so far, with translations it has, in file to fill in")
        b1.clicked.connect(self._write_language)
        b2 = QPushButton("Language folder")
        b2.setToolTip("Your own language files (.yaml or .po); one named as shipped one (bn.yaml) changes it")
        b2.clicked.connect(lambda: self._open_language_folder())
        more.addWidget(b1)
        more.addWidget(b2)
        more.addStretch()
        f3.addRow("", more)
        return prev
