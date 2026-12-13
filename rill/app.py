from __future__ import annotations

import os
import subprocess
import sys
from pathlib import Path

from PySide6.QtCore import QDir, QEvent, QPoint, QRect, QSize, Qt
from PySide6.QtGui import QAction, QActionGroup, QColor, QIcon, QKeySequence, QPalette, QShortcut
from PySide6.QtWidgets import (
    QApplication,
    QDockWidget,
    QFileDialog,
    QHBoxLayout,
    QMainWindow,
    QStyle,
    QTabBar,
    QTabWidget,
    QToolBar,
    QToolButton,
    QWidget,
)

# Kept alive here so a new window survives even though nothing else holds a reference to it (Qt does not keep a Python-side owner for top-level windows on its own, and a garbage-collected QMainWindow just vanishes).
_open_windows: list[MainWindow] = []


def all_windows() -> list:
    """Every main window open now (a setting shown in each is applied to all)."""
    return [w for w in QApplication.topLevelWidgets() if isinstance(w, MainWindow)]


_window_order: list = []  # Rill's windows, the one used last at the end (Go > Last window)
# Closed tabs and windows, most recent last, for reopening.
_closed_tabs: list[str] = []
_closed_windows: list[list[str]] = []
_resetting = False  # Settings > Reset: closing windows keep nothing
_channel = None  # the transfer channel, when Settings turn it on
_undo_loaded = False  # the undo history of the last run is loaded once, into the first window

from . import bookmarks as bookmarks_module
from . import theme as theme_module
from .clipboard import FileClipboard
from .file_view import (
    DETAILS_LABELS,
    GROUP_LABELS,
    FileView,
    add_sort_menu,
    new_shared_model,
    set_show_hidden,
    set_sort,
)
from .names import place_name, shown_label
from .operations import History
from .resources import asset_path
from .sidebar import Sidebar


def _icon(custom_path: str | None, asset_name: str) -> QIcon:
    if custom_path and Path(custom_path).is_file():
        return QIcon(custom_path)
    return _logo() if asset_name == "logo.png" else QIcon(asset_path(asset_name))


def _logo() -> QIcon:
    """The Rill icon at every size (16 to 256 pixels from the .ico, the PNG as a fallback), for the window and the taskbar."""
    icon = QIcon()
    for name in ("logo.ico", "logo.png"):
        path = asset_path(name)
        if Path(path).is_file():
            icon.addFile(path)
    return icon


def _open_in_default_viewer(path: Path) -> None:
    if sys.platform.startswith("win"):
        os.startfile(str(path))
    elif sys.platform == "darwin":
        subprocess.run(["open", str(path)], check=False)
    else:
        subprocess.run(["xdg-open", str(path)], check=False)


def _sync_pane(win, action, on: bool) -> None:
    try:
        if win.isVisible() and not win._closing:
            action.setChecked(on)
    except RuntimeError:  # the window is already gone
        pass


_SYSTEM_FONT: list = []


_SWITCH: list = []


def _install_theme_switch() -> None:
    """Whichever window is handled or painted makes its own theme the one the program-wide values follow (several windows may wear different themes)."""
    if _SWITCH:
        return
    from PySide6.QtCore import QObject

    watched = frozenset((QEvent.Paint, QEvent.Polish, QEvent.Show, QEvent.FocusIn, QEvent.Enter, QEvent.MouseButtonPress, QEvent.ContextMenu,
                         QEvent.KeyPress, QEvent.WindowActivate))

    class _Switch(QObject):
        def eventFilter(self, obj, event):  # noqa: N802 - Qt override
            if event.type() == QEvent.StyleChange and isinstance(obj, QWidget) and not isinstance(obj, MainWindow) and not obj.property("rill_reapply"):
                # A new style sheet gives a part back the palette it had before the sheet, and that is an old theme's: it takes its window's.
                w = obj.parentWidget()
                for _ in range(40):
                    if w is None or isinstance(w, MainWindow):
                        break
                    w = w.parentWidget()
                pal = getattr(w, "theme", None) and w.theme.palette
                if pal is not None and (obj.palette().color(QPalette.Base) != pal.color(QPalette.Base)
                                        or obj.palette().color(QPalette.Window) != pal.color(QPalette.Window)):
                    obj.setPalette(pal)
                    sheet = obj.styleSheet()
                    if "palette(" in sheet:  # colors read from the palette when the sheet is set: set again, now it is the window's
                        obj.setProperty("rill_reapply", True)
                        try:
                            obj.setStyleSheet("")
                            obj.setPalette(pal)
                            obj.setStyleSheet(sheet)
                        finally:
                            obj.setProperty("rill_reapply", False)
                return False
            if event.type() in watched and isinstance(obj, QWidget):
                w = obj
                for _ in range(40):
                    if isinstance(w, MainWindow):
                        if theme_module.ACTIVE_WINDOW[0] is not w:
                            theme_module.activate(w)
                        pal = w.theme.palette
                        if event.type() == QEvent.Polish and pal is not None and obj is not w and obj.palette().color(QPalette.Base) != pal.color(QPalette.Base):
                            obj.setPalette(pal)  # a part made under a sheet of its own comes with the palette of the application, not its window's
                        break
                    w = w.parentWidget()
                    if w is None:
                        break
            return False

    f = _Switch(QApplication.instance())
    QApplication.instance().installEventFilter(f)
    _SWITCH.append(f)


def _own_theme(fn):
    """A method of one window run with that window's theme in force, the previous one restored after (a loop over windows meets each in its own)."""
    def wrapper(self, *a, **k):
        prev = theme_module.ACTIVE_WINDOW[0]
        if prev is not self:
            theme_module.activate(self)
        try:
            return fn(self, *a, **k)
        finally:
            if prev is not None and prev is not self:
                try:
                    theme_module.activate(prev)
                except RuntimeError:  # the other window is gone
                    pass

    wrapper.__name__ = fn.__name__
    wrapper.__doc__ = fn.__doc__
    return wrapper


HOVER_SWITCH_MS = 600  # how long a dragged item rests on a tab before the tab comes forward
_FILTERED = frozenset((QEvent.MouseMove, QEvent.Leave, QEvent.HoverMove, QEvent.Enter, QEvent.KeyPress, QEvent.KeyRelease, QEvent.Resize, QEvent.DragEnter,
                       QEvent.DragMove, QEvent.DragLeave, QEvent.Drop, QEvent.MouseButtonPress, QEvent.MouseButtonRelease))


class MainWindow(QMainWindow):
    def __init__(self, start_path: str | None = None, private: bool = False, rooted: bool = False, theme: str | None = None) -> None:
        super().__init__()
        self.theme = theme_module.Theme(theme or theme_module.last_theme())  # this window's own look; a new window starts with the one chosen last
        self._arrow_css = self._band_css = self._extra_css = ""
        from .iconpack import PackIcons

        self.icon_provider = PackIcons()  # the file and folder pictures of this window, in its theme's pack
        theme_module.ACTIVE[0] = self.theme.name
        theme_module.ACTIVE_WINDOW[0] = self
        self.setAttribute(Qt.WA_WindowPropagation, True)  # its menus and dialogs wear its colors
        theme_module.apply_theme(QApplication.instance(), self.theme.name, defer_sheet=True, window=self)
        _install_theme_switch()
        self.private = private
        if private:
            from . import privacy

            privacy.window_opened(self, bool(theme_module.load_settings().get("private_flag", True)))
            from PySide6.QtCore import QTimer as _QT

            _QT.singleShot(0, self._private_watch)
        self._closing = False
        self.setWindowTitle("Rill - Cascaded File Viewer - Private" if private else "Rill - Cascaded File Viewer")
        self._private_closed_tabs: list[str] = []  # a private window's own, gone with it
        self.resize(1000, 640)

        self._bookmarks_file = bookmarks_module.ensure_exists(bookmarks_module.default_path())
        self._theme_file = theme_module.ensure_exists()
        self._settings = theme_module.load_settings(self._theme_file)
        self.setWindowIcon(_icon(self._settings["folder_icon_path"], "logo.png"))
        from .iconpack import provider

        provider().thumbnails = bool(self._settings.get("thumbnails", True))
        self._apply_trail()
        if not getattr(provider(), "_set_once", False):
            from .iconpack import resolve

            provider().boost = self._icon_boost(theme_module.load_theme())
            provider().set_pack(*resolve(self._settings.get("icon_pack"), theme_module.load_theme()))
            provider()._set_once = True
        self.model = new_shared_model(self, show_hidden=theme_module.load_show_hidden(self._theme_file))
        from .filemodel import PATTERN

        PATTERN[0] = self._settings.get("pattern", "")
        self.model.set_hiding(self._settings.get("hide_names") or [], theme_module.load_show_hidden(self._theme_file))
        self.clipboard = FileClipboard()
        QApplication.clipboard().dataChanged.connect(self._outside_copy)
        self._clipboard_hooked = True
        self.history = History()
        self._keep_undo()
        self._start_channel()
        self._active_folder = ""
        self.sidebar = Sidebar(self._bookmarks_file)
        self.sidebar.folded_changed.connect(lambda names: self._save_setting("place_folded", names))
        from PySide6.QtCore import QTimer as _QT

        _QT.singleShot(0, lambda: self.sidebar.set_folded(self._settings.get("place_folded", [])))
        self.sidebar.private = private
        if private:  # no Recent in a private window
            self.sidebar.recent.setVisible(False)
        self.sidebar.expand_mode = self._settings.get("place_expand", "in place")
        if self._settings.get("tab_buttons_style") == "one":
            from PySide6.QtCore import QTimer as _T1

            _T1.singleShot(0, lambda: self.tab_buttons_style("one"))
        if self._settings.get("tab_buttons") == "end":
            from PySide6.QtCore import QTimer as _T

            _T.singleShot(0, lambda: self.place_tab_buttons("end"))
        from . import operations as _ops
        from .statusbar import TransferRow

        _ops.name_pattern = self._settings.get("name_pattern") or _ops.NAME_PATTERNS[0][1]
        TransferRow.detail = self._settings.get("transfer_detail", "folders")
        self.sidebar.recent_max = int(self._settings.get("recent_max", 10))
        self.sidebar.recent_scope = self._settings.get("recent_scope", "window")
        self.sidebar.tip_files = self._settings.get("tip_files", "newest")
        from .file_view import _DirectoryArrowDelegate as _DD

        _DD.folder_sizes = bool(self._settings.get("folder_sizes"))
        _DD.show_icons = bool(self._settings.get("show_icons", True))
        from .statusbar import StatusArea as _SA

        _SA.strip_mode = "off"  # the window strip did not switch reliably (TODO.md)
        from .file_view import _DirectoryArrowDelegate as _D

        _D.badges_max = int(self._settings.get("badges_max", 4))
        from .file_view import _Marks

        _Marks.badge_place = self._settings.get("badge_place", "name")
        motion = self._settings.get("badge_motion", "theme")
        _Marks.badge_motion = theme_module.THEME_BADGE_MOTION.get(theme_module.load_theme(), "pulse") if motion == "theme" else motion
        _Marks.bookmark_place = self._settings.get("bookmark_place", "end")
        self.sidebar._fill_recent()
        if private:
            # A violet band across the top tells a private window apart.
            self._band_css = (
                "QMenuBar, QToolBar { background: #4a3a78; color: #f3eeff; border: none; }"
                "QMenuBar::item { background: transparent; color: #f3eeff; }"
                "QMenuBar::item:selected { background: #6a55a8; }"
            )
            self._set_window_sheet()
        self.sidebar.navigate_here.connect(self._open_place)
        self.sidebar.navigate_new_tab.connect(lambda p: self._open_new_tab(p, rooted=True))
        self.sidebar.navigate_new_window.connect(lambda p: self._open_new_window(private=self.private, paths=[p], rooted=True))
        self.sidebar.pin_current.connect(self._pin_current)
        self.sidebar.move_out.connect(self._section_out)
        self.sidebar.badges_changed.connect(lambda: [lst.viewport().update() for v in self._each_view() for lst in v._lists()])
        self.sidebar.section_closed.connect(lambda sec: self._section_actions[sec.name].setChecked(False)
                                            if sec.name in getattr(self, "_section_actions", {}) else sec.setVisible(False))
        self.sidebar.properties.connect(lambda p: self._active_view() and self._active_view()._show_properties(p))

        self.tabs = QTabWidget()
        if private:
            # Every tab name of a private window carries its mark (an emoji, "Private", or both; before or after the name; Settings > Layout > Private mark).
            plain_set, plain_add, plain_insert = QTabWidget.setTabText, QTabWidget.addTab, QTabWidget.insertTab
            # Each page keeps its plain name (page._plain_name); the mark is always put on that afresh, never stripped off the shown text.
            def _named(page, text):
                if page is not None and isinstance(text, str):
                    page._plain_name = text
                return self._private_label(text) if isinstance(text, str) else text

            self.tabs.setTabText = lambda i, text: plain_set(self.tabs, i, _named(self.tabs.widget(i), text))
            self.tabs.addTab = lambda page, *a: plain_add(self.tabs, page, *a[:-1], _named(page, a[-1])) if a and isinstance(a[-1], str) else plain_add(self.tabs, page, *a)
            self.tabs.insertTab = lambda i, page, *a: plain_insert(self.tabs, i, page, *a[:-1], _named(page, a[-1])) if a and isinstance(a[-1], str) else plain_insert(self.tabs, i, page, *a)
        self.tabs.setProperty("folder_tabs", True)  # folder names: never translated
        self.tabs.setTabsClosable(False)  # each tab has Move out and Close of its own (_tab_buttons), as a section of Place
        if private:
            self.setWindowTitle(self._private_label("Rill - Cascaded File Viewer", "title"))
        self.tabs.setMovable(True)
        self.tabs.tabBar().setMouseTracking(True)
        self.tabs.tabBar().installEventFilter(self)
        # A "+" tab after the last one, as in a web browser; choosing it opens a new tab before it.
        self.tabs.setTabPosition({"top": QTabWidget.North, "bottom": QTabWidget.South, "left": QTabWidget.West, "right": QTabWidget.East}[self._settings["tab_position"]])
        self._plus_page = QWidget()
        self.tabs.addTab(self._plus_page, "")
        new_tab, new_win = QToolButton(), QToolButton()
        self._new_tab_button, self._new_window_button = new_tab, new_win
        
        new_tab.setToolTip("New tab (Ctrl+T)")
        new_tab.clicked.connect(lambda: self._open_new_tab(self._new_tab_place()))
        
        new_win.setToolTip("New window (Ctrl+N)")
        new_win.clicked.connect(lambda: self._open_new_window(private=self.private))
        for b in (new_tab, new_win):
            b.setAutoRaise(True)
            b.setIconSize(QSize(16, 16))
            b.setFixedSize(20, 20)
            b.setStyleSheet("QToolButton { padding: 0px; margin: 0px; border: none; }"
                            "QToolButton:hover { background: rgba(128,128,128,0.2); border-radius: 4px; }")
        # Both in one holder, so the gap between them is small and the room at either end even (two separate tab buttons sat at the tab's ends).
        holder = QWidget()
        holder.setObjectName("tabButtons")
        holder.setAttribute(Qt.WA_StyledBackground, True)
        holder.setStyleSheet("QWidget#tabButtons { background: transparent; }")
        row = QHBoxLayout(holder)
        row.setContentsMargins(6, 0, 6, 0)
        row.setSpacing(2)
        row.addWidget(new_tab)
        row.addWidget(new_win)
        # The clipboard with them: hover for recent copies, click for its window, right-click for more (the status line in a window of its own).
        clip = QToolButton()
        clip.setAutoRaise(True)
        clip.setIconSize(QSize(16, 16))
        clip.setFixedSize(20, 20)
        clip.setToolTip("Clipboard: Earlier copies and cuts (Ctrl+Alt+`); right-click for more")
        clip.setStyleSheet("QToolButton { padding: 0px; margin: 0px; border: none; }"
                           "QToolButton:hover { background: rgba(128,128,128,0.2); border-radius: 4px; }")
        clip.clicked.connect(lambda: self._active_view() and self._active_view()._clipboard_window())
        clip.setContextMenuPolicy(Qt.CustomContextMenu)
        clip.customContextMenuRequested.connect(self._clip_menu)
        clip.installEventFilter(self)
        self._clip_button = clip
        new_tab.installEventFilter(self)
        # Clipboard sits on the toolbar, after Search (placed once it exists).
        clip.setStyleSheet("")
        clip.setFixedSize(QSize())
        clip.setMinimumSize(0, 0)
        clip.setMaximumSize(16777215, 16777215)
        clip.setToolTip("Clipboard (Ctrl+Alt+`)")
        from PySide6.QtCore import QTimer as _QTc

        _QTc.singleShot(0, self._clip_to_toolbar)
        holder.setFixedSize(6 + 20 + 2 + 20 + 6, 22)
        self._tab_buttons = holder
        self.tabs.tabBar().setTabButton(0, QTabBar.LeftSide, holder)
        self.tabs.tabBar().setTabButton(0, QTabBar.RightSide, None)  # no close button on it
        self.tabs.tabBar().setElideMode(Qt.ElideMiddle)
        self.tabs.tabBar().setUsesScrollButtons(True)
        self.tabs.tabBar().setIconSize(QSize(18, 18))
        self.tabs.tabBar().tabMoved.connect(lambda *_: self._keep_plus_last())
        self.tabs.currentChanged.connect(lambda _i: self._fit_tabs())
        self.tabs.installEventFilter(self)
        self.tabs.tabBar().setContextMenuPolicy(Qt.CustomContextMenu)
        self.tabs.tabBar().customContextMenuRequested.connect(self._tab_menu)
        self.tabs.tabBar().installEventFilter(self)
        self.tabs.tabBar().setAcceptDrops(True)
        self._fit_tabs()
        self._drag_from = None
        self.tabs.currentChanged.connect(self._on_current_tab_changed)

        self.setCentralWidget(self.tabs)
        self._dock = QDockWidget("Places", self)
        self._dock.setTitleBarWidget(QWidget())  # no title strip: more room for Place
        self._dock.setObjectName("places")
        self._dock.setWidget(self.sidebar)
        self._dock.setFeatures(QDockWidget.DockWidgetClosable)  # kept on the left (other sides: long-term TODO)
        self._dock.setAllowedAreas(Qt.LeftDockWidgetArea)
        self._dock.dockLocationChanged.connect(self._on_dock_moved)
        self._place_sidebar("left")  # other sides: long-term TODO

        self._init_toolbar()
        self._init_view_menu()
        self._apply_app_look()
        self._apply_arrows()
        self._apply_progress()
        self._apply_density()
        self._apply_view_style()
        self._tint_toolbar()
        self._open_new_tab(start_path or QDir.homePath(), rooted=rooted and bool(start_path))

        self._init_edit_menu()
        self._init_file_menu()
        self._init_go_menu()
        self._init_window_keys()
        self._tab_now = self.tabs.currentWidget()
        self.tabs.currentChanged.connect(self._remember_tab)

    def _place_status_window(self, where: str) -> None:
        """The status line in the window, or apart in a window of its own (with a title bar, or without one)."""
        self._save_setting("status_window", where)
        view = self._active_view()
        if view is None:
            return
        st = view.status
        if st._window is not None:
            st.toggle_detached()  # back home first
        if where != "attached":
            st.toggle_detached(headless=where == "headless")

    def _place_by_sections(self) -> None:
        """Place shown while any of its sections is ticked."""
        on = any(a.isChecked() for a in self._section_actions.values())
        if self._dock.isVisible() != on:
            self._dock.setVisible(on)
        self._save_setting("show_place", on)

    def _fill_sound_menu(self, menu, action: str) -> None:
        """An action's tones (one ticked), then Test and Default."""
        from . import sounds

        menu.clear()
        group = QActionGroup(menu)
        now = sounds.tone_for(action)
        for tone in list(sounds.TONES) + ["(None)"]:
            a = menu.addAction(tone, lambda t=tone: self._set_sound(action, t))
            a.setCheckable(True)
            a.setChecked(tone == now)
            group.addAction(a)
        menu.addSeparator()
        menu.addAction("Test", lambda: sounds.play(action))
        menu.addAction("Default", lambda: self._set_sound(action, None))

    def _set_sound(self, action: str, tone: str | None) -> None:
        from . import sounds

        chosen = dict(self._settings.get("sound_for") or {})
        if tone is None:
            chosen.pop(action, None)
            sounds.CHOSEN.pop(action, None)
        else:
            chosen[action] = tone
            sounds.CHOSEN[action] = tone
        self._save_setting("sound_for", chosen)
        sounds.play(action)  # heard as chosen

    def _fill_language_menu(self) -> None:
        from . import i18n

        m = self._language_menu
        m.clear()
        group = QActionGroup(m)
        current = self._settings.get("language", "en-US")
        for code, (name, _f) in i18n.languages(theme_module.theme_path().parent).items():
            act = m.addAction(name, lambda c=code: self._set_language(c))
            act.setProperty("no_tr", True)  # a language is named in itself
            act.setCheckable(True)
            act.setChecked(code == current)
            group.addAction(act)

    def _set_language(self, code: str) -> None:
        """The whole window in another language at once, with that language's own font (Settings: language)."""
        from . import i18n

        self._save_setting("language", code)
        self.language_changed(code)

    @staticmethod
    def language_changed(code: str) -> None:
        """Every window in the language now (the menu and Settings > Language both come here): the words, the font, the headings of the Place pane and the status lines, at once and without a hover."""
        from . import i18n

        i18n.install(QApplication.instance(), code, theme_module.theme_path().parent)
        for win in all_windows():
            win._apply_app_look()
            win.sidebar.reload()
            for v in win._each_view():
                v._update_status(v.current_path())
        i18n.retranslate_all(QApplication.instance())  # what the look and the reload set anew

    def _init_go_menu(self) -> None:
        """Go: Back and Forward (each tab keeps its own history), Up and Down, Home; then the tab and the window used last."""
        from PySide6.QtWidgets import QMenu

        go = QMenu("&Go", self)
        for label, keys, fn in (
            ("Back", "Alt+Left", lambda: self._active_view_do("go_back")),
            ("Forward", "Alt+Right", lambda: self._active_view_do("go_forward")),
            ("Up", "Alt+Up", lambda: self._active_view_do("navigate_up")),
            ("Down", "Alt+Down", lambda: self._active_view_do("navigate_down")),
            ("Home", "Alt+Home", lambda: self._navigate_active_tab(QDir.homePath())),
            (None, None, None),
            ("Last tab", "Alt+L", self._last_tab),
            ("Last window", "Alt+Shift+L", self._last_window),
        ):
            if label is None:
                go.addSeparator()
                continue
            # The keys belong to the toolbar and the tab; the menu shows them (Last tab and Last window are the menu's own).
            act = go.addAction(f"{label}\t{keys}", fn)
            if label.startswith("Last") or label == "Other half":
                act.setShortcut(QKeySequence(keys))
                act.setShortcutContext(Qt.WindowShortcut)
                go.removeAction(act)
                act.setText(label)
                go.addAction(act)
        bar = self.menuBar()
        before = next((a for a in bar.actions() if a.text().replace("&", "") in ("Settings", "Help")), None)
        bar.insertMenu(before, go) if before is not None else bar.addMenu(go)

    def _remember_tab(self, index: int) -> None:
        w = self.tabs.widget(index)
        if w is not self._plus_page and w is not getattr(self, "_tab_now", None):
            self._tab_before, self._tab_now = getattr(self, "_tab_now", None), w

    def _other_half(self) -> None:
        """Ctrl+Shift+\\: To the other view of a split tab (the toolbar then works there)."""
        host = self.tabs.currentWidget()
        twin = getattr(host, "twin", None)
        if twin is None:
            self.say_here("This tab is not split (Ctrl+\\ splits it)")
            return
        go = host if self._active_view() is twin else twin
        self._active_half = go
        lists = [w for w in go.columns.findChildren(QWidget) if w.__class__.__name__ in ("_MillerListRow",) and w.isVisible()]
        (lists[-1] if lists else go.columns).setFocus()

    def _last_tab(self) -> None:
        """Alt+L: The tab used before this one (again: back)."""
        before = getattr(self, "_tab_before", None)
        i = self.tabs.indexOf(before) if before is not None else -1
        if i >= 0:
            self.tabs.setCurrentIndex(i)
        else:
            self.say_here("No other tab used yet")

    def _last_window(self) -> None:
        """Alt+Shift+L: The Rill window used before this one."""
        others = [w for w in _window_order if w is not self and w in _open_windows and w.isVisible()]
        if others:
            w = others[-1]
            if w.isMinimized():
                w.showNormal()
            w.raise_()
            w.activateWindow()
        else:
            self.say_here("No other window open")

    def changeEvent(self, event) -> None:
        if event.type() == QEvent.ActivationChange and self.isActiveWindow():
            if self in _window_order:
                _window_order.remove(self)
            _window_order.append(self)
        super().changeEvent(event)


    def _init_window_keys(self) -> None:
        win = Qt.WindowShortcut
        for keys, fn in (
            ("Ctrl+Tab", lambda: self._step_tab(1)),
            ("Ctrl+Shift+Tab", lambda: self._step_tab(-1)),
            ("Ctrl+PgDown", lambda: self._step_tab(1)),
            ("Ctrl+PgUp", lambda: self._step_tab(-1)),
            ("Ctrl+Alt+1", lambda: self._set_cascade("ltr")),
            ("Ctrl+Alt+2", lambda: self._set_cascade("rtl")),
            ("Ctrl+Alt+3", lambda: self._set_cascade("ttb")),
            ("Ctrl+Alt+Left", lambda: self._snap("left")),
            ("Ctrl+Alt+Right", lambda: self._snap("right")),
            ("Ctrl+Alt+Up", lambda: self._snap("top")),
            ("Ctrl+Alt+Down", lambda: self._snap("bottom")),
            ("F6", self._toggle_address),
            ("Shift+F6", self._toggle_address),
            ("F1", self._show_keys),
        ):
            QShortcut(QKeySequence(keys), self, activated=fn, context=win)
        # Ctrl + digits picks a tab by number: Ctrl+3 is the third; holding Ctrl and typing 1 then 2 is the twelfth (taken when Ctrl is let go).
        self._tab_digits = ""
        QApplication.instance().installEventFilter(self)

    def _panes(self) -> list:
        """The panes Tab and F6 step through, in reading order."""
        view = self._active_view()
        out = []
        if self._dock.isVisible():
            sec = next((s for s in self.sidebar.sections() if s.isVisible() and s.count()), None)
            if sec is not None:
                out.append(sec.list)
        if view is not None:
            out.append(view.address_bar)
            lists = [w for w in view.columns.findChildren(QWidget) if w.__class__.__name__ == "_MillerListRow" and w.isVisible()]
            current = next((w for w in lists if w.hasFocus()), None)
            out.append(current or (lists[-1] if lists else view.columns))
            if view.status.isVisible():
                out.append(view.status.clip_btn)
        return out

    def _style_slider(self, sl, theme=None) -> None:
        """The theme's mark for the part done and the handle, a faint groove for the rest."""
        theme = theme or self._settings.get("theme")
        mark = theme_module.TAB_MARK.get(theme) or self.palette().highlight().color().name()
        sl.setStyleSheet(
            "QSlider::groove:horizontal { height: 4px; border-radius: 2px; background: rgba(128,128,128,0.35); }"
            f" QSlider::sub-page:horizontal {{ height: 4px; border-radius: 2px; background: {mark}; }}"
            f" QSlider::handle:horizontal {{ width: 14px; height: 14px; margin: -6px 0; border-radius: 7px; background: {mark};"
            " border: 2px solid palette(base); }"
            " QSlider::groove:vertical { width: 4px; border-radius: 2px; background: rgba(128,128,128,0.35); }"
            f" QSlider::add-page:vertical {{ width: 4px; border-radius: 2px; background: {mark}; }}"
            f" QSlider::handle:vertical {{ width: 14px; height: 14px; margin: 0 -6px; border-radius: 7px; background: {mark};"
            " border: 2px solid palette(base); }"
            f" QSlider::handle:hover {{ border-color: {mark}; }}")

    def _toggle_address(self) -> None:
        """F6, as in a web browser: Into the address bar (its path ready to edit); again, back to the list it came from."""
        view = self._active_view()
        if view is None:
            return
        focus = QApplication.focusWidget()
        bar = view.address_bar
        if focus is not None and (focus is bar or bar.isAncestorOf(focus)):
            back = getattr(self, "_before_address", None)
            try:
                if back is not None and back.isVisible():
                    back.setFocus(Qt.TabFocusReason)
                    return
            except RuntimeError:
                pass
            lists = [w for w in view.columns.findChildren(QWidget) if w.__class__.__name__ == "_MillerListRow" and w.isVisible()]
            (lists[-1] if lists else view.columns).setFocus(Qt.TabFocusReason)
            return
        self._before_address = focus
        bar.start_editing()

    def _step_pane(self, step: int) -> None:
        panes = self._panes()
        if not panes:
            return
        focus = QApplication.focusWidget()
        k = next((i for i, w in enumerate(panes) if w is focus or (focus is not None and w.isAncestorOf(focus))), -1)
        target = panes[(k + step) % len(panes)]
        target.setFocus(Qt.TabFocusReason)
        # The address bar shows its path as text when it gets the keys.
        if hasattr(target, "start_editing") and step:
            pass

    def _show_welcome(self, first: bool = False) -> None:
        """A page of a few lines for a new user: shown once at the first start, found again in Help > Welcome."""
        from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout

        from .i18n import t

        lines = [t("Folders open as columns: a click on a folder opens it to the right."),
                 t("Ctrl+T opens a tab, Ctrl+N a window, F1 lists every key."),
                 # edition: remote
                 t("Ctrl+Shift+R opens a place on another computer."),
                 # edition: end
                 ]
        dlg = QDialog(self)
        dlg.setWindowTitle(t("Welcome"))
        lay = QVBoxLayout(dlg)
        for line in lines:
            label = QLabel(line)
            label.setWordWrap(True)
            lay.addWidget(label)
        box = QDialogButtonBox(QDialogButtonBox.Ok)
        box.accepted.connect(dlg.accept)
        lay.addWidget(box)
        self._welcome = dlg  # kept for a test; the dialog is modal on the window
        if first:
            self._save_setting("welcome_seen", True)  # once: closing it by any means counts
        dlg.exec()

    def _show_keys(self) -> None:
        """Help > Keyboard shortcut (F1): Every key, grouped."""
        from PySide6.QtWidgets import QDialog, QTreeWidget, QTreeWidgetItem, QVBoxLayout

        from .keys import KEYS

        dlg = QDialog(self)
        from .i18n import t

        dlg.setWindowTitle(t("Keyboard shortcut"))
        dlg.resize(560, 560)
        tree = QTreeWidget()
        tree.setHeaderLabels([t("Keys"), t("Does")])
        tree.setColumnWidth(0, 230)
        for group, rows in KEYS:
            head = QTreeWidgetItem([t(group)])
            f = head.font(0)
            f.setBold(True)
            head.setFont(0, f)
            tree.addTopLevelItem(head)
            for keys, does in rows:
                head.addChild(QTreeWidgetItem([keys, t(does)]))
            head.setExpanded(True)
        QVBoxLayout(dlg).addWidget(tree)
        dlg.show()

    def _clip_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu

        view = self._active_view()
        if view is None:
            return
        m = QMenu(self)
        m.addAction("Clipboard window", view._clipboard_window)
        m.addAction("Status line in its own window", view.status.toggle_detached)
        m.exec(self._clip_button.mapToGlobal(pos))

    def _fit_tabs(self) -> None:
        """Every tab the same width, sharing the bar: Wider with few tabs, narrower with many (names shortened in the middle), never jumping with the length of a name. The last tab holds New tab and New window."""
        assets = (Path(__file__).parent / "assets").as_posix()
        style = getattr(self, "_close_css", "") or (
            f"QTabBar::close-button {{ image: url({assets}/close.svg); subcontrol-position: right; border-radius: 7px; }}"
            f"QTabBar::close-button:hover {{ image: url({assets}/close-hover.svg); }}"
        )
        if self.tabs.tabPosition() in (QTabWidget.North, QTabWidget.South):
            n = max(self._n_tabs(), 1)
            room = max(self.tabs.width() - 70, 200)
            w = int(max(90, min(220, room / n - 6)))
            # Compact: the tab just tall enough for its text.
            style += (f"QTabBar::tab {{ width: {w}px; height: {getattr(self, '_tab_height', 24)}px; padding: 0px 8px; margin-top: 2px; }}"
                      f" QTabBar::tab:last {{ width: {32 if getattr(self, '_one_button', False) else 58}px; min-width: {32 if getattr(self, '_one_button', False) else 58}px;"
                      f" max-width: {32 if getattr(self, '_one_button', False) else 58}px; padding: 0px;"
                      " border: none; background: transparent; margin-left: 2px; }")
        else:
            style += " QTabBar::tab:last { border: none; background: transparent; }"
        # Rounded corners on the tabs (Settings: corners, round, small or square), as on the window itself.
        radius = self._corner_radius()
        if radius:
            style += f" QTabBar::tab {{ border-top-left-radius: {radius}px; border-top-right-radius: {radius}px; }}"
        divider = self._settings.get("tab_divider") or theme_module.THEME_DIVIDER.get(self._settings.get("theme", ""), "faint")
        if divider != "line":
            edge = "transparent" if divider == "none" else "rgba(128, 128, 128, 0.22)"
            side = ("left", "right") if self.tabs.tabPosition() in (QTabWidget.North, QTabWidget.South) else ("top", "bottom")
            style += (f" QTabBar::tab:!last {{ border-{side[0]}: 1px solid transparent; border-{side[1]}: 1px solid {edge}; }}")
            # The first tab's divider on its other side too: It stands apart from Place beside it (a theme without dividers keeps none).
            style += f" QTabBar::tab:first {{ border-{side[0]}: 1px solid {edge}; }}"
        if style != getattr(self, "_tab_style", ""):
            self._tab_style = style
            self.tabs.setStyleSheet(style)

    def resizeEvent(self, event) -> None:
        super().resizeEvent(event)
        if hasattr(self, "_plus_page"):
            self._fit_tabs()

    def _chooser(self, toolbar, icon, tip, key, options, apply) -> QToolButton:
        """An icon on the toolbar with a menu of exclusive choices."""
        from PySide6.QtWidgets import QMenu

        b = QToolButton()
        b.setIcon(icon)
        b.setToolTip(tip)
        b.setAutoRaise(True)
        b.setPopupMode(QToolButton.InstantPopup)
        b.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0; }")
        m = QMenu(b)
        group = QActionGroup(m)
        for label, value in options:
            a = m.addAction(label)
            a.setCheckable(True)
            a.setChecked(self._settings.get(key) == value)
            group.addAction(a)
            a.triggered.connect(lambda _=False, v=value: (self._save_setting(key, v), apply(v)))
        b.setMenu(m)
        toolbar.addWidget(b)
        return b

    def _apply_view_style(self, _value=None) -> None:
        __import__("rill.file_view", fromlist=["x"])._DirectoryArrowDelegate.sizes_changed()  # rows measured again for the new look
        from .file_view import _DirectoryArrowDelegate

        by = self._settings.get("group_by", "none")
        _DirectoryArrowDelegate.group_by = by
        _DirectoryArrowDelegate.details = self._settings.get("details", "none")
        _DirectoryArrowDelegate.detail_fields = list(self._settings.get("detail_fields") or ["size", "modified"])
        if by == "regex" and _value is not None and not self._ask_pattern():
            by = "none"
            self._save_setting("group_by", by)
            _DirectoryArrowDelegate.group_by = by
        if by != "none" and _value is not None:
            # Grouping sorts by the same thing, so each group is together.
            self._set_sort(by, self._settings.get("sort_descending", False), ask=False)
        for view in self._each_view():
            if hasattr(view.columns, "regrid"):
                view.columns.regrid()
            for lst in view.columns.findChildren(QWidget):
                if hasattr(lst, "doItemsLayout"):
                    lst.doItemsLayout()
                    lst.viewport().update()

    def _set_status_shown(self, mode: str) -> None:
        for status in self._each_status():
            status.set_mode(mode)

    def _set_status_line(self, on: bool) -> None:
        """The status line shown or hidden for room, in every view of this window (a hidden one still comes up for a question; copies go on unseen)."""
        self._save_setting("show_status_line", on)
        for status in self._each_status():
            status.reopen() if on else status.hide_line()

    def _set_menu_bar(self, on: bool) -> None:
        self.menuBar().setVisible(on)
        self._menu_button_action.setVisible(not on)
        self._save_setting("show_menu_bar", on)

    def _n_tabs(self) -> int:
        """Tabs with a folder in them (not the "+")."""
        return self.tabs.count() - 1

    def tab_buttons_style(self, style: str) -> None:
        """Side by side (New tab, New window, Clipboard), or one button: New tab, with the three in a small list when the pointer rests on it."""
        one = style == "one"
        self._new_window_button.setVisible(not one)
        holder = self._tab_buttons
        holder.setFixedSize(6 + 20 + 6 if one else 6 + 20 + 2 + 20 + 6, 22)
        self._one_button = one
        self._tab_style = ""
        self._fit_tabs()

    def _stack_menu(self) -> None:
        """The three, one under another, under the New tab button."""
        from PySide6.QtWidgets import QMenu

        from . import icons

        ink = icons.ink_for(self.palette())
        m = QMenu(self)
        m.addAction(icons.icon("new tab", ink), "New tab\tCtrl+T", lambda: self._open_new_tab(self._new_tab_place()))
        m.addAction(icons.icon("new window", ink), "New window\tCtrl+N", lambda: self._open_new_window(private=self.private))
        view = self._active_view()
        if view is not None:
            m.addAction(icons.icon("clipboard", ink), "Clipboard\tCtrl+Alt+`", view._clipboard_window)
        b = self._new_tab_button
        m.exec(b.mapToGlobal(b.rect().bottomLeft()))

    def place_tab_buttons(self, where: str) -> None:
        """New tab, New window and the clipboard: After the last tab (they move with the tabs, and scroll with many), or at the right end of the bar (always in view)."""
        bar = self.tabs.tabBar()
        plus = self.tabs.indexOf(self._plus_page)
        holder = self._tab_buttons
        if where == "end":
            bar.setTabButton(plus, QTabBar.LeftSide, None)
            holder.setParent(None)
            self.tabs.setCornerWidget(holder, Qt.TopRightCorner)
            holder.show()
            bar.setTabVisible(plus, False)
        else:
            if self.tabs.cornerWidget(Qt.TopRightCorner) is holder:
                self.tabs.setCornerWidget(None, Qt.TopRightCorner)
            bar.setTabVisible(plus, True)
            bar.setTabButton(plus, QTabBar.LeftSide, holder)
            holder.show()
        self._tab_style = ""
        self._fit_tabs()

    def _keep_plus_last(self) -> None:
        i = self.tabs.indexOf(self._plus_page)
        if i != self.tabs.count() - 1:
            self.tabs.tabBar().moveTab(i, self.tabs.count() - 1)

    def eventFilter(self, obj, event) -> bool:
        try:
            return self._filter(obj, event)
        except RuntimeError:  # the window is already gone (quitting)
            return False

    def _private_watch(self) -> None:
        """A private window closes by itself after a longest time open or a time without use (Settings: private_max_minutes, private_idle_minutes; 0: never). A minute before, the status line asks; Keep open gives 30 minutes more."""
        import time

        from PySide6.QtCore import QObject, QTimer

        self._opened_at = self._used_at = time.monotonic()
        self._private_extra = 0.0
        self._private_warned = False
        win = self

        class _Use(QObject):
            def eventFilter(self, obj, event):  # noqa: N802 - Qt override
                if event.type() in (QEvent.KeyPress, QEvent.MouseButtonPress, QEvent.Wheel) and hasattr(obj, "window") and callable(obj.window) and obj.window() is win:
                    win._used_at = time.monotonic()
                return False

        self._use_watch = _Use(self)
        QApplication.instance().installEventFilter(self._use_watch)
        self._private_timer = QTimer(self)
        self._private_timer.timeout.connect(self._private_tick)
        self._private_timer.start(15000)

    def _private_tick(self) -> None:
        import time

        now = time.monotonic()
        most = float(self._settings.get("private_max_minutes") or 0) * 60
        idle = float(self._settings.get("private_idle_minutes") or 0) * 60
        left = []
        if most:
            left.append(self._opened_at + most + self._private_extra - now)
        if idle:
            left.append(self._used_at + idle + self._private_extra - now)
        if not left:
            return
        soon = min(left)
        if soon <= 0:
            self.close()  # private: no question
        elif soon <= 60 and not self._private_warned and self._active_view() is not None:
            self._private_warned = True

            def keep(yes, _all=False):
                if yes:
                    self._private_extra += 30 * 60
                    self._private_warned = False

            self._active_view().status.ask("This private window closes in a minute", keep, ok="Keep open")

    def _hover_switch(self, index: int) -> None:
        """A dragged item resting on a tab brings that tab forward after a short delay (so it can be dropped there); moving off or dropping cancels."""
        from PySide6.QtCore import QTimer

        if index == getattr(self, "_hover_index", -1) and index >= 0:
            return  # still on the same tab: the wait goes on (a drag sends moves all the time)
        self._hover_index = index
        self._hover_token = token = getattr(self, "_hover_token", 0) + 1
        if index < 0 or self.tabs.widget(index) is self._plus_page or index == self.tabs.currentIndex():
            return
        QTimer.singleShot(HOVER_SWITCH_MS, lambda: token == self._hover_token and index < self.tabs.count() and self.tabs.setCurrentIndex(index))

    def _filter(self, obj, event) -> bool:
        if event.type() not in _FILTERED:  # Paint, timer and layout events are most of the traffic: they are none of this filter's business
            return False
        if obj is self.tabs.tabBar() and event.type() in (QEvent.MouseMove, QEvent.Leave, QEvent.HoverMove):
            # A tab's own Move out and Close show while the pointer is over that tab.
            self._show_tab_buttons(obj.tabAt(event.position().toPoint()) if event.type() != QEvent.Leave else -1)
            return False
        if obj is getattr(self, "_new_tab_button", None) and getattr(self, "_one_button", False):
            kind = event.type()
            if kind == QEvent.Enter:
                from PySide6.QtCore import QTimer

                self._stack_wait = token = getattr(self, "_stack_wait", 0) + 1
                # The menu of the three comes after the pointer has rested on the button; a click or leaving in the meantime cancels it (a menu that came up
                # right after a click, over the new tab, was the little window that flickered).
                QTimer.singleShot(self._ms("hover_stack_ms"), lambda: token == self._stack_wait and obj.underMouse() and self._stack_menu())
            elif kind in (QEvent.MouseButtonPress, QEvent.MouseButtonRelease, QEvent.Leave):
                self._stack_wait = getattr(self, "_stack_wait", 0) + 1
            return False
        if event.type() in (QEvent.Enter, QEvent.Leave) and obj.property("hover_wired") and self._hover_effect() == "enlarge":
            # Only Enlarge touches the size, measured afresh each time.
            # The button keeps its box (nothing beside it moves); only the icon grows inside it. The size before is kept once per hover, so an Enter without a Leave (a popup took the mouse) never grows it twice.
            if event.type() == QEvent.Enter and not obj.property("enlarged"):
                obj.setProperty("enlarged", True)
                obj.setProperty("base_icon_size", obj.iconSize())
                obj.setFixedSize(obj.size())
                obj.setIconSize(obj.iconSize() * 1.2)
            elif event.type() == QEvent.Leave and obj.property("enlarged"):
                obj.setProperty("enlarged", False)
                obj.setIconSize(obj.property("base_icon_size"))
                obj.setMinimumSize(0, 0)
                obj.setMaximumSize(16777215, 16777215)
            if obj is not getattr(self, "_clip_button", None):
                return False
        if obj is getattr(self, "_clip_button", None):
            if event.type() == QEvent.Enter:
                from PySide6.QtCore import QTimer

                QTimer.singleShot(self._ms("hover_clipboard_ms"), lambda: obj.underMouse() and self._active_view() and self._active_view()._clipboard_menu())
            return False
        bar = self.tabs.tabBar()
        if event.type() == QEvent.KeyPress and event.key() in (Qt.Key_Tab, Qt.Key_Backtab) and not (event.modifiers() & Qt.ControlModifier):
            from PySide6.QtWidgets import QLineEdit

            focus = QApplication.focusWidget()
            if self.isActiveWindow() and focus is not None and self.isAncestorOf(focus) and not isinstance(focus, QLineEdit):
                self._step_pane(-1 if event.key() == Qt.Key_Backtab or event.modifiers() & Qt.ShiftModifier else 1)
                return True
        if obj is self.tabs and event.type() == QEvent.Resize:
            self._fit_tabs()
            return False
        if obj is bar:
            if event.type() in (QEvent.DragEnter, QEvent.DragMove):
                from .file_view import droppable

                if droppable(event.mimeData()):
                    self._hover_switch(bar.tabAt(event.position().toPoint()))
                    event.acceptProposedAction()
                    return True
            if event.type() == QEvent.DragLeave:
                self._hover_switch(-1)
            if event.type() == QEvent.Drop:
                self._hover_switch(-1)
                i = bar.tabAt(event.position().toPoint())
                view = self.tabs.widget(i) if i >= 0 else None
                if isinstance(view, FileView):
                    move = view.drop(event.mimeData(), view.current_folder_path(), event.modifiers())
                    event.setDropAction(Qt.MoveAction if move else Qt.CopyAction)
                    event.accept()
                # edition: remote
                elif hasattr(view, "_drop"):
                    view._drop(event)  # a remote tab takes it as its own list does
                # edition: end
                return True
            if event.type() == QEvent.MouseButtonPress and event.button() == Qt.LeftButton:
                self._drag_from = bar.tabAt(event.position().toPoint())
            elif event.type() == QEvent.MouseButtonRelease and self._drag_from is not None:
                i, self._drag_from = self._drag_from, None
                pos = event.position().toPoint()
                if i >= 0 and self.tabs.widget(i) is not self._plus_page and not bar.rect().adjusted(-40, -40, 40, 40).contains(pos):
                    gp = bar.mapToGlobal(pos)
                    if not self._drop_tab(i, gp):
                        self._detach(i, gp)
                    return True
            return False
        if not self.isActiveWindow():
            return False
        if event.type() == QEvent.KeyPress and event.modifiers() == Qt.ControlModifier and Qt.Key_0 <= event.key() <= Qt.Key_9:
            self._tab_digits += chr(event.key())
            return True
        if event.type() == QEvent.KeyRelease and event.key() == Qt.Key_Control and self._tab_digits:
            n = int(self._tab_digits)
            self._tab_digits = ""
            if 1 <= n <= self._n_tabs():
                self.tabs.setCurrentIndex(n - 1)
            return True
        return False

    def _step_tab(self, step: int) -> None:
        if self._n_tabs():
            self.tabs.setCurrentIndex((self.tabs.currentIndex() + step) % self._n_tabs())

    def _set_cascade(self, direction: str) -> None:
        for a in self._cascade_actions:
            a.setChecked(a.data() == direction)
        self._on_set_cascade_direction(direction)

    def _snap(self, side: str) -> None:
        """Exactly half the screen, on the side asked for."""
        area = self.screen().availableGeometry()
        x, y, w, h = area.x(), area.y(), area.width(), area.height()
        rect = {"left": (x, y, w // 2, h), "right": (x + w // 2, y, w - w // 2, h),
                "top": (x, y, w, h // 2), "bottom": (x, y + h // 2, w, h - h // 2)}[side]
        self.showNormal()
        self.setGeometry(*rect)
        # The frame comes on top of the geometry; take it off so the outer edge lands on the half exactly.
        frame = self.frameGeometry()
        dx, dy = frame.width() - self.width(), frame.height() - self.height()
        self.setGeometry(rect[0] + dx // 2, rect[1] + dy - dx // 2, rect[2] - dx, rect[3] - dy)


    def _init_edit_menu(self) -> None:
        edit = self.menuBar().addMenu("&Edit")
        self.menuBar().insertMenu(self.menuBar().actions()[0], edit)
        for label, method, keys in (
            ("Undo", "undo", "Ctrl+Z"),
            ("Redo", "redo", "Ctrl+Y"),
            (None, None, None),
            ("Cutting", "_cut_current", "Ctrl+X"),
            ("Copying", "_copy_current", "Ctrl+C"),
            ("Pasting", "_paste", "Ctrl+V"),
            (None, None, None),
            ("New folder", "_new_folder", "Ctrl+Shift+N"),
            ("Renaming", "_rename_current", "F2"),
            ("Moving to Recycle Bin", "_delete_current", "Delete"),
            ("Permanent deletion", None, "Shift+Delete"),
            (None, None, None),
            ("Properties", "_properties_current", "Alt+Enter"),
            (None, None, None),
            ("Search...", "_open_search", "Ctrl+F"),
            ("Filter", "_open_filter", "Ctrl+I"),
            ("Search inside files...", "_open_content_search", "Ctrl+Shift+F"),
        ):
            if label is None:
                edit.addSeparator()
                continue
            # The tab's own shortcuts do the work; the menu shows them.
            if method is None:
                edit.addAction(f"{label}\t{keys}", lambda: self._active_view() and self._active_view()._delete_current(permanent=True))
            elif hasattr(self, method):
                edit.addAction(f"{label}\t{keys}", getattr(self, method))
            else:
                edit.addAction(f"{label}\t{keys}", lambda m=method: self._active_view_do(m))

    def _outside_copy(self) -> None:
        """Files copied or cut in Explorer (or any program) join the history, and paste here as they would there."""
        try:
            mime = QApplication.clipboard().mimeData()
        except RuntimeError:
            return
        if mime is None or not mime.hasUrls():
            return
        paths = [u.toLocalFile() for u in mime.urls() if u.isLocalFile()]
        # Copied in a Rill window: whether that window was private (a paste in the other kind asks first); copied elsewhere: unknown.
        flag = mime.data("application/x-rill-private")
        if paths:
            self.clipboard.private = (bytes(flag) == b"1") if flag else None
        if not paths or paths == self.clipboard.paths:
            return
        # Windows marks a cut with "Preferred DropEffect" = 2 (move).
        effect = mime.data('application/x-qt-windows-mime;value="Preferred DropEffect"')
        cut = bool(effect) and effect.data()[:1] == b"\x02"
        self.clipboard.set(paths, cut=cut, remember=True)

    def _transparency(self) -> None:
        from PySide6.QtWidgets import (
            QComboBox,
            QDialog,
            QDialogButtonBox,
            QFormLayout,
            QLabel,
            QSlider,
        )

        dlg = QDialog(self)
        dlg.setWindowTitle("Transparency")
        form = QFormLayout(dlg)
        which = QComboBox()
        targets = [("This window", self)]
        if self._dock.isFloating():
            targets.append(("Place (floating)", self._dock))
        status = getattr(self._active_view(), "status", None)
        if status is not None and getattr(status, "_window", None) is not None:
            targets.append(("Status (own window)", status._window))
        for label, w in targets:
            which.addItem(label, w)
        slider = QSlider(Qt.Horizontal)
        slider.setRange(30, 100)
        value = QLabel()

        def show_current():
            w = which.currentData()
            slider.setValue(round(w.windowOpacity() * 100))

        def changed(v):
            value.setText(f"{v}%")
            which.currentData().setWindowOpacity(v / 100)
            if which.currentData() is self:
                self._save_setting("opacity", v)

        which.currentIndexChanged.connect(lambda _i: show_current())
        slider.valueChanged.connect(changed)
        show_current()
        changed(slider.value())
        form.addRow("Apply to", which)
        form.addRow("Opacity", slider)
        form.addRow("", value)
        form.addRow(QLabel("Panes become separate windows to be made see-through: Drag Place off the window, or detach the status line (⧉)."))
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(dlg.accept)
        form.addRow(box)
        dlg.exec()

    def _play_icon(self, widget, base: str, frames) -> None:
        """Steps an icon through its frames (40 ms each), then leaves it at the last; only while the theme draws moving icons."""
        if not self._icon_motion:
            return
        from PySide6.QtCore import QTimer

        from . import icons

        ink, accent, look = self._icon_motion
        for k, o in enumerate(frames):
            QTimer.singleShot(40 * k, lambda o=o: widget.setIcon(icons.icon(f"{base}:{o}", ink, accent, look=look)))

    def _fill_pack_menu(self, m=None) -> None:
        """System icons, every pack found, or another folder of pictures."""
        from . import iconpack

        m = m or self._pack_menu
        m.clear()
        chosen = self._settings.get("icon_pack")
        group = QActionGroup(m)
        for label, folder in [("Theme's", None), ("(System)", "system")] + [(n, str(p)) for n, p in iconpack.packs(None).items()]:
            a = m.addAction(label, lambda f=folder: self._set_icon_pack(f))
            a.setCheckable(True)
            a.setChecked(bool(folder == chosen or (folder not in (None, "system") and chosen not in (None, "system") and Path(folder) == Path(chosen))))
            group.addAction(a)


    def _open_folder(self, folder: Path) -> None:
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        folder.mkdir(parents=True, exist_ok=True)
        QDesktopServices.openUrl(QUrl.fromLocalFile(str(folder)))

    def _choose_pack_folder(self) -> None:
        folder = QFileDialog.getExistingDirectory(self, "Icon pack: A folder with folder.png, file.png, pdf.png ...")
        if folder:
            self._set_icon_pack(folder)

    def _apply_name_fit(self, theme_name: str | None = None) -> None:
        """How long names end in a column (the theme's own unless chosen): the lists are built again when it changed."""
        from . import settings30
        from .file_view import _DirectoryArrowDelegate, _HorizontalMillerView

        want = settings30.value(self._settings, "name_fit", theme_name or theme_module.load_theme())
        if want != _DirectoryArrowDelegate.name_fit:
            _DirectoryArrowDelegate.name_fit = _HorizontalMillerView.name_fit = want
            _DirectoryArrowDelegate.sizes_changed()
            self._rebuild_all_tabs()
        for win in all_windows():
            win.sidebar.apply_name_fit()  # the Place pane's entries too

    def _icon_boost(self, theme_name: str) -> int:
        """Brightness of the pack pictures: one's own Icon strength, else the theme's."""
        from .iconpack import boost_for

        own = self._settings.get("icon_boost")
        return int(own) if own is not None else boost_for(theme_name)

    def _apply_look_strength(self, key: str) -> None:
        """Picture strength (the theme's picture behind the window) or Icon strength changed: drawn again at once."""
        if key == "background_strength":
            self._set_theme(self.theme.name)
        else:
            from .iconpack import provider

            provider().boost = self._icon_boost(self.theme.name)
            provider().set_pack(provider().pack(), getattr(provider(), "_tint", None))
            for win in all_windows():
                win.sidebar.reload()
                win._rebuild_all_tabs()

    def _set_icon_pack(self, folder: str | None) -> None:
        from .iconpack import resolve

        self._save_setting("icon_pack", folder)
        for win in all_windows():
            win.icon_provider.boost = win._icon_boost(win.theme.name)
            win.icon_provider.set_pack(*resolve(folder, win.theme.name))
            win.sidebar.reload()
            win._rebuild_all_tabs()

    def _mouse(self) -> None:
        from .options import MouseDialog

        MouseDialog(self._settings, self._save_setting, self).exec()

    def _key_dialog(self) -> None:
        from .customkeys import KeyDialog

        KeyDialog(self._settings, self._save_setting, self).exec()

    def _feature(self) -> None:
        from .feature_dialog import FeatureDialog

        FeatureDialog(self._settings, self._save_setting, self).exec()

    def _behavior(self) -> None:
        from .options import BehaviorDialog

        BehaviorDialog(self._settings, self._save_setting, self).exec()

    def _reset_all(self) -> None:
        """As at the first start: every setting, bookmark, group, badge, Recent and the tabs of last time go (kept aside in a folder beside, in case), and Rill starts again."""
        import datetime
        import shutil
        import sys

        from PySide6.QtCore import QProcess
        from PySide6.QtWidgets import QMessageBox

        folder = self._theme_file.parent
        aside = folder.with_name(f"rill-before-reset-{datetime.datetime.now():%Y%m%d-%H%M%S}")
        from .i18n import t

        # Each sentence on its own, so a language file can carry it.
        box = QMessageBox(QMessageBox.Warning, t("Reset"),
                          t("Every setting goes back to its first value, and every bookmark, group, badge and Recent "
                            "place is removed. All windows close and Rill starts again with one.") + "\n\n"
                          + t(f"The old files are kept in {QDir.toNativeSeparators(str(aside))}."), parent=self)
        go = box.addButton(t("Reset"), QMessageBox.DestructiveRole)
        box.addButton(QMessageBox.Cancel)
        box.exec()
        if box.clickedButton() is not go:
            return
        global _resetting
        _resetting = True
        for w in _open_windows:
            w.close()
        try:
            # File by file (a watched folder cannot be moved on Windows).
            aside.mkdir(parents=True, exist_ok=True)
            for f in folder.iterdir():
                shutil.move(str(f), str(aside / f.name))
        except OSError as exc:
            QMessageBox.warning(None, "Reset", f"Could not reset: {exc}")
            return
        args = sys.argv[1:] if getattr(sys, "frozen", False) else sys.argv
        QProcess.startDetached(sys.executable, args)
        QApplication.instance().quit()

    _SNAP_TIPS = {"left": "Snap: To left half", "right": "Snap: To right half", "back": "Snap: Back where it was"}

    def _show_snap(self) -> None:
        """The Snap button's picture, from the window's icon set (the same ink, size and look as every other toolbar icon): a screen with the half it goes to next filled; Peacock's tail fan."""
        from . import icons

        theme = theme_module.load_theme()
        ink = getattr(self, "_toolbar_ink", None) or icons.ink_for(self.palette())
        accent = None if theme in theme_module.TOOLBAR_INK else icons.ACCENTS.get(theme)
        step = self._snap_step
        self._snap_button.setIcon(icons.icon(f"snap {step}", ink, accent, look=icons.LOOKS.get(theme, "plain")))
        self._snap_button.setIconSize(self._toolbar.iconSize())
        self._snap_button.setToolTip(self._SNAP_TIPS[step])

    def _toggle_terminal_button(self) -> None:
        act = getattr(self, "_terminal_action", None)
        if act is not None:
            act.toggle()

    def _private_skin(self) -> None:
        """A private window wears its theme inside out: the picture behind it inverted (Panda: white spots on black fur), so it is told apart at a glance; the lists keep the theme's colours."""
        from PySide6.QtGui import QBrush, QPalette

        pal = QPalette(self.palette())
        br = pal.brush(QPalette.Window)
        if not br.texture().isNull():
            img = br.texture().toImage()
            img.invertPixels()
            from PySide6.QtGui import QPixmap

            nb = QBrush(QPixmap.fromImage(img))
            c = br.color()
            nb.setColor(QColor(255 - c.red(), 255 - c.green(), 255 - c.blue()))
            pal.setBrush(QPalette.Window, nb)
        else:
            c = pal.color(QPalette.Window)
            pal.setColor(QPalette.Window, QColor(255 - c.red(), 255 - c.green(), 255 - c.blue()))
        # A picture behind the lists themselves (Peacock's feathers) changes colour too, but keeps its lightness so the names still read: red and blue swapped (teal turns bronze).
        base = pal.brush(QPalette.Base)
        if not base.texture().isNull():
            from PySide6.QtGui import QPixmap

            swapped = QBrush(QPixmap.fromImage(base.texture().toImage().rgbSwapped()))
            c = base.color()
            swapped.setColor(QColor(c.blue(), c.green(), c.red()))
            pal.setBrush(QPalette.Base, swapped)
        # Text straight on the window (headings) turns over with it.
        t = pal.color(QPalette.WindowText)
        pal.setColor(QPalette.WindowText, QColor(255 - t.red(), 255 - t.green(), 255 - t.blue()))
        self.setPalette(pal)
        # The tab widget has a style sheet of its own, and that stops a palette passing down: Set it there and on every view (the main panel kept the public window's picture otherwise).
        self._private_pal = pal
        self.tabs.setPalette(pal)
        for view in self._each_view():
            self._paint_private(view)
        # Place too: Its headings take the private window's (dark) text, so the private picture must be behind them, not the public one.
        dock = getattr(self, "_dock", None)
        if dock is not None:
            self._paint_private(dock)
        # Each heading on the private window's own violet band (as its toolbar), light on dark, whatever the theme's picture turned into.
        self.sidebar.heading_css = "QLabel#placeHeading { background: rgba(52, 36, 96, 0.9); color: #f3eeff; border-radius: 4px; padding: 1px 14px 1px 2px; }"
        for sec in self.sidebar.findChildren(QWidget):
            if sec.objectName() == "placeHeading":
                sec.setStyleSheet(self.sidebar.heading_css)

    def _paint_private(self, view) -> None:
        """With an application style sheet a palette is not passed down to the view's parts, so the private window's picture did not reach the cascade's area."""
        from PySide6.QtWidgets import QWidget

        pal = getattr(self, "_private_pal", None)
        if pal is None:
            return
        view.setPalette(pal)
        # Those parts are made see-through instead (a palette set on them is undone as the style sheet styles them): the window's own, private picture shows behind the cascade.
        for w in view.findChildren(QWidget):
            if w.autoFillBackground():
                w.setAutoFillBackground(False)

    def _clip_to_toolbar(self) -> None:
        """Clipboard on the toolbar: a separator after Search, then it."""
        tb, clip, search = getattr(self, "_toolbar", None), self._clip_button, getattr(self, "search_btn", None)
        if tb is None or search is None:
            return
        acts = tb.actions()
        at = next((i for i, a in enumerate(acts) if tb.widgetForAction(a) is search), None)
        if at is None:
            return
        before = acts[at + 1] if at + 1 < len(acts) else None
        if before is not None:
            tb.insertSeparator(before)
            tb.insertWidget(before, clip)
        else:
            tb.addSeparator()
            tb.addWidget(clip)
        clip.setIconSize(tb.iconSize())
        self._tint_toolbar()
        # edition: remote
        from .remote import window as remote_window

        remote_window.sync_button(self)
        # edition: end

    def _apply_hiding(self) -> None:
        self.model.set_hiding(self._settings.get("hide_names") or [], theme_module.load_show_hidden(self._theme_file))

    def _add_hiding(self, patterns: list) -> None:
        have = list(self._settings.get("hide_names") or [])
        have += [p for p in patterns if p.lower() not in [h.lower() for h in have]]
        self._save_setting("hide_names", have)
        self._apply_hiding()
        view = self._active_view()
        if view is not None:
            view.say("Hide " + ", ".join(patterns))

    def _edit_hiding(self) -> None:
        """Names and types hidden, one per line (*.log, temp*, Report)."""
        from PySide6.QtWidgets import QInputDialog

        text, ok = QInputDialog.getMultiLineText(self, "Hiding", "Hidden names and types, one per line (*.log, temp*, Report):",
                                                 "\n".join(self._settings.get("hide_names") or []))
        if ok:
            self._save_setting("hide_names", [t.strip() for t in text.splitlines() if t.strip()])
            self._apply_hiding()

    def _toggle_detail(self, key: str, on: bool) -> None:
        from .file_view import DETAIL_FIELDS

        have = list(self._settings.get("detail_fields") or ["size", "modified"])
        if on and key not in have:
            have.append(key)
        if not on and key in have:
            have.remove(key)
        order = [k for _l, k in DETAIL_FIELDS]
        self._save_setting("detail_fields", sorted(have, key=order.index))
        self._apply_view_style("fields")

    def _snap_to(self, step: str) -> None:
        if step == "back" and self._snap_from is None:
            return
        self._snap_step = step
        self._snap_next()

    def _first_snap(self) -> str:
        """Snap goes to the right half first; to the left first only where the cascade runs right to left."""
        return "left" if self._settings.get("cascade_direction") == "rtl" else "right"

    def _snap_next(self) -> None:
        """Right half, left half (the other way round for a right-to-left cascade), then back where it was (or, if it was never elsewhere, a comfortable size in the middle)."""
        screen = (self.screen() or QApplication.primaryScreen()).availableGeometry()
        step = self._snap_step
        if step in ("left", "right"):
            if self._snap_from is None:
                self._snap_from = self.normalGeometry() if self.isMaximized() else self.geometry()
            if self.isMaximized():
                self.showNormal()
            half = screen.width() // 2
            frame = self.frameGeometry().size() - self.geometry().size()
            x = screen.left() + (0 if step == "left" else half)
            self.setGeometry(x + frame.width() // 2, screen.top() + frame.height() - frame.width() // 2,
                             half - frame.width(), screen.height() - frame.height())
            self._snap_step = ("left" if step == "right" else "right") if step == self._first_snap() else "back"
        else:
            back = self._snap_from
            if back is None or not screen.intersects(back):
                w, h = screen.width() * 2 // 3, screen.height() * 2 // 3
                back = QRect(screen.center().x() - w // 2, screen.center().y() - h // 2, w, h)
            self.setGeometry(back)
            self._snap_from = None
            self._snap_step = self._first_snap()
        self._show_snap()

    def _open_settings_file(self) -> None:
        """The settings as a plain file, for editing by hand."""
        from PySide6.QtCore import QUrl
        from PySide6.QtGui import QDesktopServices

        QDesktopServices.openUrl(QUrl.fromLocalFile(str(theme_module.ensure_exists(self._theme_file))))

    def _save_setting(self, key: str, value) -> None:
        self._settings[key] = value
        if key == "info_panel" and getattr(self, "_info_action", None) is not None:
            self._info_action.blockSignals(True)
            self._info_action.setChecked(bool(value))  # F11 or Settings > Feature moved it: the menu follows
            self._info_action.blockSignals(False)
        if _resetting:
            return
        theme_module.save_settings({key: value}, self._theme_file)

    def _apply_look(self, view) -> None:
        """Font, background and arrow color from the settings."""
        css = []
        if self._settings.get("background"):
            css.append(f"QListView {{ background: {self._settings['background']}; }}")
        view.setStyleSheet(" ".join(css))
        if self._settings.get("font") or self._settings.get("font_size"):
            f = view.font()
            if self._settings.get("font"):
                f.setFamily(self._settings["font"])
            if self._settings.get("font_size"):
                f.setPointSize(int(self._settings["font_size"]))
            view.columns.setFont(f)
        view.columns.chevron_color = self._settings.get("chevron_color")
        # Columns and rows made before this keep their own copy; tell them too, so every level has the same chevron color.
        for part in getattr(view.columns, "_columns", []) + getattr(view.columns, "_rows", []):
            part.chevron_color = view.columns.chevron_color
            part.viewport().update()

    def _choose_menu_font(self) -> None:
        """The menus' font and size, apart from the window's (Settings: menu_font, menu_font_size); Cancel keeps them as they are."""
        from PySide6.QtGui import QFont
        from PySide6.QtWidgets import QFontDialog

        start = QFont(self._settings.get("menu_font") or QApplication.font().family(),
                      int(self._settings.get("menu_font_size") or QApplication.font().pointSize()))
        dlg = QFontDialog(start, self)
        dlg.setOption(QFontDialog.DontUseNativeDialog)
        dlg.setWindowTitle("Menu font")
        if dlg.exec():
            f = dlg.selectedFont()
            self._save_setting("menu_font", f.family())
            self._save_setting("menu_font_size", f.pointSize())
            self._apply_arrows()

    def _choose_font(self) -> None:
        """A resizable font picker; typing in the family box finds a font."""
        from PySide6.QtWidgets import QFontDialog

        dlg = QFontDialog(QApplication.font(), self)
        dlg.setOption(QFontDialog.DontUseNativeDialog)
        dlg.setWindowTitle("Font")
        dlg.setSizeGripEnabled(True)
        # Only fonts that can write the language shown (its writing system chosen in the dialog's own filter).
        from PySide6.QtGui import QFontDatabase
        from PySide6.QtWidgets import QComboBox

        script = {"bn": QFontDatabase.Bengali, "kn": QFontDatabase.Kannada, "te": QFontDatabase.Telugu, "ja": QFontDatabase.Japanese,
                  "ko": QFontDatabase.Korean}.get(self._settings.get("language", "en-US").split("-")[0], QFontDatabase.Latin)
        wanted = QFontDatabase.writingSystemName(script)
        for box in dlg.findChildren(QComboBox):
            k = box.findText(wanted)
            if k >= 0:
                box.setCurrentIndex(k)
                break
        if dlg.exec():
            font = dlg.selectedFont()
            # Kept for the language shown: Each language remembers its own font (Bengali's need not be English's).
            lang = self._settings.get("language", "en-US")
            per = dict(self._settings.get("font_for") or {})
            per[lang] = {"family": font.family(), "size": font.pointSize()}
            self._save_setting("font_for", per)
            if lang.split("-")[0] in ("en", "sv"):
                self._save_setting("font", font.family())
                self._save_setting("font_size", font.pointSize())
            self._apply_app_look()
            self._apply_arrows()
            self._rebuild_all_tabs()

    @_own_theme
    def _apply_app_look(self) -> None:
        """Font and text color for the whole application, from settings."""
        from PySide6.QtGui import QColor, QFont, QPalette

        app = QApplication.instance()
        # From the system's font each time, so a variant without a font of its own goes back to it.
        from . import i18n

        f = QFont(_SYSTEM_FONT[0]) if _SYSTEM_FONT else QFont(app.font())
        # A font from the variant (Compact's) is not one's own choice: A language with letters of its own (Bengali) keeps its font, the variant's size kept (the variant's font drew Bengali small).
        chosen = self._settings.get("font")
        own_choice = (self._settings.get("font_for") or {}).get(self._settings.get("language", "en-US"))
        variant_font = theme_module.VARIANTS.get(self._settings.get("variant") or theme_module.THEME_VARIANT.get(theme_module.load_theme(), "Regular"), {}).get("font")
        own_letters = i18n._code[0] in i18n.LANG_FONTS
        if chosen and not (own_letters and chosen == variant_font):
            f.setFamily(chosen)
        if self._settings.get("font_size"):
            f.setPointSize(int(self._settings["font_size"]))
        if not chosen or (own_letters and chosen == variant_font):
            f = i18n.apply_font(f)
        if own_choice:  # the font chosen while this language was shown
            f.setFamily(own_choice.get("family") or f.family())
            if own_choice.get("size"):
                f.setPointSize(int(own_choice["size"]))
        app.setFont(f)
        # Menus too: Windows gives the menu bar a font of its own, which the application font did not reach (Bengali came out small there).
        app.setFont(f, "QMenuBar")
        app.setFont(f, "QMenu")
        for win in all_windows():
            win.menuBar().setFont(f)
        # Sections as tall as their items: measured again in the new letters.
        from PySide6.QtCore import QTimer

        for win in all_windows():
            QTimer.singleShot(0, win.sidebar.fit_sections)
        if self._settings.get("foreground"):
            pal = QPalette(self.palette())
            for role in (QPalette.WindowText, QPalette.Text, QPalette.ButtonText):
                pal.setColor(role, QColor(self._settings["foreground"]))
            self.setPalette(pal)

    def _choose_color(self, key: str, title: str) -> None:
        from PySide6.QtWidgets import QColorDialog

        c = QColorDialog.getColor(parent=self, title=title)
        if c.isValid():
            self._save_setting(key, c.name())
            self._apply_app_look()
            self._rebuild_all_tabs()

    def _open_new_window(self, private: bool = False, paths: list[str] | None = None, rooted: bool = False) -> MainWindow:
        window = MainWindow(paths[0] if paths else None, private=private, rooted=rooted)
        for extra in (paths or [])[1:]:
            window._open_new_tab(extra, rooted=rooted)
        _open_windows.append(window)
        window.show()
        window._set_glints(theme_module.load_theme() in ("Glass", "Iceberg", "Ruby"))
        return window

    def _init_file_menu(self) -> None:
        m = self.menuBar().addMenu("&File")
        for label, keys, fn in (
            ("New window", "Ctrl+N", self._open_new_window),
            ("New private window", "Ctrl+Shift+P", lambda: self._open_new_window(private=True)),
            ("Same window", "Ctrl+Alt+N", self._side_by_side),
            ("New tab", "Ctrl+T", lambda: self._open_new_tab(self._new_tab_place())),
            # edition: remote
            ("Remote connection...", "Ctrl+Shift+R", self._remote_dialog),
            # edition: end
            (None, None, None),
            ("Reopening closed tab", "Ctrl+Shift+T", self._reopen_tab),
            ("Reopening closed window", "Ctrl+Alt+T", self._reopen_window),
            (None, None, None),
            ("Closing tab", "Ctrl+W", lambda: self._close_tab(self.tabs.currentIndex())),
            ("Closing window", "Ctrl+Q", self.close),
        ):
            if label is None:
                m.addSeparator()
            else:
                # The key itself, not only its name beside the command.
                act = m.addAction(label, fn)
                act.setShortcut(QKeySequence(keys))
                act.setShortcutContext(Qt.WindowShortcut)
        self.menuBar().insertMenu(self.menuBar().actions()[0], m)

    # edition: remote
    def _remote_dialog(self) -> None:
        from .remote import window as remote_window

        remote_window.open_dialog(self)

    def _apply_remote_mark(self) -> None:
        from .remote import window as remote_window

        remote_window.apply_marks(self)

    def _open_remote(self, where):
        from .remote import window as remote_window

        return remote_window.open_tab(self, where)

    # edition: end

    def _side_by_side(self) -> None:
        """Same window: A second window with the same tabs, each starting its cascade where the first one's does (a place opened as the first column stays so), both snapping to a half: this one to the right, as Snap goes first, the new one to the left (the other way round for right to left)."""
        sources = list(self._each_view(False))
        win = self._open_new_window(private=self.private, paths=[v.current_folder_path() for v in sources])
        for src, view in zip(sources, win._each_view(False)):
            root = getattr(src, "_place_root", None)
            if root:
                view._place_root = root
                view.navigate(src.current_path())
        win.tabs.setCurrentIndex(self.tabs.currentIndex())
        rtl = self._settings.get("cascade_direction") == "rtl"
        self._snap("left" if rtl else "right")
        win._snap("right" if rtl else "left")

    def _reopen_tab(self) -> None:
        # A private window keeps nothing, so nothing comes back in it.
        if self.private:
            self.say_here("A private window does not reopen closed tabs")
            return
        if _closed_tabs:
            self._open_new_tab(_closed_tabs.pop())

    def _reopen_window(self) -> None:
        if self.private:
            self.say_here("A private window does not reopen closed windows")
            return
        if _closed_windows:
            self._open_new_window(paths=_closed_windows.pop())

    def say_here(self, text: str) -> None:
        view = self._active_view()
        if view is not None:
            view.say(text)

    def closeEvent(self, event) -> None:
        # A normal window of several tabs asks first (in the status line or a dialog, as Ask in says).
        if (self._settings.get("confirm_close") and self._n_tabs() > 1 and not _resetting and not self.private
                and not getattr(self, "_close_confirmed", False)):
            event.ignore()
            n = self._n_tabs()

            def answer(key, _all=False):
                # Close, or close and never ask again (Settings: confirm_close).
                if not key:
                    return
                if key == "tab":  # only the tab in view closes (one may have meant that)
                    self._close_tab(self.tabs.currentIndex())
                    return
                if key == "always":
                    self._save_setting("confirm_close", False)
                self._close_confirmed = True
                self.close()

            title = f"Closing {n}-tab window"
            question = f"This window has {n} tabs open."
            # Always a dialog: asked in a hidden or detached status line, closing seemed to do nothing.
            from PySide6.QtWidgets import QCheckBox, QMessageBox

            box = QMessageBox(QMessageBox.Question, title, question, QMessageBox.NoButton, self)
            whole = box.addButton("Close window", QMessageBox.AcceptRole)
            one = box.addButton("Close this tab only", QMessageBox.ActionRole)
            box.addButton("Keep open", QMessageBox.RejectRole)
            again = QCheckBox("Asking every time")  # ticked: the question stays; unticked: closing never asks again
            again.setChecked(True)
            box.setCheckBox(again)
            box.exec()
            if box.clickedButton() is whole:
                answer("close" if again.isChecked() else "always")
            elif box.clickedButton() is one:
                answer("tab")
            return
        # A window closed while copies or moves run: it hides, its copies go on, each running status line in a window of its own; the window closes for good once they end and those windows are closed.
        busy = [v for v in self._each_view() if isinstance(v, FileView) and v.busy()]
        if busy and not self.private and not getattr(self, "_close_when_apart_done", False):
            event.ignore()
            self._close_when_apart_done = True
            for v in busy:
                if getattr(v.status, "_window", None) is None:
                    v.status.toggle_detached(headless=False)
                if v.status._window is not None:
                    v.status._window.setWindowTitle(__import__("rill.i18n", fromlist=["t"]).t("Copying and moving"))
            self.hide()
            self._watch_closing(busy)
            return
        self._closing = True
        # The last window to close leaves its tabs for the next start (as a web browser does; Settings > Behavior > At start).
        if not self.private and not [w for w in _open_windows if w is not self and not w.private]:
            views = list(self._each_view(False))
            active = self.tabs.currentWidget()
            self._save_setting("session", {"tabs": [v.current_folder_path() for v in views],
                                           "active": views.index(active) if active in views else 0})
        for v in self._each_view():
            v.stop_work()
        # edition: remote
        from .remote import window as remote_window

        remote_window.close_all(self)
        # edition: end
        if getattr(self, "_terminal", None) is not None:
            self._terminal.close_shell()
        if self in _open_windows:
            _open_windows.remove(self)
        QApplication.instance().removeEventFilter(self)
        # Once only: a window may be closed twice (asked, then for good), and a second disconnect warned.
        if getattr(self, "_clipboard_hooked", False):
            self._clipboard_hooked = False
            try:
                QApplication.clipboard().dataChanged.disconnect(self._outside_copy)
            except (RuntimeError, TypeError):
                pass
        if getattr(self, "_glints", None) is not None:
            self._glints.setVisible(False)
        self._save_undo()
        self.setAttribute(Qt.WA_DeleteOnClose)
        if self.private:
            from . import privacy

            privacy.window_closed(self)
        if not self.private:
            _closed_windows.append([v.current_folder_path() for v in self._each_view(False)])
            # Kept across runs too (the last ten), so Reopening closed window works after a restart, as in a web browser.
            theme_module.save_settings({"closed_windows": _closed_windows[-10:]}, self._theme_file)
        super().closeEvent(event)


    def _tab_menu(self, pos) -> None:
        from PySide6.QtWidgets import QMenu

        i = self.tabs.tabBar().tabAt(pos)
        if i < 0 or self.tabs.widget(i) is self._plus_page:
            # The bar's empty end: a new tab or window, or one closed before.
            m = QMenu(self)
            m.addAction("New tab\tCtrl+T", lambda: self._open_new_tab(self._new_tab_place()))
            m.addAction("New window\tCtrl+N", lambda: self._open_new_window(private=self.private))
            m.addAction("New private window\tCtrl+Shift+P", lambda: self._open_new_window(private=True))
            m.addSeparator()
            m.addAction("Reopening closed tab\tCtrl+Shift+T", self._reopen_tab)
            m.exec(self.tabs.tabBar().mapToGlobal(pos))
            return
        m = QMenu(self)
        page = self.tabs.widget(i)
        if isinstance(page, FileView):
            m.addAction("Opening in new tab", lambda: self._open_new_tab(page.current_folder_path()))
            m.addAction("Opening in terminal", lambda: self.open_terminal_at(page.current_folder_path()))
        m.addSeparator()
        m.addAction("Closing this tab\tCtrl+W", lambda: self._close_tab(i))
        m.addAction("Closing all other tab", lambda: self._close_others(i)).setEnabled(self._n_tabs() > 1)
        # In reading order: next is to the right in a left-to-right layout, to the left in a right-to-left one.
        rtl = self._settings.get("cascade_direction", "ltr") == "rtl"
        m.addAction("Closing next (left) tabs" if rtl else "Closing next (right) tabs", lambda: self._close_side(i, after=True)).setEnabled(i < self._n_tabs() - 1)
        m.addAction("Closing previous (right) tabs" if rtl else "Closing previous (left) tabs", lambda: self._close_side(i, after=False)).setEnabled(i > 0)
        m.addSeparator()
        # Move along the tab bar, in reading order: in a right-to-left layout Previous goes right and Next goes left.
        last = self._n_tabs() - 1
        for label, to in (("Moving to first", 0), ("Moving to previous", i - 1), ("Moving to next", i + 1), ("Moving to last", last)):
            m.addAction(label, lambda t=to: self._move_tab(i, t)).setEnabled(0 <= to <= last and to != i)
        # Moving to (a submenu): before any other tab, chosen by its name.
        move_to = m.addMenu("Moving to")
        for k in range(self._n_tabs()):
            if k != i:
                name = getattr(self.tabs.widget(k), "_plain_name", self.tabs.tabText(k))
                move_to.addAction(f"{k + 1}. {name}", lambda t=k: self._move_tab(i, t))
        move_to.setEnabled(self._n_tabs() > 1)
        m.addAction("Moving to new window", lambda: self._detach(i)).setEnabled(self._n_tabs() > 1)
        # Split tab: parked (long-term TODO); its code stays, out of the menus.
        m.addSeparator()
        m.addAction("Next tab\tCtrl+Tab", lambda: self._step_tab(1))
        m.addAction("Previous tab\tCtrl+Shift+Tab", lambda: self._step_tab(-1))
        m.addAction("Reopening closed tab\tCtrl+Shift+T", self._reopen_tab)
        m.exec(self.tabs.tabBar().mapToGlobal(pos))

    def _private_mark(self, where: str = "tab") -> str:
        """This window's private mark for its tabs or its title, as Settings and the theme say ("" in a public window)."""
        if not self.private:
            return ""
        mark = self._settings.get("private_mark")
        if mark is None:
            mark = theme_module.THEME_PRIVATE_MARK.get(theme_module.load_theme(), "🥷")
        from .i18n import t

        style = self._settings.get("private_style")
        if style is None:
            table = theme_module.THEME_PRIVATE_TITLE if where == "title" else theme_module.THEME_PRIVATE_TAB
            style = table.get(theme_module.load_theme(), "icon")
        words = t("(Private)") if style in ("text", "both") else ""
        icon = mark if style in ("icon", "both") else ""
        return " ".join(x for x in (words, icon) if x)

    def _private_label(self, text: str, where: str = "tab") -> str:
        """A tab name with the private mark before or after it; the name itself always stays (an old mark is taken off first, so a renamed tab never carries two)."""
        mark = self._private_mark(where)
        if not mark or not text:
            return text  # a tab without a name gets no mark
        if where == "title":
            return f"{text} {mark}"  # the title: always after "Rill ..."
        return f"{text} {mark}" if self._settings.get("private_mark_place", "after") == "after" else f"{mark} {text}"

    def _each_window(self, name: str) -> None:
        """A method of every open window, run once each (a setting that every window shows)."""
        for w in _open_windows:
            getattr(w, name)()

    def _apply_private_mark(self) -> None:
        """Every tab and the title again, after the mark's setting or the theme changed."""
        if not self.private:
            return
        for i in range(self._n_tabs()):
            page = self.tabs.widget(i)
            self.tabs.setTabText(i, getattr(page, "_plain_name", self.tabs.tabText(i)))
        self.setWindowTitle(self._private_label("Rill - Cascaded File Viewer", "title"))

    def _move_tab(self, i: int, to: int) -> None:
        """The tab at `i` moved to place `to` among the tabs (the + tab stays last)."""
        to = max(0, min(to, self._n_tabs() - 1))
        if to != i:
            self.tabs.tabBar().moveTab(i, to)
            self.tabs.setCurrentIndex(to)

    def _close_side(self, at: int, after: bool) -> None:
        """Every tab after `at` (or before it) closes; `at` stays."""
        keep_view = self.tabs.widget(at)
        doomed = [self.tabs.widget(i) for i in range(self._n_tabs()) if (i > at if after else i < at)]
        for view in doomed:
            k = self.tabs.indexOf(view)
            if k >= 0 and view is not keep_view:
                self._close_tab(k)

    def _close_others(self, keep: int) -> None:
        keep_view = self.tabs.widget(keep)
        for i in reversed(range(self._n_tabs())):
            if self.tabs.widget(i) is not keep_view:
                self._close_tab(i)

    def _detach(self, i: int, at=None) -> None:
        """The tab leaves for a window of its own (at the cursor if given)."""
        view = self.tabs.widget(i)
        if not isinstance(view, FileView) or self._n_tabs() <= 1:
            return
        path = view.current_folder_path()
        self._close_tab(i, remember=False)
        root = getattr(view, "_place_root", None)
        win = self._open_new_window(private=self.private, paths=[path] if not root else [])
        if root:  # the tab keeps its first column in the new window
            first = win.tabs.widget(0)
            first._place_root = root
            first.navigate(path)
            win.tabs.setTabText(0, shown_label(place_name(path)))
        if at is not None:
            win.move(at.x() - 80, at.y() - 20)

    # --- The title bar dragged over another window (rill/titledrag.py) ---
    def moveEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().moveEvent(event)
        if QApplication.mouseButtons() & Qt.LeftButton and self._settings.get("title_drag", True) and not getattr(self, "_title_timer", None):
            self._start_title_watch()

    def _start_title_watch(self) -> None:
        import time

        from PySide6.QtCore import QTimer

        from . import settings30
        from .titledrag import Hold

        delay = settings30.value({"title_drag_delay_ms": self._settings.get("title_drag_delay_ms")}, "title_drag_delay_ms", theme_module.load_theme())
        self._title_hold = Hold(int(delay))
        self._title_timer = QTimer(self)
        self._title_timer.setInterval(40)
        self._title_timer.timeout.connect(lambda: self._title_tick(time.monotonic() * 1000))
        self._title_timer.start()

    def _title_target(self):
        """The other window under the pointer that this one may join (a private and a public one do not mix here)."""
        from PySide6.QtGui import QCursor

        pos = QCursor.pos()
        for w in all_windows():
            if w is self or not w.isVisible() or not w.frameGeometry().contains(pos):
                continue
            if getattr(w, "private", False) != getattr(self, "private", False):
                continue
            return w
        return None

    def _title_tick(self, now_ms: float) -> None:
        hold = self._title_hold
        if QApplication.mouseButtons() & Qt.LeftButton:
            target = self._title_target()
            hold.update(target, now_ms)
            for w in all_windows():
                if w is not self:
                    w._drop_hint(w is target and hold.armed)
            return
        target = hold.drop_target()
        self._title_timer.stop()
        self._title_timer = None
        for w in all_windows():
            w._drop_hint(False)
        hold.reset()
        if target is not None and target is not self and target.isVisible():
            self.join_window(target)

    def _drop_hint(self, on: bool) -> None:
        """A frame in the window's own highlight colour while another window is held over it."""
        hint = getattr(self, "_hint_frame", None)
        if hint is None:
            if not on:
                return
            from PySide6.QtWidgets import QFrame

            hint = self._hint_frame = QFrame(self)
            hint.setAttribute(Qt.WA_TransparentForMouseEvents)
            hint.setStyleSheet("QFrame { border: 4px solid palette(highlight); background: transparent; }")
        hint.setGeometry(self.rect())
        hint.setVisible(on)
        if on:
            hint.raise_()

    def join_window(self, target) -> None:
        """Every tab of this window opens in `target`, and this window closes."""
        for i in range(self._n_tabs()):
            view = self.tabs.widget(i)
            if isinstance(view, FileView):
                target._open_new_tab(view.current_folder_path(), root=getattr(view, "_place_root", None))
        target.raise_()
        target.activateWindow()
        self._closing = True
        self.close()

    def _drop_tab(self, i: int, global_pos) -> bool:
        """Dropped on another window's tabs: The tab joins that window."""
        target = QApplication.widgetAt(global_pos)
        while target is not None and not isinstance(target, MainWindow):
            target = target.parentWidget()
        if target is None or target is self:
            return False
        if target.private != self.private:
            # Between a private and a public window: Allowed, after a question.
            from PySide6.QtWidgets import QMessageBox

            into = "a private window" if target.private else "a public window"
            if QMessageBox.question(self, "Move tab", f"Moving this tab into {into}") != QMessageBox.Yes:
                return False
        view = self.tabs.widget(i)
        target._open_new_tab(view.current_folder_path(), root=getattr(view, "_place_root", None))
        target.raise_()
        self._close_tab(i, remember=False)
        return True

    def _init_toolbar(self) -> None:
        style = self.style()
        toolbar = QToolBar("Toolbar")
        toolbar.setObjectName("toolbar")
        toolbar.setMovable(False)
        # Compact: 20-pixel icons, little space around them.
        toolbar.setIconSize(QSize(20, 20))
        toolbar.setStyleSheet("QToolBar { spacing: 2px; padding: 1px 4px; }")
        self._toolbar = toolbar
        toolbar.setToolButtonStyle(Qt.ToolButtonIconOnly)
        self.addToolBar(toolbar)

        self.back_action = toolbar.addAction(style.standardIcon(QStyle.SP_ArrowBack), "Back")
        self.back_action.setShortcut("Alt+Left")
        self.back_action.triggered.connect(lambda: self._active_view_do("go_back"))

        self.forward_action = toolbar.addAction(style.standardIcon(QStyle.SP_ArrowForward), "Forward")
        self.forward_action.setShortcut("Alt+Right")
        self.forward_action.triggered.connect(lambda: self._active_view_do("go_forward"))

        self.up_action = toolbar.addAction(style.standardIcon(QStyle.SP_ArrowUp), "Up")
        self.up_action.setShortcut("Alt+Up")
        self.up_action.triggered.connect(lambda: self._active_view_do("navigate_up"))

        self.down_action = toolbar.addAction(style.standardIcon(QStyle.SP_ArrowDown), "Down")
        self.down_action.setToolTip("Down: Back into the folder Up left (Alt+Down)")
        self.down_action.triggered.connect(lambda: self._active_view_do("navigate_down"))

        home_action = toolbar.addAction(style.standardIcon(QStyle.SP_DirHomeIcon), "Home")
        self.home_action = home_action
        home_action.setShortcut("Alt+Home")
        home_action.triggered.connect(lambda: self._navigate_active_tab(QDir.homePath()))

        toolbar.addSeparator()

        self.bookmark_action = toolbar.addAction(
            _icon(self._settings["bookmark_icon_path"], "star-icon.png"), "Bookmark folder"
        )
        self.bookmark_action.setShortcut("Ctrl+D")
        self.bookmark_action.triggered.connect(self._bookmark_active_tab)

        toolbar.addSeparator()
        # Sort and search sit on the toolbar; showing hidden files is in View.
        sort_btn = QToolButton()
        sort_btn.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0; }")
        
        sort_btn.setToolButtonStyle(Qt.ToolButtonIconOnly)
        sort_btn.setAutoRaise(True)
        sort_btn.setToolTip("Sorting: By name, date modified, size, type, bookmark or pattern (Ctrl+Shift+S)")
        sort_btn.setPopupMode(QToolButton.InstantPopup)
        self._sort_button = sort_btn
        toolbar.addWidget(sort_btn)
        from . import icons as _icons

        color = _icons.ink_for(self.palette())
        self._group_button = self._chooser(toolbar, _icons.icon('group', color), "Grouping: By type, size, date, bookmark or pattern (Ctrl+Shift+G)",
                                           "group_by", GROUP_LABELS, self._apply_view_style)
        # Sorting and Grouping from the keyboard: their menus open under their buttons.
        from PySide6.QtGui import QKeySequence as _K
        from PySide6.QtGui import QShortcut as _S

        _S(_K("Ctrl+Shift+S"), self, activated=lambda: self._sort_button.showMenu())
        _S(_K("Ctrl+Shift+G"), self, activated=lambda: self._group_button.showMenu())
        from .search import Query

        # Sorting, Grouping and Search (which items, in what order), then Icon size and Details (how each looks).
        self.search_btn = QToolButton()
        self.search_btn.setAutoRaise(True)
        self.search_btn.setCheckable(True)
        self.search_btn.setToolTip("Search (Ctrl+F)")
        toolbar.addWidget(self.search_btn)
        # Icon and Details (how each item looks) at the far end.
        from PySide6.QtWidgets import QSizePolicy

        spring = QWidget()
        spring.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        spring.setStyleSheet("background: transparent;")
        toolbar.addWidget(spring)
        self._size_button = self._chooser(toolbar, _icons.icon('size', color), "Icon: Size (Ctrl+Wheel) and set",
                                          "icon_size", (), lambda v: None)
        # Size: a slider (its value only in the tooltip while dragging).
        from PySide6.QtWidgets import QSlider, QToolTip, QWidgetAction

        size_menu = self._size_button.menu()
        vertical = self._settings.get("slider_orientation", "vertical") == "vertical"
        slider = QSlider(Qt.Vertical if vertical else Qt.Horizontal)
        slider.setRange(16, 256)
        slider.setSingleStep(4)
        slider.setPageStep(16)
        if vertical:
            slider.setFixedHeight(150)
        else:
            slider.setFixedWidth(180)
        slider.setValue(int(self._settings.get("icon_size") or 24))

        def moved(v, sl=slider):
            QToolTip.showText(sl.mapToGlobal(sl.rect().topLeft()) + (QPoint(int((v - 16) / 240 * sl.width()), -28) if sl.orientation() == Qt.Horizontal
                                                        else QPoint(sl.width() + 6, int((1 - (v - 16) / 240) * sl.height()))), f"{v} px", sl)
            self._settings["icon_size"] = v
            for view in self._each_view():
                view.zoom(0, px=v)

        slider.valueChanged.connect(moved)
        self._icon_slider = slider
        self._size_sliders = [slider]
        from PySide6.QtWidgets import QLabel as _QL

        strip = QWidget()
        strip_row = QHBoxLayout(strip)
        strip_row.setContentsMargins(10, 6, 10, 6)
        strip_row.setSpacing(14)
        if vertical:
            act0 = QWidgetAction(size_menu)
            act0.setDefaultWidget(strip)
            size_menu.addAction(act0)

        def slider_row(title, s):
            from PySide6.QtWidgets import QVBoxLayout as _QV

            holder = QWidget()
            row = _QV(holder) if vertical else QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0) if vertical else row.setContentsMargins(10, 4, 10, 4)
            lab = _QL(title)
            lab.setAlignment(Qt.AlignCenter)
            if not vertical:
                lab.setMinimumWidth(52)
            row.addWidget(lab)
            row.addWidget(s, 0, Qt.AlignHCenter) if vertical else row.addWidget(s)
            if vertical:
                strip_row.addWidget(holder)
                return
            act = QWidgetAction(size_menu)
            act.setDefaultWidget(holder)
            size_menu.addAction(act)

        slider_row("List", slider)
        # Toolbar and Place: their own sizes.
        for title, key, lo, hi, apply in (
                ("Toolbar", "toolbar_icon_size", 16, 40, lambda v: (self._toolbar.setIconSize(QSize(v, v)), self._tint_toolbar())),
                ("Pane", "place_icon_size", 12, 40, lambda v: ([sec.list.setIconSize(QSize(v, v)) for sec in self.sidebar.sections()],
                                                                 self.sidebar.fit_sections()))):
            s2 = QSlider(Qt.Vertical if vertical else Qt.Horizontal)
            s2.setRange(lo, hi)
            if vertical:
                s2.setFixedHeight(150)
            else:
                s2.setFixedWidth(180)
            s2.setValue(int(self._settings.get(key) or (24 if key == "toolbar_icon_size" else 16)))

            def moved2(v, sl=s2, k=key, f=apply):
                QToolTip.showText(sl.mapToGlobal(sl.rect().topLeft()) + (QPoint(int((v - sl.minimum()) / max(1, sl.maximum() - sl.minimum()) * sl.width()), -28)
                                                                                 if sl.orientation() == Qt.Horizontal else
                                                                                 QPoint(sl.width() + 6, int((1 - (v - sl.minimum()) / max(1, sl.maximum() - sl.minimum())) * sl.height()))),
                                  f"{v} px", sl)
                self._save_setting(k, v)
                f(v)

            s2.valueChanged.connect(moved2)
            self._size_sliders.append(s2)
            slider_row(title, s2)
            if self._settings.get(key):
                from PySide6.QtCore import QTimer as _QTi

                _QTi.singleShot(0, lambda f=apply, v=int(self._settings[key]): f(v))
        for sl in self._size_sliders:
            self._style_slider(sl)
        size_menu.aboutToShow.connect(lambda sl=slider: sl.blockSignals(True) or sl.setValue(int(self._settings.get("icon_size") or 24))
                                      or sl.blockSignals(False))
        self._details_button = self._chooser(toolbar, _icons.icon('details', color), "Details: Size, dates, author and more, beside or under each name",
                                             "details", DETAILS_LABELS, self._apply_view_style)
        from .file_view import DETAIL_FIELDS

        dm = self._details_button.menu()
        dm.addSeparator()
        for label, key in DETAIL_FIELDS:
            a = dm.addAction(label)
            a.setCheckable(True)
            a.setChecked(key in (self._settings.get("detail_fields") or ["size", "modified"]))
            a.toggled.connect(lambda on, k=key: self._toggle_detail(k, on))
        # Snap after Details, set apart (also in View > Snap).
        toolbar.addSeparator()
        self._toolbar_snap = toolbar
        # The icon set (shipped packs, downloaded ones, the system's) with the size.
        size_menu.addSeparator()
        sets = size_menu.addMenu("Set")
        sets.aboutToShow.connect(lambda m=sets: self._fill_pack_menu(m))
        self._query = Query()
        self._search_popup = None
        self.search_btn.clicked.connect(lambda: self._open_search())
        QShortcut(QKeySequence("Ctrl+F"), self, activated=self._open_search)
        QShortcut(QKeySequence("Ctrl+I"), self, activated=self._open_filter)
        for a in (self.back_action, self.forward_action, self.up_action, self.down_action, home_action, self.bookmark_action):
            if not a.shortcut().isEmpty():  # Down's key is handled elsewhere: its own tooltip stays (it read "Down ()")
                a.setToolTip(f"{a.text()} ({a.shortcut().toString()})")

        self._tint_toolbar()

        # No icon: Menu entries carry none (the marks show the choice).
        self.hidden_action = QAction(
            "Show hidden files",
            self,
            checkable=True,
            checked=theme_module.load_show_hidden(self._theme_file),
        )
        self.hidden_action.triggered.connect(self._on_toggle_hidden)

    def _hover_effect(self) -> str:
        return self._settings.get("hover_effect") or theme_module.THEME_HOVER.get(theme_module.load_theme(), "tint")

    def _wire_hover(self) -> None:
        """Enlarge: a toolbar button grows a little under the pointer."""
        from PySide6.QtWidgets import QToolButton

        buttons = self._toolbar.findChildren(QToolButton) + [getattr(self, "_snap_button", None)] + [
            getattr(self, n, None) for n in ("_new_tab_button", "_new_window_button", "_clip_button")]
        for b in [b for b in buttons if b is not None]:
            if not b.property("hover_wired"):
                b.setProperty("hover_wired", True)
                b.installEventFilter(self)

    @_own_theme
    def _tint_toolbar(self) -> None:
        """Every icon of the window from one set (rill/icons.py), in the theme's ink; or the system's own icons (Settings > Options > Icon style)."""
        from . import icons

        pal = self.palette()
        ink = icons.ink_for(pal)
        theme = theme_module.load_theme()
        look = icons.LOOKS.get(theme, "plain")
        accent = icons.ACCENTS.get(theme)
        if theme == "Peacock":
            ink = QColor(236, 246, 240)
        if theme in theme_module.TOOLBAR_INK:
            ink = QColor(theme_module.TOOLBAR_INK[theme])
        if self.private:
            ink = QColor("#f3eeff")  # light on the private window's violet band
            self._private_skin()
        # One ink for every toolbar icon (no accent colour on some only).
        accent = None if theme in theme_module.TOOLBAR_INK else accent
        self._toolbar_ink = ink
        if getattr(self, "_snap_button", None) is not None:
            self._show_snap()
        system = self._settings.get("icon_style", "line") == "system"
        style = self.style()
        standard = {"back": QStyle.SP_ArrowBack, "forward": QStyle.SP_ArrowForward, "up": QStyle.SP_ArrowUp, "home": QStyle.SP_DirHomeIcon}

        def put(target, name):
            if target is None:
                return
            if system and name in standard:
                target.setIcon(style.standardIcon(standard[name]))
            else:
                target.setIcon(icons.icon(name, ink, accent, look=look))

        put(self.back_action, "back")
        put(self.forward_action, "forward")
        put(self.up_action, "up")
        put(getattr(self, "down_action", None), "down")
        put(getattr(self, "home_action", None), "home")
        put(self.bookmark_action, "bookmark")
        peacock = theme == "Peacock"
        # The theme's own drawings stand in by name (Peacock: icons.PEACOCK).
        for attr, name in (("_sort_button", "sort"), ("_group_button", "group"), ("_size_button", "size"),
                           ("_details_button", "details"), ("search_btn", "search"), ("_menu_button", "menu"),
                           ("_terminal_button", "terminal"), ("_clip_button", "clipboard")):
            put(getattr(self, attr, None), name)
        # The tab buttons sit on the backing (where there is one): its ink.
        tab_ink = theme_module.chip_ink(theme) or ink
        for attr, name in (("_new_tab_button", "new tab"), ("_new_window_button", "new window")):
            b = getattr(self, attr, None)
            if b is not None and not (system and name in standard):
                ic = icons.icon(name, tab_ink, accent, look=look)
                # Unavailable (Clipboard with nothing copied): the same ink, faded, not Qt's grey (which vanishes on a coloured backing).
                faded = QColor(tab_ink)
                faded.setAlpha(110)
                ic.addPixmap(icons.icon(name, faded, None, look=look).pixmap(32, 32), QIcon.Disabled)
                b.setIcon(ic)
        # Peacock: The eye blinks and the beak opens and shuts when pressed.
        self._icon_motion = (ink, accent, look) if peacock else None
        if not getattr(self, "_motion_wired", False):
            self._motion_wired = True
            for attr, base, frames in (("search_btn", "eye", (1, 0.55, 0.1, 0.05, 0.4, 0.8, 1)),
                                       ("_sort_button", "beak", (0.25, 0.6, 1, 1, 0.6, 0.25))):
                w = getattr(self, attr, None)
                if w is not None and hasattr(w, "pressed"):
                    w.pressed.connect(lambda w=w, b=base, f=frames: self._play_icon(w, b, f))
        for sec in self.sidebar.sections():
            sec.set_icons(lambda n: icons.icon(n, ink, accent, look=look))
        # New tab, New window and Clipboard on a backing of the tab's colour where the bar behind them is a picture (they read as one group).
        holder = getattr(self, "_tab_buttons", None)
        if holder is not None:
            chip = theme_module.TAB_CHIP.get(theme)
            holder.setStyleSheet("QWidget#tabButtons { background: %s; border-radius: 6px; }" % (chip or "transparent"))
        # The icon size sliders in the theme's colours, all three alike.
        for sl in getattr(self, "_size_sliders", []):
            self._style_slider(sl, theme)
        # The status line and the pane titles on a backing too.
        dock_css = self._dock.styleSheet().split("/*backing*/")[0] + "/*backing*/" + theme_module.backing_css(theme)
        if dock_css != self._dock.styleSheet():
            self._dock.setStyleSheet(dock_css)
        for status in self._each_status():
            status.setStyleSheet(theme_module.backing_css(theme))
            status.set_icons(lambda n: icons.icon(n, ink, accent, look=look))
        for view in self._each_view():
            view.address_bar.set_icons(lambda n: icons.icon(n, ink, accent, look=look))
            view.address_bar.set_look(theme, self.theme.palette)
        # The same arrow in the Place trees, and in menus.
        arrow = QColor(self._settings.get("chevron_color") or ink.name())
        right, down = icons.png("arrow right", arrow, 12), icons.png("arrow down", arrow, 12)
        tree_css = (f"QTreeView::branch:has-children:closed {{ image: url({right}); }}"
                    f"QTreeView::branch:has-children:open {{ image: url({down}); }}")
        for sec in self.sidebar.sections():
            sec.list.setStyleSheet(tree_css)
        # One choice of several shows a tick, not a radio circle; the others show nothing.
        tick = icons.png("check", ink, 14)
        self._arrow_css = (f"QMenu::right-arrow {{ image: url({right}); width: 10px; height: 10px; }}"
                           "QMenu::indicator { width: 14px; height: 14px; background: transparent; border: none; }"
                           # Toggles a tick; one of several a ring, dotted when chosen.
                           f"QMenu::indicator:non-exclusive:checked {{ image: url({tick}); }}"
                           "QMenu::indicator:non-exclusive:unchecked { image: none; }"
                           f"QMenu::indicator:exclusive:checked {{ image: url({icons.png('radio on', ink, 14)}); }}"
                           f"QMenu::indicator:exclusive:unchecked {{ image: url({icons.png('radio off', QColor(ink.red(), ink.green(), ink.blue(), 110), 14)}); }}"
                           f"QDockWidget::close-button {{ image: url({icons.png('close', ink, 18)}); icon-size: 18px; }}"
                           f"QDockWidget::close-button:hover {{ image: url({icons.png('close hover', ink, 18)}); }}"
                           f"QDockWidget::float-button {{ image: url({icons.png('detach', ink, 18)}); icon-size: 18px; }}")
        # The menus' own font and size, if chosen (View > Look > Menu font).
        family, size = self._settings.get("menu_font"), self._settings.get("menu_font_size")
        if family or size:
            parts = ([f"font-family: '{family}';"] if family else []) + ([f"font-size: {int(size)}pt;"] if size else [])
            self._arrow_css += "QMenu, QMenuBar { " + " ".join(parts) + " }"
        mark = QColor(theme_module.TAB_MARK.get(theme_module.load_theme()) or ink.name())
        self._close_css = (f"QTabBar::close-button {{ image: url({icons.png('tab close', ink, 18)}); subcontrol-position: right;"
                           " width: 18px; height: 18px; }"
                           f"QTabBar::close-button:hover {{ image: url({icons.png('tab close hover', mark, 18)}); }}")
        self._set_window_sheet()
        self._tab_style = ""
        self._fit_tabs()

    def _ms(self, key: str) -> int:
        """A timing in milliseconds: this window's setting, else its theme's (Settings > Timing)."""
        from . import timing

        return timing.ms(key, self._settings, self.theme.name if getattr(self, "theme", None) else None)

    def _start_channel(self) -> None:
        """Settings > Transfer channel: one channel for the program, made by the first window that finds it switched on."""
        global _channel
        if _channel is not None or not self._settings.get("transfer_channel", False):
            return
        from .transferchannel import Channel

        _channel = Channel(parent=QApplication.instance())

    def _undo_file(self) -> Path:
        return theme_module.theme_path().parent / "undo.json"

    def _keep_undo(self) -> None:
        """Settings > Undo: the undo history of the last run comes back in the first window (not in a window that keeps no trace)."""
        global _undo_loaded
        if _undo_loaded or getattr(self, "private", False) or not self._settings.get("undo_keep"):
            return
        _undo_loaded = True
        self.history.load_from(self._undo_file())

    def _save_undo(self) -> None:
        if getattr(self, "private", False) or not self._settings.get("undo_keep") or _resetting or not self.history.can_undo() and not self.history.can_redo():
            return
        from . import limits

        try:
            self.history.save_to(self._undo_file(), limits.get("undo_persist_mb", self._settings))
        except OSError:
            pass

    def _open_content_search(self) -> None:
        view = self._active_view()
        if view is not None and hasattr(view, "open_content_search"):
            view.open_content_search()

    def _open_filter(self) -> None:
        view = self._active_view()
        if view is not None and hasattr(view, "open_filter"):
            view.open_filter()

    def _open_search(self) -> None:
        from .search import SearchPopup

        permanent = self._settings.get("popups", "temporary") == "permanent"
        if self._search_popup is not None and self._search_popup.permanent != permanent:
            self._search_popup.close()
            self._search_popup.deleteLater()
            self._search_popup = None
        if self._search_popup is None:
            self._search_popup = SearchPopup(self._query, self, permanent=permanent)
            self._search_popup.folder_chosen.connect(lambda p: self._active_view() and self._active_view().navigate(p))
            self._search_popup.changed.connect(self._search)
            self._search_popup.choose_shown.connect(lambda: self._active_view() and self._active_view().choose_all_shown())
            self._search_popup.hide_matching.connect(self._add_hiding)
            self._search_popup.edit_hiding.connect(self._edit_hiding)
        view = self._active_view()
        if view is not None:
            self._search_popup.set_folder(view.current_folder_path())
        self._search_popup.open_at(self.search_btn)
        self.search_btn.setChecked(self._query.active())

    def _search(self, query) -> None:
        """Hides files whose names do not match in the open columns of this tab (folders stay, to keep the cascade); an empty search shows all."""
        from PySide6.QtWidgets import QListView

        from .search import item_matcher

        self._query = query
        self.search_btn.setChecked(query.active())
        view = self._active_view()
        if view is None:
            return
        ok = item_matcher(query)
        for lst in view.columns.findChildren(QListView):
            root = lst.rootIndex()
            hits = []
            for r in range(self.model.rowCount(root)):
                idx = self.model.index(r, 0, root)
                hit = ok is None or self.model.isDir(idx) or ok(self.model.filePath(idx))
                if hit and ok is not None and not self.model.isDir(idx):
                    hits.append(r)
                lst.setRowHidden(r, not hit)
            if ok is not None and query.show != "all" and hits:
                keep = hits[0] if query.show == "first" else hits[-1]
                for r in hits:
                    lst.setRowHidden(r, r != keep)
        view.say(f'Search "{query.text}"' if query.active() else "")

    def _init_view_menu(self) -> None:
        """View in two tiers: Theme, Cascade, Panes, Sort, then toggles."""
        view_menu = self.menuBar().addMenu("&View")

        theme_menu = view_menu.addMenu("Theme")
        group = QActionGroup(self)
        current = theme_module.load_theme()
        from . import i18n

        for name in i18n.by_name(list(theme_module.THEMES)):
            label = name
            value = name
            # Each theme with its variants: Theme > Panda > Regular.
            sub = theme_menu.addMenu(label)
            own = theme_module.THEME_VARIANT.get(name, "Regular")
            for v in ("Compact", "Regular", "Spacious"):
                a = sub.addAction(v + (" (Recommended)" if v == own else ""))
                a.setCheckable(True)
                is_now = value == current and                     (self._settings.get("variant") or own) == v
                a.setChecked(is_now)
                a.triggered.connect(lambda checked, n=value, vv=v, o=own: (self._set_theme(n),
                                                                            self._set_variant(None if vv == o else vv)))
                group.addAction(a)
        # (No separate Variant menu: each theme lists its own variants.)
        from PySide6.QtWidgets import QMenu as _QM

        variant_menu = _QM("Variant", self)
        vgroup = QActionGroup(self)
        # Three choices; the theme's own one says so ("Regular (Recommended)"), and choosing it follows the theme from then on.
        self._variant_actions = {}
        for value in ("Compact", "Regular", "Spacious"):
            action = variant_menu.addAction(value)
            action.setCheckable(True)
            action.triggered.connect(lambda checked, v=value: self._set_variant(None if v == self._theme_variant() else v))
            vgroup.addAction(action)
            self._variant_actions[value] = action
        self._label_variants()
        # Look: The theme's colours and letters changed one by one.
        from PySide6.QtWidgets import QMenu as _LookMenu

        look_menu = _LookMenu("Look", self)  # a lasting preference: it sits in Settings (below), not in View
        look_menu.addAction("Font...", self._choose_font)
        look_menu.addAction("Menu font...", self._choose_menu_font)
        look_menu.addAction("Text color...", lambda: self._choose_color("foreground", "Text color"))
        look_menu.addAction("Background color...", lambda: self._choose_color("background", "Background color"))
        look_menu.addSeparator()
        look_menu.addAction("Chevron color...", lambda: self._choose_color("chevron_color", "Chevron color"))
        look_menu.addAction("Open folder chevron color...", lambda: self._choose_color("chevron_open_color", "Open folder chevron color"))
        depth = look_menu.addAction("Chevron color by column")
        depth.setCheckable(True)
        depth.setChecked(bool(self._settings.get("chevron_by_depth")))
        depth.toggled.connect(lambda on: (self._save_setting("chevron_by_depth", on), self._apply_arrows(), self._rebuild_all_tabs()))
        self._pack_menu = look_menu.addMenu("Icon pack")
        self._pack_menu.aboutToShow.connect(self._fill_pack_menu)
        look_menu.addSeparator()
        look_menu.addAction("Progress color...", self._choose_progress_colors)
        look_menu.addAction("Transparency...", self._transparency)
        look_menu.addSeparator()
        look_menu.addAction("Look reset", self._reset_look)
        look_menu.addAction("Theme's default", self._theme_defaults)

        cascade_menu = view_menu.addMenu("Cascade")
        self._cascade_actions = []
        cascade_group = QActionGroup(self)
        for label, direction, keys in (
            ("Left to right", "ltr", "Ctrl+Alt+1"),
            ("Right to left", "rtl", "Ctrl+Alt+2"),
            ("Top to bottom", "ttb", "Ctrl+Alt+3"),
        ):
            action = cascade_menu.addAction(f"{label}\t{keys}")
            action.setCheckable(True)
            action.setChecked(direction == self._settings["cascade_direction"])
            action.triggered.connect(lambda checked, d=direction: checked and self._on_set_cascade_direction(d))
            action.setData(direction)
            cascade_group.addAction(action)
            self._cascade_actions.append(action)
        panes_menu = view_menu.addMenu("Pane")
        # Place is shown by its sections (below): None ticked hides it.
        self._dock.setVisible(self._settings.get("show_place", True))
        view_menu.addSeparator()
        for label, key, widget in (("Toolbar\tCtrl+Shift+M", "show_toolbar", self._toolbar),):
            a = view_menu.addAction(label)
            self._toolbar_action = a
            a.setCheckable(True)
            a.setChecked(self._settings.get(key, True))
            widget.setVisible(self._settings.get(key, True))
            a.toggled.connect(lambda on, k=key, w=widget: (w.setVisible(on), self._save_setting(k, on)))
            # The pane's own close button unticks it; closing the window does not.
            widget.visibilityChanged.connect(lambda on, a=a: _sync_pane(self, a, on))
        from PySide6.QtGui import QAction as _QAct

        self._terminal_action = _QAct("Terminal\tCtrl+`", self)  # not in the menu until it takes keys (TODO)
        self._terminal_action.setCheckable(True)
        self._terminal_action.toggled.connect(self._show_terminal)
        from PySide6.QtGui import QKeySequence as _Keys
        from PySide6.QtGui import QShortcut as _Shortcut

        _Shortcut(_Keys("Ctrl+`"), self, activated=lambda: self._terminal_action.toggle())
        self._menu_bar_action = view_menu.addAction("Menu bar\tCtrl+M")  # not a pane; Ctrl+M brings it back
        self._menu_bar_action.setCheckable(True)
        self._menu_bar_action.setChecked(self._settings.get("show_menu_bar", True))
        self._menu_bar_action.toggled.connect(self._set_menu_bar)
        self._status_line_action = view_menu.addAction("Status line\tCtrl+Shift+L")  # hidden for room; copies and questions still show it
        self._status_line_action.setCheckable(True)
        self._status_line_action.setChecked(self._settings.get("show_status_line", True))
        self._status_line_action.toggled.connect(self._set_status_line)
        # One switch in two places (here and Settings > Feature > Information panel): both read and write info_panel.
        self._info_action = view_menu.addAction("Information panel	F11")
        self._info_action.setCheckable(True)
        self._info_action.setChecked(bool(self._settings.get("info_panel", False)))
        self._info_action.triggered.connect(lambda on: [v.toggle_info(on) for v in self._each_view() if hasattr(v, "toggle_info")])
        view_menu.addSeparator()
        panes_menu.addSeparator()
        # The pane of places, named by where it is (Left pane, Right pane, ...): each of its sections shown or not, moved up or down, moved out as a panel, and one's own renamed or removed; the pane itself moved to another side. Built again each time the menu opens, so it follows where things are.
        self._section_actions = {}
        for sec in self.sidebar.sections():
            shown = self._settings.get("show_" + sec.name.lower().replace(" ", "_"), True)
            sec.setVisible(shown and not (self.private and sec is self.sidebar.recent))
        self._place_menu = panes_menu.addMenu(self._pane_name())
        self._place_menu.aboutToShow.connect(self._fill_place_menu)
        self._place_menu.aboutToHide.connect(lambda: setattr(self, "_place_menu_at", self._place_menu.pos()))
        self._fill_place_menu()
        # (Where the status line stands, in the window or of its own, is Settings > Layout > Status line in; showing it is View > Status line.)

        self._view_menu = view_menu
        self._sort_menu = add_sort_menu(view_menu, self._settings["sort_by"], self._settings["sort_descending"], self._set_sort)
        self._sort_button.setMenu(self._sort_menu)
        set_sort(self.model, self._settings["sort_by"], self._settings["sort_descending"])
        grouping = self._group_button.menu()
        if grouping is not None:
            grouping.setTitle("Grouping")
            view_menu.addMenu(grouping)
        show_menu = view_menu.addMenu("Show")
        show_menu.addAction(self.hidden_action)
        self.status_bar_action = show_menu.addAction("Item count and size")
        self.status_bar_action.setCheckable(True)
        self.status_bar_action.setChecked(self._settings["show_status_bar"])
        self.status_bar_action.triggered.connect(self._on_toggle_status_bar)
        self.tooltips_action = show_menu.addAction("Tooltips with size and date")
        self.tooltips_action.setCheckable(True)
        self.tooltips_action.setChecked(self._settings["show_tooltips"])
        self.tooltips_action.triggered.connect(self._on_toggle_tooltips)
        ext = show_menu.addAction("File extension")
        ext.setCheckable(True)
        ext.setChecked(not self._settings.get("hide_extensions", False))

        def toggle_ext(on):
            from .file_view import _DirectoryArrowDelegate

            _DirectoryArrowDelegate.hide_extensions = not on
            self._save_setting("hide_extensions", not on)
            self._rebuild_all_tabs()

        ext.triggered.connect(toggle_ext)
        from .file_view import _DirectoryArrowDelegate

        _DirectoryArrowDelegate.hide_extensions = bool(self._settings.get("hide_extensions", False))
        self.hidden_action.setText("Hidden item")
        self.hidden_action.setShortcut("Ctrl+H")

        # With the menu bar hidden, its menus are under ☰ on the toolbar.
        from PySide6.QtWidgets import QMenu

        self._menu_button = QToolButton()
        self._menu_button.setText("")
        self._menu_button.setToolTip("Menus: Every menu (Ctrl+M shows menu bar)")
        self._menu_button.setAutoRaise(True)
        self._menu_button.setPopupMode(QToolButton.InstantPopup)
        self._menu_button.setStyleSheet("QToolButton::menu-indicator { image: none; width: 0; }")
        self._menu_button_action = self._toolbar.insertWidget(self._toolbar.actions()[0], self._menu_button)
        settings_menu = self.menuBar().addMenu("&Settings")
        help_menu = self.menuBar().addMenu("&Help")
        # Snap, at the menu bar's right end: one button stepping through left half, right half, and back where the window was; its picture shows the next step.
        snap = QToolButton()
        snap.setAutoRaise(True)
        snap.setIconSize(QSize(18, 14))
        snap.clicked.connect(self._snap_next)
        self._snap_button = snap
        self._snap_step = self._first_snap()
        self._snap_from = None
        self._show_snap()
        tb = getattr(self, "_toolbar_snap", None)
        if tb is not None:
            tb.addWidget(snap)
        else:
            self.menuBar().setCornerWidget(snap, Qt.TopRightCorner)
        from PySide6.QtCore import QTimer as _QTh

        _QTh.singleShot(0, self._wire_hover)
        # And in View, each step on its own.
        snap_menu = self._view_menu.addMenu("Snap")
        for label, step in (("To left half", "left"), ("To right half", "right"), ("Back where it was", "back")):
            snap_menu.addAction(label, lambda s=step: self._snap_to(s))
        help_menu.addAction("Keyboard shortcut\tF1", self._show_keys)
        help_menu.addAction("Welcome", self._show_welcome)
        # Language first, easy to find: Each in its own name (বাংলা, 日本語), so it reads whatever the language shown now.
        self._language_menu = settings_menu.addMenu("Language")
        self._language_menu.aboutToShow.connect(self._fill_language_menu)
        settings_menu.addSeparator()
        settings_menu.addMenu(look_menu)
        settings_menu.addAction("Layout...", self._layout)
        settings_menu.addAction("Mouse...", self._mouse)
        settings_menu.addAction("Behavior...", self._behavior)
        settings_menu.addAction("Feature...", self._feature)
        settings_menu.addAction("Key...", self._key_dialog)
        settings_menu.addSeparator()
        # Sound: On or off, and each action's own tone (Test to hear it, Default for the one it came with).
        from . import sounds as _snd

        _snd.CHOSEN.update(self._settings.get("sound_for") or {})
        sound_menu = settings_menu.addMenu("Sound")
        sound = sound_menu.addAction("Sound")
        sound.setCheckable(True)
        sound.setChecked(bool(self._settings.get("sounds")))
        sound.toggled.connect(lambda on: self._save_setting("sounds", on))
        sound_menu.addSeparator()
        for action, (label, _default) in _snd.ACTIONS.items():
            sub = sound_menu.addMenu(label)
            sub.aboutToShow.connect(lambda s=sub, a=action: self._fill_sound_menu(s, a))
        settings_menu.addSeparator()
        settings_menu.addAction("Configuration file", self._open_settings_file)
        theme_file = settings_menu.addMenu("Theme file")
        theme_file.addAction("Save...", self._save_theme_file)
        theme_file.addAction("Load...", self._load_theme_file)
        settings_menu.addAction("Reset...", self._reset_all)
        all_menus = QMenu(self._menu_button)
        for m in self.menuBar().findChildren(QMenu, options=Qt.FindDirectChildrenOnly):
            all_menus.addMenu(m)
        self._menu_button.setMenu(all_menus)
        on = self._settings.get("show_menu_bar", True)
        self.menuBar().setVisible(on)
        self._menu_button_action.setVisible(not on)
        from PySide6.QtGui import QKeySequence, QShortcut

        QShortcut(QKeySequence("Ctrl+M"), self, activated=lambda: self._menu_bar_action.toggle())
        QShortcut(QKeySequence("Ctrl+Shift+M"), self, activated=lambda: self._toolbar_action.toggle())  # works with the menu bar hidden too
        QShortcut(QKeySequence("Ctrl+Shift+L"), self, activated=lambda: self._status_line_action.toggle())
        if self._settings.get("opacity"):
            self.setWindowOpacity(int(self._settings["opacity"]) / 100)

    def _set_window_sheet(self) -> None:
        """The window's style sheet: its theme's, then the arrows and the parts of its own (a band for a window of its own kind), in that order."""
        sheet = self.theme.sheet + "/*arrows*/" + self._arrow_css + self._band_css + self._extra_css
        if sheet != self.styleSheet():
            self.setStyleSheet(sheet)
        if self.theme.palette is not None:
            self.setPalette(self.theme.palette)  # after the sheet: a new sheet puts back the palette the window had before it

    def _theme_globals(self) -> None:
        """The program-wide values that depend on the theme, set for this window's: the bookmark mark, the chevron and its motion, the badge motion, the progress and the trail."""
        from . import icons, progress
        from .file_view import _DirectoryArrowDelegate, _Marks, set_arrow_motion

        name = self.theme.name
        theme_module._CURRENT[0] = name
        icons.THEME_KEY = name.replace(" ", "-")
        icons.BOOKMARK_MARK = icons.THEME_BOOKMARK.get(name, "ribbon")
        icons.ARROW_SHAPE = self._settings.get("arrow_shape") or theme_module.THEME_CHEVRON.get(name, "triangle")
        set_arrow_motion(self._settings.get("chevron_motion") or theme_module.THEME_MOTION.get(name, "still"))
        motion = self._settings.get("badge_motion", "theme")
        _Marks.badge_motion = theme_module.THEME_BADGE_MOTION.get(name, "pulse") if motion == "theme" else motion
        progress.THEME = name
        _DirectoryArrowDelegate.trail = self._settings.get("trail") or theme_module.THEME_TRAIL.get(name, "soft")

    @_own_theme
    def _apply_arrows(self) -> None:
        from . import icons
        from .file_view import _DirectoryArrowDelegate, set_arrow_motion

        icons.BOOKMARK_MARK = icons.THEME_BOOKMARK.get(theme_module.load_theme(), "ribbon")
        icons.ARROW_SHAPE = self._settings.get("arrow_shape") or theme_module.THEME_CHEVRON.get(theme_module.load_theme(), "triangle")
        _DirectoryArrowDelegate.open_color = self._settings.get("chevron_open_color")
        _DirectoryArrowDelegate.by_depth = bool(self._settings.get("chevron_by_depth"))
        _DirectoryArrowDelegate.scale = float(self._settings.get("chevron_size") or 1.0)
        from . import settings30

        _DirectoryArrowDelegate.place = settings30.value(self._settings, "chevron_place", theme_module.load_theme())
        _DirectoryArrowDelegate.fill = settings30.value(self._settings, "chevron_fill", theme_module.load_theme())
        icons.ARROW_FILL = _DirectoryArrowDelegate.fill
        icons.ARROW_SCALE = _DirectoryArrowDelegate.scale
        set_arrow_motion(self._settings.get("chevron_motion") or theme_module.THEME_MOTION.get(theme_module.load_theme(), "still"))
        if hasattr(self, "_toolbar"):
            for win in all_windows():
                win._tint_toolbar()
                for view in win._each_view():
                    for lst in view.columns.findChildren(QWidget):
                        if hasattr(lst, "viewport"):
                            lst.viewport().update()

    def _layout(self) -> None:
        """View > Layout...: Where things are and how big, as drop-down choices (applied at once, kept)."""
        from PySide6.QtWidgets import (
            QComboBox,
            QDialog,
            QDialogButtonBox,
            QFormLayout,
            QGroupBox,
            QVBoxLayout,
        )

        dlg = QDialog(self)
        dlg.setWindowTitle("Layout")
        dlg.setSizeGripEnabled(True)
        lay = QVBoxLayout(dlg)
        # Tabs (as Behavior), each scrolling if it needs more room.
        from PySide6.QtWidgets import QScrollArea, QTabWidget
        from PySide6.QtWidgets import QWidget as _W

        tabs = QTabWidget()
        tabs.setStyleSheet("QTabBar::tab { padding: 5px 16px; }")  # room on both sides of each name

        def _page(title, box):
            inner = _W()
            v = QVBoxLayout(inner)
            v.addWidget(box)
            v.addStretch()
            sc = QScrollArea()
            sc.setWidgetResizable(True)
            sc.setFrameShape(QScrollArea.NoFrame)
            sc.setWidget(inner)
            box.setTitle("")
            tabs.addTab(sc, title)

        def group(title, rows):
            box = QGroupBox(title)
            form = QFormLayout(box)
            # Only what the cascade in use can show: column width and the scroll bar for columns (left/right), folder height for rows.
            ttb = self._settings.get("cascade_direction") == "ttb"
            skip = {"band_lines"} if not ttb else {"column_width_px", "scrollbar_position"}
            for label, key, options, apply in rows:
                if key in skip:
                    continue
                c = QComboBox()
                for text, value in options:
                    c.addItem(text, value)
                c.setCurrentIndex(max(0, c.findData(self._settings.get(key))))
                c.currentIndexChanged.connect(lambda _i, c=c, k=key, f=apply: (self._save_setting(k, c.currentData()), f(c.currentData())))
                form.addRow(label, c)
            _page(title, box)  # each group a tab of its own

        rebuild = lambda v: self._rebuild_all_tabs()
        group("Pane", (
            ("Tab", "tab_position", (("Top", "top"), ("Bottom", "bottom"), ("Left", "left"), ("Right", "right")), self._place_tabs),
            ("Status line", "status_position", (("Bottom", "bottom"), ("Top", "top")), lambda v: [view.place_status(v) for view in self._each_view()]),
            ("Status line in", "status_window", (("Window", "attached"), ("Own window", "window"), ("Own window without title bar", "headless")), lambda v: self._place_status_window(v)),
            ("Corners", "corner_radius", (("Theme's own", None), ("Square (0)", 0), ("Slight (3)", 3), ("Round (7)", 7), ("Rounder (12)", 12), ("Very round (16)", 16)),
             lambda v: [(w._round_corners(), setattr(w, "_tab_style", ""), w._fit_tabs()) for w in QApplication.topLevelWidgets() if isinstance(w, MainWindow)]),
            ("Long address", "address_overflow", (("Scroll (every folder stays)", "scroll"), ("Collapse first ones into «", "collapse")),
             lambda v: [setattr(view.address_bar, "overflow", v) or view.address_bar.setText(view.address_bar._full) for view in self._each_view()]),
            ("New tab buttons", "tab_buttons", (("After last tab", "follow"), ("At right end, always in view", "end")),
             lambda v: self.place_tab_buttons(v)),
            ("Line between tabs", "tab_divider", (("Theme's", None), ("(None)", "none"), ("Faint", "faint"), ("Line", "line")),
             lambda v: (setattr(self, "_tab_style", ""), self._fit_tabs())),
            ("Toolbar under pointer", "hover_effect", (("Theme's", None), ("Tint", "tint"), ("Enlarge", "enlarge"), ("(None)", "none")),
             lambda v: theme_module.apply_theme(QApplication.instance(), theme_module.load_theme())),
            ("New tab buttons look", "tab_buttons_style", (("Side by side", "row"), ("One button (others on hover)", "one")),
             lambda v: self.tab_buttons_style(v)),
            ("Copy and move rows", "transfer_detail", (("File, from and to which folder", "folders"), ("File only", "short")),
             lambda v: setattr(__import__("rill.statusbar", fromlist=["TransferRow"]).TransferRow, "detail", v)),
            ("Status line shown", "status_shown", (("Always", "always"), ("When needed", "needed"), ("For questions and copies only", "never"), ("For questions only", "questions")), self._set_status_shown),
            ("Status line buttons", "status_buttons", (("On hover", "hover"), ("Always", "always"), ("Never", "never")),
             lambda v: [view.status.show_buttons() for view in self._each_view()]),
        ))
        group("Density", (
            ("Spacing", "density", (("Compact", "compact"), ("Regular", "comfortable"), ("Spacious", "spacious")),
             lambda v: (self._rebuild_all_tabs(), self._apply_density())),
        ))
        marks = (("Theme's", None),) + tuple((m, m) for m in theme_module.PRIVATE_MARKS) + (("(None)", ""),)
        group("Private window", (
            ("Private icon", "private_mark", marks, lambda v: self._each_window("_apply_private_mark")),
            ("Closes after (open)", "private_max_minutes", (("Never", 0), ("30 minutes", 30), ("1 hour", 60), ("2 hours", 120)), lambda v: None),
            ("Closes after (unused)", "private_idle_minutes", (("Never", 0), ("5 minutes", 5), ("15 minutes", 15), ("30 minutes", 30)), lambda v: None),
            ("Mark placed", "private_mark_place", (("Before name", "before"), ("After name", "after")), lambda v: self._each_window("_apply_private_mark")),
            ("Dates of a copy", "private_dates", (("Theme's", None), ("Unspecified (1 January 1980)", "unspecified"), ("Fixed", "fixed"), ("Random in range", "random"), ("Time of copy", "copy"), ("Keep original time", "keep")), lambda v: None),
            ("Fixed date", "private_date_fixed", (("1 January 1980", "1980-01-01 00:00"), ("15 June 1985", "1985-06-15 12:00"), ("1 January 1990", "1990-01-01 00:00"), ("1 January 2000", "2000-01-01 00:00")), lambda v: None),
            ("Random range", "private_date_range", (("1980s", "1980s"), ("1990s", "1990s"), ("2000s", "2000s"), ("Past year", "year")), lambda v: None),
            ("Private shown as", "private_style", (("Theme's", None), ("Icon: 🤐", "icon"), ("Text: (Private)", "text"), ("Text and icon: (Private) 🤐", "both")),
             lambda v: self._each_window("_apply_private_mark")),
        ))
        # edition: remote
        from .remote import marks as remote_marks

        group("Remote", (
            ("Remote icon", "remote_mark", (("Usual", None),) + tuple((m, m) for m in remote_marks.MARKS) + (("(None)", ""),),
             lambda v: self._each_window("_apply_remote_mark")),
            ("Opens in", "remote_open_in", (("Tab", "tab"), ("Window", "window")), lambda v: None),
            ("Mark placed", "remote_mark_place", (("Before name", "before"), ("After name", "after")),
             lambda v: self._each_window("_apply_remote_mark")),
            ("Remote shown as", "remote_style", (("Usual", None), ("Icon: 🌐", "icon"), ("Text: (Remote)", "text"), ("Text and icon: (Remote) 🌐", "both")),
             lambda v: self._each_window("_apply_remote_mark")),
            ("Server number behind the list", "number_background", (("Theme's", None), ("On", "on"), ("Off", "off")), lambda v: self._each_window("_apply_remote_mark")),
            ("Server number on the clipboard", "number_on_clip", (("On", "on"), ("Off", "off")), lambda v: self._each_window("_apply_remote_mark")),
            ("Server number placed", "number_place", (("Above arrow", "above"), ("Beside clipboard", "beside")), lambda v: self._each_window("_apply_remote_mark")),
            ("Local place shows", "local_number", (("Theme's", None), ("Nothing", "none"), ("0", "zero")), lambda v: self._each_window("_apply_remote_mark")),
            ("Server number size", "number_size", (("Small", "small"), ("Medium", "medium"), ("Large", "large")), lambda v: self._each_window("_apply_remote_mark")),
        ))
        # edition: end
        group("Columns", (
            ("Column width", "column_width_px", (("Theme's", None), ("Narrow", 160), ("Normal", 220), ("Wide", 300), ("Extra wide", 400)), rebuild),
            ("Names too long for a column", "name_fit", (("Theme's", None), ("Shortened at the end", "end"), ("Shortened in the middle", "middle"), ("Two lines", "wrap"), ("Widen the column", "widen")), rebuild),
            ("Widest column (when widening)", "name_widen_max", (("300 px", 300), ("400 px", 400), ("600 px", 600), ("800 px", 800)), rebuild),
            ("Folder height", "band_lines", (("2 lines", 2), ("4 lines", 4), ("6 lines", 6), ("10 lines", 10)), rebuild),
            ("Scrollbar", "scrollbar_position", (("Bottom", "bottom"), ("Top", "top")), rebuild),
            ("Open folder chevron", "chevron_motion", (("Theme's", None), ("Still", "still"), ("Pulse", "pulse"), ("Turn", "turn"), ("Glitter", "glitter")),
             lambda v: self._apply_arrows()),
            ("Chevron placed", "chevron_place", (("Theme's", None), ("Pinned at the right", "right"), ("Right after the name", "after"), ("Hidden for long names", "long_hidden"), ("On hover only", "hover")),
             lambda v: (self._apply_arrows(), self._rebuild_all_tabs())),
            ("Chevron fill", "chevron_fill", (("Theme's", None), ("Open filled, others outline", "open"), ("All filled", "filled"), ("All outline", "outline")),
             lambda v: (self._apply_arrows(), self._rebuild_all_tabs())),
            ("Chevron size", "chevron_size", (("Regular", 1.0), ("Large", 1.25), ("Larger", 1.5)), lambda v: (self._apply_arrows(), self._rebuild_all_tabs())),
            ("Open folder mark", "trail", (("Theme's", None), ("Soft band", "soft"), ("Full highlight", "full"), ("Bar at edge", "bar"), ("(None)", "none")),
             lambda v: (self._apply_trail(), self._rebuild_all_tabs())),
            ("Chevron shape (everywhere)", "arrow_shape", (("Theme's", None), ("Triangle", "triangle"), ("Angle", "chevron"), ("Double angle", "double"),
                                                          ("Plus (minus when open)", "plus"), ("Dot (ring when closed)", "dot"),
                                                          ("Rounded triangle", "rounded"), ("Arrow", "arrow"), ("Leaf", "leaf")),
             lambda v: (self._apply_arrows(), self._tint_toolbar(), self._rebuild_all_tabs())),
        ))
        from . import progress

        group("Progress (copies, disk space)", (
            ("Style", "progress_style", progress.STYLES, lambda v: self._apply_progress()),
            ("Fill", "progress_fill", progress.FILLS, lambda v: self._apply_progress()),
            ("Rainbow direction", "progress_reverse", (("Red to violet", False), ("Violet to red", True)), lambda v: self._apply_progress()),
            ("Percentage", "progress_label", progress.LABELS, lambda v: self._apply_progress()),
            ("Number as", "progress_number", progress.NUMBERS, lambda v: self._apply_progress()),
            ("Effect", "progress_effect", progress.EFFECTS, lambda v: self._apply_progress()),
            ("Counts past their limit", "count_cap", (("Theme's", None), ("9999+", "plus"), ("Whole number", "extend")), lambda v: None),
            ("Finished copy stays", "done_stay", (("Theme's", None), ("∞ (until closed)", "inf"), ("0 s (gone at once)", 0), ("2 s", 2), ("5 s", 5),
                                                    ("10 s", 10), ("30 s", 30)), lambda v: None),
            ("Long folder names", "folder_name_fit", (("Theme's", None), ("Shortened in the middle", "middle"), ("Shortened at the end", "end"),
                                                       ("Scrolling", "scroll"), ("In full", "full")), lambda v: None),
            ("Folder name length", "folder_name_length", (("Short (14)", 14), ("Normal (22)", 22), ("Long (32)", 32)), lambda v: None),
        ))
        box = QDialogButtonBox(QDialogButtonBox.Close)
        box.rejected.connect(dlg.accept)
        lay.addWidget(tabs)
        lay.addWidget(box)
        dlg.resize(max(520, dlg.sizeHint().width()), min(520, dlg.sizeHint().height()))
        dlg.exec()

    def _choose_progress_colors(self) -> None:
        from PySide6.QtWidgets import QColorDialog

        a = QColorDialog.getColor(QColor(self._settings.get("progress_color_a") or self.palette().highlight().color().lighter(150)), self, "Progress: Start color")
        if not a.isValid():
            return
        b = QColorDialog.getColor(QColor(self._settings.get("progress_color_b") or a.name()), self, "Progress: End color (the same for a plain fill)")
        if not b.isValid():
            return
        self._save_setting("progress_color_a", a.name())
        self._save_setting("progress_color_b", b.name())
        self._apply_progress()

    DENSITY = {"compact": (18, 22, 0, 1), "comfortable": (20, 24, 1, 2), "spacious": (24, 30, 4, 4)}

    def _apply_density(self) -> None:
        """Compact shows the most at once; Spacious gives everything room."""
        icon, tab_h, row_gap, pad = self.DENSITY.get(self._settings.get("density") or "comfortable", self.DENSITY["comfortable"])
        self._toolbar.setIconSize(QSize(icon, icon))
        self._toolbar.setStyleSheet(f"QToolBar {{ spacing: {pad}px; padding: {pad // 2}px 4px; }}")
        self._tab_height = tab_h
        self._tab_style = ""
        self._fit_tabs()
        # The Place title as tall as a tab, so the two strips line up.
        fh = self.fontMetrics().height()
        pad = max(2, (tab_h + 2 - fh) // 2)
        self._dock.setStyleSheet(f"QDockWidget::title {{ padding: {pad}px 6px {pad}px 6px; }}" + "/*backing*/"
                                 + theme_module.backing_css(theme_module.load_theme()))
        for view in self._each_view():
            for lst in view.columns.findChildren(QWidget):
                if hasattr(lst, "setSpacing"):
                    lst.setSpacing(row_gap)
        for sec in self.sidebar.sections():
            sec.list.setIndentation(10 + pad * 2)

    @_own_theme
    def _apply_progress(self) -> None:
        from . import progress

        # Unless one chose a style: The theme's own (a bar where it has none).
        progress.STYLE = self._settings.get("progress_style") or "theme"
        progress.THEME = theme_module.load_theme()
        from . import progress_themes

        progress_themes.DIRECTION = self._settings.get("cascade_direction", "ltr")  # right to left mirrors the scene
        progress.FILL = self._settings.get("progress_fill") or "gradient"
        if progress.FILL not in ("gradient", "rainbow"):
            progress.FILL = "gradient"
        progress.REVERSE = bool(self._settings.get("progress_reverse"))
        progress.LABEL = self._settings.get("progress_label") or "after"
        progress.NUMBER = self._settings.get("progress_number") or "percent"
        progress.EFFECT = self._settings.get("progress_effect") or "none"
        a, b = self._settings.get("progress_color_a"), self._settings.get("progress_color_b")
        progress.COLORS = (a, b) if a and b else None
        for w in QApplication.allWidgets():
            if w.__class__.__name__ in ("ProgressView",) or w is self.sidebar.drives.list.viewport():
                w.update()

    def _reset_look(self) -> None:
        for k in ("font", "font_size", "background", "foreground", "chevron_color", "chevron_open_color", "chevron_by_depth", "chevron_motion", "progress_color_a", "progress_color_b"):
            self._save_setting(k, None)
        self._set_theme(theme_module.load_theme())

    def _theme_defaults(self) -> None:
        """Every choice the theme makes (variant, chevron, its motion, the open-folder mark, the line between tabs, the toolbar under the pointer) back to the theme's own."""
        for k in theme_module.THEME_OWNED:
            self._save_setting(k, None)
        self._set_theme(theme_module.load_theme())
        self._apply_trail()
        self._apply_arrows()

    _AREAS = {"left": Qt.LeftDockWidgetArea, "right": Qt.RightDockWidgetArea, "top": Qt.TopDockWidgetArea, "bottom": Qt.BottomDockWidgetArea}

    def _pane_name(self) -> str:
        """The pane of places, by the side it is on: Left pane, Right pane, Top pane or Bottom pane."""
        area = self.dockWidgetArea(self._dock) if hasattr(self, "_dock") else Qt.LeftDockWidgetArea
        return {Qt.RightDockWidgetArea: "Right pane", Qt.TopDockWidgetArea: "Top pane", Qt.BottomDockWidgetArea: "Bottom pane"}.get(area, "Left pane")

    def _show_section(self, sec, on: bool) -> None:
        sec.setVisible(on)
        self._save_setting("show_" + sec.name.lower().replace(" ", "_"), on)
        self._place_by_sections()

    def _place_menu_again(self) -> None:
        """After a move, the pane's menu opens again where it was, drawn for the new order (no need to go back to the menu bar)."""
        from PySide6.QtCore import QTimer

        at = getattr(self, "_place_menu_at", None)
        if at is not None:
            QTimer.singleShot(0, lambda: self._place_menu.popup(at))

    def _fill_place_menu(self) -> None:
        """The pane's menu as things are now (its title too: the pane may have moved)."""
        m = self._place_menu
        m.clear()
        m.setTitle(self._pane_name())
        self._section_actions = {}
        secs = list(self.sidebar.sections())
        inside = [x for x in secs if self.sidebar.indexOf(x) >= 0]
        for sec in secs:
            sub = m.addMenu(sec.name)
            a = sub.addAction("Shown")
            a.setCheckable(True)
            a.setChecked(sec.isVisible())
            a.toggled.connect(lambda on, sec=sec: self._show_section(sec, on))
            self._section_actions[sec.name] = a
            if sec in inside:
                k = inside.index(sec)
                sub.addAction("Moving up", lambda sec=sec: (self.sidebar.move_section(sec, -1), self._place_menu_again())).setEnabled(k > 0)
                sub.addAction("Moving down", lambda sec=sec: (self.sidebar.move_section(sec, 1), self._place_menu_again())).setEnabled(k < len(inside) - 1)
                sub.addAction("Moving out as a panel", lambda sec=sec: self.sidebar.move_out.emit(sec))
            else:
                sub.addAction("Back into the pane", lambda sec=sec: self.sidebar.take_back(sec))
            if getattr(sec, "own", False):
                sub.addSeparator()
                sub.addAction("Rename...", lambda sec=sec: self.sidebar.rename_section(sec))
                sub.addAction("Removal", lambda sec=sec: self.sidebar.remove_section(sec))
        m.addSeparator()
        m.addAction("New section...", self.sidebar.new_section)
        # The pane stays on the left for now: the other sides did not work well (moving it is in the long-term TODO).

    def _place_sidebar(self, side: str) -> None:
        """Left or right: a column of places. Top or bottom: a row of them. The sidebar can also be dragged by its title to any side."""
        self.sidebar.set_across(side in ("top", "bottom"))
        self.addDockWidget(self._AREAS[side], self._dock)
        if side in ("left", "right"):
            self.resizeDocks([self._dock], [180], Qt.Horizontal)

    def _on_dock_moved(self, area) -> None:
        side = next((k for k, v in self._AREAS.items() if v == area), None)
        if side is None:
            return
        self.sidebar.set_across(side in ("top", "bottom"))
        if self._settings.get("sidebar_position") != side:
            self._save_setting("sidebar_position", side)

    def _place_tabs(self, where: str) -> None:
        self.tabs.setTabPosition({"top": QTabWidget.North, "bottom": QTabWidget.South, "left": QTabWidget.West, "right": QTabWidget.East}[where])


    def _choice_menu(self, parent, title, key, options, apply) -> None:
        """A submenu of exclusive choices for one setting."""
        sub = parent.addMenu(title)
        group = QActionGroup(sub)
        for label, value in options:
            a = sub.addAction(label)
            a.setCheckable(True)
            a.setChecked(self._settings[key] == value)
            group.addAction(a)

            def chosen(_=False, v=value):
                self._settings[key] = v
                theme_module.save_settings({key: v}, self._theme_file)
                apply(v)

            a.triggered.connect(chosen)

    def _sort_state(self):
        return self._settings["sort_by"], self._settings["sort_descending"]

    def _ask_pattern(self) -> bool:
        """The pattern (a regular expression) Sorting and Grouping by Pattern use: its first bracketed part decides, numbers in number order; names it does not match come after."""
        import re

        from PySide6.QtWidgets import QInputDialog

        from .filemodel import PATTERN

        text, ok = QInputDialog.getText(self, "Pattern", "A regular expression; its first (bracketed) part sorts and groups,\n"
                                        "e.g. ^(\\d{4}) the year at the start, _v(\\d+) a version, \\.(\\w+)$ the extension:",
                                        text=self._settings.get("pattern", ""))
        if not ok or not text:
            return False
        try:
            re.compile(text)
        except re.error as exc:
            self.statusBar().showMessage(f"Not a regular expression: {exc}", 5000) if self.statusBar() else None
            return False
        PATTERN[0] = text
        self._save_setting("pattern", text)
        return True

    def _set_sort(self, key: str, descending: bool, ask: bool = True) -> None:
        if key == "regex" and ask and not self._ask_pattern():
            key = self._settings["sort_by"]
        self._settings["sort_by"], self._settings["sort_descending"] = key, descending
        theme_module.save_settings({"sort_by": key, "sort_descending": descending}, self._theme_file)
        set_sort(self.model, key, descending)
        # Rebuild the menu so its ticks match.
        before = self._sort_menu.menuAction()
        new = add_sort_menu(self._view_menu, key, descending, self._set_sort)
        self._view_menu.removeAction(new.menuAction())
        self._view_menu.insertMenu(before, new)
        self._view_menu.removeAction(before)
        self._sort_menu = new
        self._sort_button.setMenu(new)

    def _each_status(self):
        """The status line of every tab that has one."""
        for view in self._each_view():
            yield view.status
        for i in range(self.tabs.count()):
            st = getattr(self.tabs.widget(i), "status", None)
            if st is not None and not isinstance(self.tabs.widget(i), FileView):
                yield st

    def _each_view(self, halves: bool = True):
        """Every tab's view, and (halves) the second view of a split tab."""
        for i in range(self.tabs.count()):
            view = self.tabs.widget(i)
            if isinstance(view, FileView):
                yield view
                if halves and getattr(view, "twin", None) is not None:
                    yield view.twin

    def _on_set_cascade_direction(self, direction: str) -> None:
        previous = self._settings["cascade_direction"]
        self._settings["cascade_direction"] = direction
        self._apply_progress()  # the theme's progress runs the cascade's way
        if self._snap_from is None:  # Snap's first half follows the cascade's way
            self._snap_step = self._first_snap()
            self._show_snap()
        theme_module.save_cascade_direction(direction, self._theme_file)
        if "ttb" in (previous, direction):
            # Switching to or from a top-to-bottom cascade swaps the underlying widget type (a row of columns vs. a column of rows), not just a property on it, so each open tab is rebuilt at its current path rather than patched in place.
            self._rebuild_all_tabs()
        else:
            for view in self._each_view():
                view.columns.setLayoutDirection(Qt.RightToLeft if direction == "rtl" else Qt.LeftToRight)

    @_own_theme
    def _rebuild_all_tabs(self) -> None:
        __import__("rill.file_view", fromlist=["x"])._DirectoryArrowDelegate.sizes_changed()  # rows measured again for the new look
        paths = [view.current_folder_path() for view in self._each_view(False)]
        titles = [self.tabs.tabText(i) for i in range(self._n_tabs())]
        current = self.tabs.currentIndex()
        self._rebuilding = True
        while self._n_tabs():
            old = self.tabs.widget(0)
            self.tabs.removeTab(0)
            if isinstance(old, FileView):
                old.stop_work()
                old.deleteLater()
        for path, title in zip(paths, titles):
            index = self._open_new_tab(path)
            self.tabs.setTabText(index, title)
        self._rebuilding = False
        if 0 <= current < self._n_tabs():
            self.tabs.setCurrentIndex(current)

    def _on_toggle_tooltips(self, checked: bool) -> None:
        self._settings["show_tooltips"] = checked
        theme_module.save_settings({"show_tooltips": checked}, self._theme_file)
        for view in self._each_view():
            view.columns.show_tooltips = checked

    def _on_toggle_status_bar(self, checked: bool) -> None:
        self._settings["show_status_bar"] = checked
        theme_module.save_settings({"show_status_bar": checked}, self._theme_file)
        for view in self._each_view():
            view.show_status_bar = checked
            view.status_label.setVisible(checked)
            view._update_status(view.current_path())

    def _theme_variant(self) -> str:
        return theme_module.THEME_VARIANT.get(theme_module.load_theme(), "Regular")

    def _label_variants(self) -> None:
        """Marks the theme's own variant (Recommended) and ticks the one in use."""
        own = self._theme_variant()
        used = self._settings.get("variant") or own
        for value, action in getattr(self, "_variant_actions", {}).items():
            action.setText(f"{value} (Recommended)" if value == own else value)
            action.setChecked(value == used)

    @_own_theme
    def _apply_trail(self) -> None:
        from .file_view import _DirectoryArrowDelegate

        _DirectoryArrowDelegate.trail = self._settings.get("trail") or theme_module.THEME_TRAIL.get(theme_module.load_theme(), "soft")

    def _set_variant(self, variant: str | None, theme: str | None = None) -> None:
        """Spacing, letters and column width together; None follows the theme."""
        self._save_setting("variant", variant)
        self._label_variants()
        name = variant or theme_module.THEME_VARIANT.get(theme or theme_module.load_theme(), "Regular")
        for key, value in theme_module.VARIANTS[name].items():
            self._save_setting(key, value)
        self._apply_app_look()
        self._apply_density()
        self._rebuild_all_tabs()

    def _set_theme(self, name: str) -> None:
        """The theme, everywhere; the pointer shows busy meanwhile."""
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._set_theme_now(name)
        finally:
            QApplication.restoreOverrideCursor()

    def _set_theme_now(self, name: str) -> None:
        __import__("rill.file_view", fromlist=["x"])._DirectoryArrowDelegate.sizes_changed()  # rows measured again for the new look
        app = QApplication.instance()
        before = self.theme.name
        theme_module.ACTIVE_WINDOW[0] = self
        theme_module.ACTIVE[0] = name
        theme_module.apply_theme(app, name, defer_sheet=True, window=self)  # this window alone; its sheet is set once, with the arrows, below
        changed = name != before
        theme_module.save_theme(name)  # the last chosen, for a new window
        self._theme_globals()
        if changed and not self._settings.get("variant"):
            self._set_variant(None, name)
        self._apply_trail()
        self._apply_name_fit(name)
        self._apply_progress()  # the new theme's own progress
        if not self._settings.get("icon_pack"):  # the new theme's own pictures
            from .iconpack import provider, resolve

            before = (provider().pack(), getattr(provider(), "_tint", None), getattr(provider(), "boost", 100))
            provider().boost = self._icon_boost(name)
            provider().set_pack(*resolve(None, name))
            if (provider().pack(), getattr(provider(), "_tint", None), provider().boost) != before:
                for win in [self]:
                    win.sidebar.reload()
                    win._rebuild_all_tabs()
        for win in all_windows():
            win._label_variants()
        self._apply_app_look()
        for win in [self]:
            win._apply_arrows()  # the theme's own chevron, unless one is chosen
            win._tint_toolbar()
            win._set_glass(name == "Glass")
            win._set_glints(name in ("Glass", "Iceberg", "Ruby"))
            win._apply_remote_mark()  # edition: remote
            win._set_wave(name == "Peacock")
        # Widgets that already exist keep the old colors unless told again;
        # repaint every one of them in every open window.
        
        for w in self.findChildren(QWidget):
            w.setPalette(QPalette())  # Back to following the window's colors
            # A widget's own style sheet keeps the colours it was given (the tabs kept the last theme's text): set it again to take the new. Only a sheet that names the palette changes with it (re-setting all of them cost seconds on every theme change).
            sheet = w.styleSheet()
            if sheet and "palette(" in sheet:
                w.setStyleSheet("")
                w.setStyleSheet(sheet)
            w.update()
        # Columns are made afresh, so every one takes the new colors; the tab bar's own sheet (its divider is the theme's) is made again, and the whole window drawn anew.
        for win in [self]:
            win._rebuild_all_tabs()
            win._tab_style = ""
            win._fit_tabs()
            win._tint_toolbar()
            for part in [win] + win.findChildren(QWidget):
                part.update()
            # Once more when the restyling has settled: The toolbar icons were at times drawn only on the next hover.
            from PySide6.QtCore import QTimer
            from PySide6.QtWidgets import QToolBar, QToolButton

            def _redraw(win=win):
                try:
                    for bar in win.findChildren(QToolBar):
                        for b in bar.findChildren(QToolButton):
                            b.repaint()
                        bar.repaint()
                except RuntimeError:
                    pass  # the window closed meanwhile

            QTimer.singleShot(80, _redraw)
            QTimer.singleShot(400, _redraw)
        self._reset_child_palettes()
        QTimer.singleShot(0, self._reset_child_palettes)

    def _reset_child_palettes(self) -> None:
        """Every part follows the window's palette again (a style sheet that was set puts back the palette a part had before it, and that was the old theme's)."""
        try:
            pal = self.theme.palette
            for w in self.findChildren(QWidget):
                # A style sheet stops the window's palette passing down: every part is given the palette itself.
                w.setPalette(pal)
            self.setPalette(pal)
            for w in self.findChildren(QWidget):
                sheet = w.styleSheet()
                if "palette(" in sheet:  # its colors are read from the palette when the sheet is set: again, now the palette is the window's
                    w.setStyleSheet("")
                    w.setPalette(pal)
                    w.setStyleSheet(sheet)
                if w.metaObject().className() == "QScrollBar":
                    w.style().unpolish(w)
                    w.style().polish(w)
                w.update()
            self._tint_toolbar()
        except RuntimeError:
            pass  # the window closed meanwhile

    def _corner_radius(self) -> int:
        """How round corners are (pixels): Settings: corner_radius, else the theme's own, else from the older corners setting."""
        value = self._settings.get("corner_radius")
        if value is not None:
            return max(0, int(value))
        theme = theme_module.load_theme()
        if theme in theme_module.THEME_CORNERS:
            return theme_module.THEME_CORNERS[theme]
        return {"round": 7, "small": 3}.get(self._settings.get("corners", "round"), 0)

    # What a theme file holds: The theme and everything that changes how it looks and sounds.
    THEME_FILE_KEYS = ("theme", "variant", "font", "font_size", "background", "foreground", "chevron_color", "chevron_open_color",
                       "chevron_by_depth", "chevron_motion", "arrow_shape", "trail", "tab_divider", "hover_effect", "icon_style",
                       "icon_pack", "icon_boost", "corner_radius", "background_strength", "background_effects", "badge_motion", "clipboard_effect",
                       "progress_style", "progress_fill", "progress_effect", "progress_number", "sound_for", "number_background", "number_on_clip", "number_place", "local_number", "number_size")

    def _save_theme_file(self) -> None:
        """Settings > Theme file > Save: The theme with one's own changes to it, in one YAML file to keep or share."""
        import yaml
        from PySide6.QtWidgets import QFileDialog

        path, _f = QFileDialog.getSaveFileName(self, "Theme file", f"{theme_module.load_theme()}.rilltheme.yaml", "Rill theme (*.yaml)")
        if not path:
            return
        data = {k: self._settings.get(k) for k in self.THEME_FILE_KEYS if self._settings.get(k) not in (None, {}, "")}
        data["theme"] = theme_module.load_theme()
        Path(path).write_text(yaml.safe_dump({"rill-theme": 1, "settings": data}, allow_unicode=True, sort_keys=False), encoding="utf-8")
        self.say_here(f"Theme saved to {Path(path).name}")

    def _load_theme_file(self) -> None:
        """Settings > Theme file > Load: Its settings taken over (only the keys a theme file may hold), then the theme shown."""
        import yaml
        from PySide6.QtWidgets import QFileDialog, QMessageBox

        path, _f = QFileDialog.getOpenFileName(self, "Theme file", "", "Rill theme (*.yaml)")
        if not path:
            return
        try:
            data = (yaml.safe_load(Path(path).read_text(encoding="utf-8")) or {}).get("settings") or {}
        except (OSError, yaml.YAMLError, AttributeError) as exc:
            QMessageBox.warning(self, "Theme file", f"Not a theme file: {exc}")
            return
        keep = {k: v for k, v in data.items() if k in self.THEME_FILE_KEYS}
        if keep.get("theme") not in theme_module.THEMES:
            keep.pop("theme", None)
        for k, v in keep.items():
            self._settings[k] = v
        theme_module.save_settings(keep, self._theme_file)
        self._set_theme_now(keep.get("theme", theme_module.load_theme()))
        self.say_here(f"Theme from {Path(path).name}")

    def _round_corners(self) -> None:
        """The window's corners (Settings: corners): round, small or square, as Windows 11 draws them (other systems keep their own)."""
        if sys.platform != "win32":
            return
        import ctypes

        r = self._corner_radius()
        pref = 1 if r == 0 else (3 if r <= 4 else 2)  # Windows draws square, small or round
        try:
            ctypes.windll.dwmapi.DwmSetWindowAttribute(int(self.winId()), 33, ctypes.byref(ctypes.c_int(pref)), 4)
        except Exception:  # noqa: BLE001 - an older Windows has no such attribute
            pass

    def showEvent(self, event) -> None:
        super().showEvent(event)
        self._round_corners()

    def _set_wave(self, on: bool) -> None:
        """Peacock: The eyes behind the window swaying in a wave (rill/peacock_wave.py); off for every other theme, and when Settings: background_effects is off."""
        on = on and bool(self._settings.get("background_effects", True))
        from .peacock_wave import PeacockWave

        if getattr(self, "_wave", None) is None:
            self._wave = PeacockWave(self)
        if on:
            from PySide6.QtCore import QTimer

            QTimer.singleShot(300, self._wave.start)  # once the theme's own background is in place
        else:
            self._wave.stop()

    def _set_glints(self, on: bool) -> None:
        on = on and bool(self._settings.get("background_effects", True))  # Settings: background_effects (on by default)
        """Glass, Iceberg and Ruby: Light catching the window's corners, glinting now and then, with a slow sheen across (drawn over everything, but never in the way of the mouse)."""
        from .glints import Glints

        if on and getattr(self, "_glints", None) is None:
            self._glints = Glints(self)
        if getattr(self, "_glints", None) is not None:
            self._glints.setVisible(on)
            if on:
                self._glints.cover()

    def _set_glass(self, on: bool) -> None:
        """Glass: The whole window slightly see-through (the desktop shows faintly behind the frosted panes); other themes are solid, unless Transparency was set by hand."""
        chosen = self._settings.get("opacity")
        self.setWindowOpacity(0.94 if on else (int(chosen) / 100 if chosen else 1.0))

    def _active_view(self) -> FileView | None:
        view = self.tabs.currentWidget()
        if not isinstance(view, FileView):
            return None
        twin = getattr(view, "twin", None)
        if twin is not None:
            focus = QApplication.focusWidget()
            if focus is not None and twin.isAncestorOf(focus):
                self._active_half = twin
            elif focus is not None and view.isAncestorOf(focus):
                self._active_half = view
            if getattr(self, "_active_half", None) is twin:
                return twin
        return view

    def _active_view_do(self, method: str) -> None:
        view = self._active_view()
        if view is not None:
            getattr(view, method)()
            return
        # edition: remote
        # Back, Forward and Up (and their keys) also work in a remote tab, which has its own names for them.
        names = {"go_back": "go_back", "go_forward": "go_forward", "navigate_up": "go_up"}
        call = getattr(self.tabs.currentWidget(), names.get(method, ""), None)
        if call is not None:
            call()
        # edition: end

    def _own_tab_buttons(self, index: int) -> None:
        """Move out and Close on a tab, as on a section of Place: Small icons from the window's set, hidden until the pointer is over the tab (Settings: tab_buttons_shown, hover or always)."""
        from PySide6.QtCore import QSize
        from PySide6.QtWidgets import QHBoxLayout, QToolButton

        from . import icons

        page = self.tabs.widget(index)
        holder = QWidget(self.tabs.tabBar())  # parented before it is ever shown: never a window of its own
        holder.hide()
        holder.setObjectName("tabOwnButtons")
        row = QHBoxLayout(holder)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        ink = getattr(self, "_toolbar_ink", None) or icons.ink_for(self.palette())
        for name, tip, act in (("detach", "Move out (a window of its own)", lambda: self._detach(self.tabs.indexOf(page))),
                               ("close", "Close tab", lambda: self._close_tab(self.tabs.indexOf(page)))):
            b = QToolButton()
            b.setAutoRaise(True)
            b.setFixedSize(18, 18)
            b.setIconSize(QSize(12, 12))
            b.setIcon(icons.icon(name, ink))
            from .i18n import t as _t

            b.setToolTip(_t(tip))
            b.clicked.connect(act)
            row.addWidget(b)
        self.tabs.tabBar().setTabButton(index, QTabBar.RightSide, holder)
        # After attaching (setTabButton shows the widget): hidden until the pointer is over the tab, unless always shown.
        holder.setVisible(self._settings.get("tab_buttons_shown", "hover") == "always")

    def _show_tab_buttons(self, hovered: int) -> None:
        if self._settings.get("tab_buttons_shown", "hover") == "always":
            return
        bar = self.tabs.tabBar()
        for k in range(self._n_tabs()):
            holder = bar.tabButton(k, QTabBar.RightSide)
            if holder is not None and holder.objectName() == "tabOwnButtons":
                holder.setVisible(k == hovered)


    def _open_file(self, path: str) -> None:
        """A file opened: a shortcut opens where it points in a new tab, an archive opens as a folder in a new tab (unpacked in a temporary place), each unless Behavior says otherwise; any other file in its program."""
        from . import shell_ops as ops

        p = Path(path)
        if self._settings.get("shortcut_opens_target", True) and (p.is_symlink() or p.suffix.lower() == ".lnk"):
            target = ops.shortcut_target(path)
            if target and Path(target).exists():
                # Where it points now: if the target moved and the shortcut was fixed, the new place is followed.
                self._open_new_tab(target if Path(target).is_dir() else str(Path(target).parent), rooted=True)
                return
        if self._settings.get("archive_opens_as_folder", True) and self._settings.get("archive_browse", True) and ops.is_archive(path):
            size = p.stat().st_size
            if size > float(self._settings.get("archive_ask_mb", 20)) * 1024 * 1024:  # larger archives are asked about before unpacking
                from PySide6.QtWidgets import QMessageBox

                from .i18n import t as _t

                if QMessageBox.question(self, _t("Open archive"), _t("{name} is large ({size}). Unpack it to browse").replace("{name}", p.name).replace(
                        "{size}", f"{size // (1024 * 1024)} MB")) != QMessageBox.Yes:
                    return
            try:
                folder = ops.browse_archive(path)
            except Exception as exc:  # noqa: BLE001 - a broken archive: its own program may still open it
                self._active_view().say(f"Open {p.name} failed: {exc}")
                _open_in_default_viewer(p)
                return
            self._open_new_tab(str(folder), rooted=True)
            return
        _open_in_default_viewer(p)

    def _new_tab_place(self) -> str:
        """Where a new tab opens (Settings > Behavior: new_tab_opens): the folder of the tab in use (as Dolphin and GNOME Files do; the default), Home (as Explorer does), the disk drives (Explorer's This PC), or a folder one chose."""
        how = self._settings.get("new_tab_opens", "same")
        if how == "home":
            return QDir.homePath()
        if how == "drives":
            return QDir.rootPath() if not sys.platform.startswith("win") else (QDir.drives()[0].absoluteFilePath() if QDir.drives() else QDir.homePath())
        if how == "folder" and self._settings.get("new_tab_folder") and Path(self._settings["new_tab_folder"]).is_dir():
            return self._settings["new_tab_folder"]
        view = self._active_view()
        return (view.current_folder_path() if view else None) or self._active_folder or QDir.homePath()

    def _open_new_tab(self, path: str, rooted: bool = False, root: str | None = None) -> int:
        """A tab at `path`; `rooted`: Opened from elsewhere (a place, another program, another window), so `path` is the cascade's first column."""
        view = self._make_view(path)
        index = self.tabs.insertTab(self._n_tabs(), view, shown_label(place_name(path if Path(path).is_dir() else str(Path(path).parent))))
        self._own_tab_buttons(index)
        self.tabs.setCurrentIndex(index)
        if root and Path(path).exists():
            view._place_root = root  # a tab moved here keeps its first column
            view.navigate(path)
        elif rooted and Path(path).exists():
            view.open_place(path)
        return index

    def _split_tab(self) -> None:
        """The tab in two: A second whole view of the same folder, beside (or, per Settings, under) the first; again to close it."""
        host = self.tabs.currentWidget()
        if not isinstance(host, FileView):
            return
        if getattr(host, "twin", None) is not None:
            self._close_split()
            return
        twin = self._make_view(host.current_folder_path())
        across = self._settings.get("split_orientation", "side by side") != "one over the other"
        host.split_with(twin, Qt.Horizontal if across else Qt.Vertical)
        twin.columns.setFocus()
        self._active_half = twin

    def _close_split(self) -> None:
        host = self.tabs.currentWidget()
        if isinstance(host, FileView) and getattr(host, "twin", None) is not None:
            host.unsplit()
            self._active_half = host
            host.columns.setFocus()

    def _make_view(self, path: str) -> FileView:
        view = FileView(
            self.model,
            path,
            clipboard=self.clipboard,
            history=self.history,
            cascade_direction=self._settings["cascade_direction"],
            show_tooltips=self._settings["show_tooltips"],
            show_status_bar=self._settings["show_status_bar"],
            column_width=int(__import__("rill.settings30", fromlist=["x"]).value(self._settings, "column_width_px", theme_module.load_theme())),
            name_fit=__import__("rill.settings30", fromlist=["x"]).value(self._settings, "name_fit", theme_module.load_theme()),
            name_widen_max=int(self._settings.get("name_widen_max", 400)),
            scrollbar_position=self._settings["scrollbar_position"],
            band_lines=self._settings["band_lines"],
            icon_size=self._settings["icon_size"],
        )
        view.setting = lambda key, default=None: self._settings.get(key, default)
        view.place_status(self._settings["status_position"])
        view.save_setting = self._save_setting
        self._apply_look(view)
        view.sort_state, view.sort_chosen = self._sort_state, self._set_sort
        self.setup_status(view.status)
        from . import icons as _icons

        _ink = _icons.ink_for(self.palette())
        _theme = theme_module.load_theme()
        _look, _accent = _icons.LOOKS.get(_theme, "plain"), _icons.ACCENTS.get(_theme)
        view.address_bar.set_icons(lambda n: _icons.icon(n, _ink, _accent, look=_look))
        view.address_bar.set_look(_theme, self.theme.palette)
        self._paint_private(view)
        view.address_bar.overflow = self._settings.get("address_overflow", "scroll")
        view.path_changed.connect(lambda p, v=view: self._on_tab_path_changed(v, p))
        view.history_changed.connect(lambda v=view: self._remember_recent(v))
        view.history_changed.connect(self._update_nav_actions)
        view.open_file_requested.connect(self._open_file)
        view.bookmark_requested.connect(self.sidebar.add_bookmark)
        view.unbookmark_requested.connect(lambda p: self.sidebar.remove_bookmark(QDir.toNativeSeparators(p)))
        view.open_new_tab_requested.connect(lambda p: self._open_new_tab(p, rooted=True))
        self._wear_theme(view)
        return view

    def _wear_theme(self, part) -> None:
        """A part made now wears the window's palette, and a sheet of its own that reads colors from the palette is set again after it."""
        pal = self.theme.palette
        if pal is None:
            return
        for w in [part] + part.findChildren(QWidget):
            w.setPalette(pal)
        bar = getattr(part, "address_bar", None)
        if bar is not None:
            bar.set_look(self.theme.name, pal)
        for w in [part] + part.findChildren(QWidget):
            sheet = w.styleSheet()
            if "palette(" in sheet:
                w.setProperty("rill_reapply", True)
                try:
                    w.setStyleSheet("")
                    w.setPalette(pal)
                    w.setStyleSheet(sheet)
                finally:
                    w.setProperty("rill_reapply", False)

    def setup_status(self, status) -> None:
        """A status line as the window wants it (mode, the shared clipboard button, the theme's icons and backing, buttons, hidden or not): for the line of every tab."""
        from . import icons as _icons

        status.set_mode(self._settings.get("status_shown", "always"))
        status.clip_btn.hide()
        status.detach_btn.hide()
        status.clip_btn = self._clip_button  # copies shimmer there, menus open there
        # The theme's icons from the start (Peacock: the nest for the clipboard).
        _ink = _icons.ink_for(self.palette())
        _theme = theme_module.load_theme()
        _look, _accent = _icons.LOOKS.get(_theme, "plain"), _icons.ACCENTS.get(_theme)
        status.set_icons(lambda n: _icons.icon(n, _ink, _accent, look=_look))
        status.setStyleSheet(theme_module.backing_css(_theme))
        status.private = getattr(self, "private", False)
        if not self._settings.get("show_status_line", True):
            status.hide_line()
        status.button_style = self._settings.get("button_style", "icon")
        status.button_colors = self._settings.get("button_colors", "colorful")

    def _open_place(self, path: str) -> None:
        """A place from Place: Opened as the first column of the cascade."""
        view = self._active_view()
        if view is not None and Path(path).exists():
            view.open_place(path)
        else:
            self._navigate_active_tab(path)

    def _navigate_active_tab(self, path: str) -> None:
        view = self._active_view()
        if view is not None:
            view.navigate(path)
        else:
            self._open_new_tab(path)

    def _bookmark_active_tab(self) -> None:
        view = self._active_view()
        if view is not None:
            self.sidebar.add_bookmark(view.current_folder_path())

    def _on_toggle_hidden(self, checked: bool) -> None:
        set_show_hidden(self.model, checked)
        theme_module.save_show_hidden(checked, self._theme_file)

    def _close_tab(self, index: int, remember: bool = True) -> None:
        # Closing the last tab closes the window, as in a web browser, rather than quietly replacing it with a fresh home-folder tab.
        if self.tabs.widget(index) is self._plus_page:
            return
        if self._settings.get("sounds"):
            from . import sounds

            sounds.play("close")
        if self._n_tabs() <= 1:
            self.close()
            return
        view = self.tabs.widget(index)
        if remember and isinstance(view, FileView):
            (self._private_closed_tabs if self.private else _closed_tabs).append(view.current_folder_path())
        # A tab closed while it copies or moves: the tab goes, its copies go on in a window of their own (the view kept, hidden, until they end and that window is closed).
        keep_going = isinstance(view, FileView) and not self.private and view.busy()
        if isinstance(view, FileView) and not keep_going:
            view.stop_work()
        # edition: remote
        from .remote import window as remote_window

        remote_window.close_tab(view)
        # edition: end
        # The tab beside it comes to the front first: Were the "+" tab to become current, even for a moment, it would open a new tab (the rightmost tab then seemed never to close).
        self._rebuilding = True
        try:
            if self.tabs.currentIndex() == index:
                self.tabs.setCurrentIndex(index - 1 if index > 0 else index + 1)
            self.tabs.removeTab(index)
        finally:
            self._rebuilding = False
        self._fit_tabs()
        if view is not None and keep_going:
            self._finish_apart(view)
        elif view is not None:
            view.deleteLater()

    def _watch_closing(self, busy: list) -> None:
        """The hidden window closes for good when its copies have ended and their windows are closed."""
        from PySide6.QtCore import QTimer

        def check():
            if all(not v.busy() and getattr(v.status, "_window", None) is None for v in busy):
                timer.stop()
                self._close_confirmed = True
                self.close()

        timer = QTimer(self)
        timer.timeout.connect(check)
        timer.start(500)

    def _finish_apart(self, view) -> None:
        """A view whose copies or moves still run, out of sight: its status line in a window of its own (always with a title bar), and the view itself deleted only when nothing runs and that window has been closed."""
        from PySide6.QtCore import QTimer

        view.setParent(self)
        view.hide()
        status = view.status
        if getattr(status, "_window", None) is None:
            status.toggle_detached(headless=False)
        if status._window is not None:
            status._window.setWindowTitle(__import__("rill.i18n", fromlist=["t"]).t("Copying and moving"))
        apart = self.__dict__.setdefault("_apart", [])
        apart.append(view)

        def check():
            for v in list(apart):
                if not v.busy() and getattr(v.status, "_window", None) is None:
                    apart.remove(v)
                    v.stop_work()
                    v.deleteLater()
            if not apart:
                timer.stop()
                if getattr(self, "_close_when_apart_done", False):
                    self._close_confirmed = True
                    self.close()

        timer = QTimer(self)
        timer.timeout.connect(check)
        timer.start(500)

    def _section_out(self, sec) -> None:
        """A section of Place moved out: By default a panel inside this window (dragged by its title bar, kept within the window, its close putting it back into Place); Settings: section_out pane makes it a pane of its own instead (docked, stacked or floating)."""
        if self._settings.get("section_out", "panel") == "panel":
            self._section_panel(sec)
            return
        dock = QDockWidget(sec.name, self)
        dock.setObjectName("section-" + sec.name)
        dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable)
        dock.setWidget(sec)
        self.addDockWidget(Qt.LeftDockWidgetArea, dock)
        self.tabifyDockWidget(self._dock, dock)
        dock.show()
        dock.raise_()
        # Closing its pane puts the section back into Place.
        dock.visibilityChanged.connect(lambda on, d=dock, s=sec: (not on and not d.isVisible() and s.parentWidget() is d and self.sidebar.take_back(s)))

    def _section_panel(self, sec) -> None:
        from PySide6.QtCore import QPoint
        from PySide6.QtWidgets import (
            QFrame,
            QHBoxLayout,
            QLabel,
            QSizeGrip,
            QToolButton,
            QVBoxLayout,
        )

        from .i18n import t as _t

        win = self

        class _Panel(QFrame):
            def __init__(self):
                super().__init__(win)
                self.setObjectName("sectionPanel")
                self.setStyleSheet("#sectionPanel { background: palette(window); border: 1px solid palette(mid); border-radius: 8px; }")
                lay = QVBoxLayout(self)
                lay.setContentsMargins(6, 4, 6, 6)
                head = QHBoxLayout()
                self.title = QLabel(_t(sec.name))
                self.title.setStyleSheet("font-weight: 600;")
                self.title.setCursor(Qt.SizeAllCursor)
                head.addWidget(self.title, 1)
                back = QToolButton()
                back.setAutoRaise(True)
                back.setText("✕")
                back.setToolTip(_t("Close (back into the pane)"))
                back.clicked.connect(self.close_back)
                head.addWidget(back)
                lay.addLayout(head)
                lay.addWidget(sec, 1)
                sec.title.hide()  # the panel's title names it already (it showed twice)
                grip = QHBoxLayout()
                grip.addStretch(1)
                grip.addWidget(QSizeGrip(self))
                lay.addLayout(grip)
                self._from = None
                self.title.installEventFilter(self)

            def eventFilter(self, obj, e):
                if e.type() == QEvent.MouseButtonPress:
                    self._from = e.globalPosition().toPoint() - self.pos()
                elif e.type() == QEvent.MouseMove and self._from is not None:
                    want = e.globalPosition().toPoint() - self._from
                    # Kept within the window.
                    x = max(0, min(win.width() - self.width(), want.x()))
                    y = max(0, min(win.height() - self.height(), want.y()))
                    self.move(QPoint(x, y))
                elif e.type() == QEvent.MouseButtonRelease:
                    self._from = None
                    # Let go over the pane: the section goes back into it (as the close button does).
                    pane = win.sidebar
                    if pane.isVisible() and pane.rect().contains(pane.mapFromGlobal(e.globalPosition().toPoint())):
                        self.close_back(e.globalPosition().toPoint())  # where it was let go among the sections
                return False

            def close_back(self, at=None):
                sec.title.show()  # back in the pane, its own heading again
                win.sidebar.take_back(sec, at)
                self.hide()
                self.deleteLater()  # not detached first: a detached widget is a stray window until deleted

        panel = _Panel()
        panel.resize(260, 300)
        panel.move(max(0, self.width() // 2 - 130), 90)
        panel.show()
        panel.raise_()
        sec.show()

    def _show_terminal(self, on: bool) -> None:
        """A terminal pane at the bottom, opened in the folder shown; it can be moved to any side, stacked as a tab with other panes, or float."""
        dock = getattr(self, "_terminal_dock", None)
        if on and dock is None:
            from .terminal import TerminalPane

            view = self._active_view()
            folder = view.current_folder_path() if view else QDir.homePath()
            dock = QDockWidget("Terminal", self)
            dock.setObjectName("terminal")
            dock.setFeatures(QDockWidget.DockWidgetMovable | QDockWidget.DockWidgetFloatable | QDockWidget.DockWidgetClosable)
            self._terminal = TerminalPane(folder)
            dock.setWidget(self._terminal)
            self.addDockWidget(Qt.BottomDockWidgetArea, dock)
            dock.visibilityChanged.connect(lambda shown: (not shown and not self._closing and self.isVisible()
                                                         and not dock.isVisible() and self._terminal_action.setChecked(False)))
            self._terminal_dock = dock
        if dock is not None:
            dock.setVisible(on)
            if on:
                self._terminal.view.setFocus()

    def open_terminal_at(self, folder: str) -> None:
        """The terminal pane, shown and taken to the folder."""
        self._terminal_action.setChecked(True)
        if getattr(self, "_terminal", None) is not None:
            self._terminal.go_to(folder)

    def _pin_current(self) -> None:
        view = self._active_view()
        if view is not None:
            self.sidebar.add_bookmark(view.current_folder_path())

    def _remember_recent(self, view: FileView) -> None:
        self.sidebar.add_recent(view.current_folder_path())

    def _search_follows(self, path: str) -> None:
        pop = getattr(self, "_search_popup", None)
        if pop is not None and pop.permanent and pop.isVisible():
            pop.set_folder(path)
            self._search(self._query)

    def _on_tab_path_changed(self, view: FileView, path: str) -> None:
        if view is self._active_view():
            self._search_follows(path if not Path(path).is_file() else str(Path(path).parent))
        index = self.tabs.indexOf(view)
        if index >= 0:
            # A tab is named after its folder, even while a file is chosen.
            folder = path if not Path(path).is_file() else str(Path(path).parent)
            self.tabs.setTabText(index, shown_label(place_name(folder)))
            self.tabs.setTabToolTip(index, QDir.toNativeSeparators(folder))

    def _on_current_tab_changed(self, index: int) -> None:
        if self.tabs.widget(index) is self._plus_page and self._n_tabs() > 0 and not getattr(self, "_rebuilding", False):
            prev = self._active_folder or QDir.homePath()
            self._open_new_tab(prev)
            return
        view = self.tabs.widget(index)
        if isinstance(view, FileView):
            self._active_folder = view.current_folder_path()
        self._update_nav_actions()

    def _update_nav_actions(self) -> None:
        view = self._active_view()
        self.back_action.setEnabled(view is not None and view.can_go_back())
        self.forward_action.setEnabled(view is not None and view.can_go_forward())
        # Down, as Forward: only when there is a folder Up left to go back into.
        if getattr(self, "down_action", None) is not None:
            self.down_action.setEnabled(view is not None and view.can_go_down())


class _ButtonWords(__import__("PySide6.QtCore", fromlist=["QTranslator"]).QTranslator):
    """Qt's own button words as Rill says them: Alright, never OK (every message box and button box, without changing each one)."""

    WORDS = {"OK": "Alright", "&OK": "&Alright"}

    def translate(self, context, source, disambiguation=None, n=-1):
        return self.WORDS.get(source)  # None: not ours, Qt keeps its own word


def install_button_words(app) -> None:
    app._button_words = _ButtonWords(app)  # kept alive with the app
    app.installTranslator(app._button_words)


def _log_errors() -> None:
    """Faults nobody sees (a built exe has no console) go to rill-errors.log beside the settings file, so a command that "does nothing" can be traced."""
    import traceback

    def hook(kind, value, tb):
        try:
            log = theme_module.theme_path().parent / "rill-errors.log"
            with open(log, "a", encoding="utf-8") as f:
                f.write("".join(traceback.format_exception(kind, value, tb)) + "\n")
        except Exception:  # noqa: BLE001 - nowhere to write
            pass
        sys.__excepthook__(kind, value, tb)

    sys.excepthook = hook


def _self_test(app, out: str) -> int:
    """`--self-test <file>`: the built program checks its own closing (tab, panel, window) off screen and writes what failed; for the exe, which the tests do not reach."""
    import traceback

    lines, failed = [], 0

    def check(name, fn):
        nonlocal failed
        try:
            ok = fn()
            lines.append(f"{'ok' if ok else 'FAILED'}: {name}")
            failed += 0 if ok else 1
        except Exception:  # noqa: BLE001 - reported
            failed += 1
            lines.append(f"FAILED: {name}\n{traceback.format_exc()}")

    def pump(n=20):
        for _ in range(n):
            app.processEvents()

    w = MainWindow(os.path.expanduser("~"))
    _open_windows.append(w)
    w.show()
    pump()
    w._open_new_tab(os.path.expanduser("~"))
    pump()
    check("tab closes (Ctrl+W path)", lambda: (w._close_tab(w.tabs.currentIndex()), pump(), w._n_tabs() == 1)[-1])
    sec = w.sidebar.sections()[0]

    def panel():
        w.sidebar.move_out.emit(sec)
        pump()
        panels = [x for x in w.findChildren(QWidget) if type(x).__name__ == "_Panel" and x.isVisible()]
        if not panels:
            return False
        panels[0].close_back()
        pump()
        return sec.parentWidget() is not None and not any(x.isVisible() for x in w.findChildren(QWidget) if type(x).__name__ == "_Panel")

    check("panel closes back into the pane", panel)
    check("sounds play without fault", lambda: (__import__("rill.sounds", fromlist=["x"])._play("close", "Ping"), True)[-1])
    import shiboken6

    check("window closes", lambda: (w.close(), pump(), not shiboken6.isValid(w) or not w.isVisible())[-1])
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8")
    return 1 if failed else 0


def main(argv: list[str] | None = None) -> None:
    if sys.platform.startswith("win"):
        # Without this, Qt's native Windows style always renders light regardless of the OS's own dark-mode setting, so "(System)" theme silently meant "Basic Light" on a dark-mode Windows machine. Must be set before QApplication is constructed to take effect.
        os.environ.setdefault("QT_QPA_PLATFORM", "windows:darkmode=2")
        # Windows groups a taskbar icon by this ID rather than by the actual .exe; left unset, a python.exe-launched GUI shows Python's own generic icon on the taskbar instead of rill's.
        import ctypes

        try:
            # The exe too: the taskbar then takes the window's own icon, not one Windows cached for an older exe at the same path (a rebuilt exe showed a blank icon).
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("anubhab001.rill")
        except Exception:
            pass

    argv = sys.argv if argv is None else [sys.argv[0], *argv]
    if "--elevated" in argv[1:]:  # the helper that runs one operation with rights (rill/elevate.py): no window
        from . import elevate

        sys.exit(elevate.main(argv[argv.index("--elevated") + 1:]))
    if "--version" in argv[1:]:
        from . import __version__

        print(f"Rill {__version__}")
        return
    app = QApplication(argv)
    _log_errors()
    if "--self-test" in argv:
        from PySide6.QtCore import QStandardPaths

        QStandardPaths.setTestModeEnabled(True)  # its own settings: one's own session and choices untouched
        app.setApplicationName("rill")
        sys.exit(_self_test(app, argv[argv.index("--self-test") + 1]))
    _SYSTEM_FONT.append(app.font())
    install_button_words(app)
    # QStandardPaths.AppConfigLocation (where theme.yaml/bookmarks.yaml live) is derived from this; left unset, it defaults to the executable's own name, so the settings file would land somewhere different depending on whether this runs from source (python) or as the frozen binary (rill-windows) -- never finding the same file twice.
    app.setApplicationName("rill")
    theme_module.carry_over_old_settings()
    start_path = next((a for a in app.arguments()[1:] if not a.startswith("-")), None)
    app.setWindowIcon(_logo())
    theme_module.apply_theme(app, theme_module.load_theme())
    settings = theme_module.load_settings()
    if settings.get("language", "en-US") != "en-US":
        from . import i18n

        i18n.install(app, settings["language"], theme_module.theme_path().parent)
    session = settings.get("session") or {}
    tabs = [t for t in session.get("tabs", []) if t and os.path.isdir(t)] if settings.get("at_start", "last") == "last" else []
    # A path from another program (Explorer's Open with, a shortcut, the command line) opens as the cascade's first column.
    window = MainWindow(start_path or (tabs[0] if tabs else None), rooted=bool(start_path))
    if not start_path and len(tabs) > 1:
        for path in tabs[1:]:
            window._open_new_tab(path)
        window.tabs.setCurrentIndex(min(int(session.get("active", 0)), len(tabs) - 1))
    _open_windows.append(window)
    # Windows closed in earlier runs, for Reopening closed window (Ctrl+Alt+T).
    _closed_windows[:0] = [w for w in (settings.get("closed_windows") or []) if isinstance(w, list) and any(os.path.isdir(t) for t in w)]
    window.show()
    if not settings.get("welcome_seen") and not settings.get("session"):  # a first start: no session was ever kept
        from PySide6.QtCore import QTimer

        QTimer.singleShot(400, lambda: window._show_welcome(first=True))
    if theme_module.load_theme() == "Glass":
        window._set_glass(True)
    window._set_glints(theme_module.load_theme() in ("Glass", "Iceberg", "Ruby"))  # their light at the corners from the start
    window._set_wave(theme_module.load_theme() == "Peacock")
    code = app.exec()
    shut_down(app)
    sys.exit(code)


def shut_down(app) -> None:
    """The application ended in order, before Python's own shutdown: windows closed, pending deletions done, then the application object itself deleted. Left to Python, objects went in any order, and on Windows the clipboard (flushed to the system as the application goes) could find what it held already gone: a crash on quitting after a copy."""
    from PySide6.QtCore import QCoreApplication, QEvent

    for w in app.topLevelWidgets():
        w.close()
    for _ in range(3):
        app.processEvents()
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    # Off screen (the tests), Qt's own clipboard kept what Rill had copied past Python's shutdown and crashed on it; emptied here when running off screen (on a real screen the system holds the copy, and a copy should outlive Rill there).
    if app.platformName() == "offscreen":
        app.clipboard().clear()
        app.processEvents()


if __name__ == "__main__":
    main()
