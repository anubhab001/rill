"""What a main window does for remote locations: the connection window, a remote tab, and letting go of the connections when tabs or the window close."""

from __future__ import annotations

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QPainter
from PySide6.QtWidgets import QWidget

from ..names import shown_label
from . import address, marks
from .dialog import RemoteDialog
from .view import RemoteView


def opens_in(win) -> str:
    """Where a remote location opens: "tab" or "window" (Settings > Layout > Remote)."""
    return "window" if win._settings.get("remote_open_in") == "window" else "tab"


def open_dialog(win) -> RemoteDialog:
    dlg = RemoteDialog(parent=win, other=("tab" if opens_in(win) == "window" else "window"))
    dlg.connect_requested.connect(lambda loc: open_here(win, loc))
    dlg.connect_other_requested.connect(lambda loc: open_tab(win, loc) if opens_in(win) == "window" else open_window(win, loc))
    dlg.show()
    return dlg


def open_here(win, where):
    return open_window(win, where) if opens_in(win) == "window" else open_tab(win, where)


def open_window(win, where):
    """A window of its own for a location: it carries the remote marks (title, icon, band) and holds remote tabs; the usual window stays beside it."""
    loc = where if isinstance(where, address.Location) else address.parse(where)
    if loc is None:
        win.say_here("Not an address")
        return None
    new = win._open_new_window(private=win.private)
    new._remote_window = True
    view = open_tab(new, loc)
    if new._n_tabs() > 1:
        new._close_tab(0, remember=False)  # the folder tab it started with: only the remote one stays
    skin(new)
    retitle_window(new)
    return view


def view_icon(view):
    return marks.icon(num=view.number, arrow=view.transfer_dir, phase=view.phase)


def refresh_icons(win) -> None:
    """The tab icons (and a remote window's own icon) again: the number, and the arrow while a transfer runs."""
    for v in remote_views(win):
        i = win.tabs.indexOf(v)
        if i >= 0:
            win.tabs.setTabIcon(i, view_icon(v))
    if getattr(win, "_remote_window", False):
        views = remote_views(win)
        here = win.tabs.currentWidget()
        v = here if isinstance(here, RemoteView) else (views[0] if views else None)
        if v is not None:
            win.setWindowIcon(marks.icon(size=64, num=v.number, arrow=v.transfer_dir, phase=v.phase))


def skin(win) -> None:
    """A remote window's marks: the teal band under the title, the icon of the clipboard with the server's number."""
    refresh_icons(win)
    win._extra_css = f"QToolBar {{ border-top: 4px solid {marks.BAND.name()}; }}"
    win._set_window_sheet()


def other_folder(win) -> str | None:
    view = win._active_view()
    return view.current_folder_path() if view is not None else None


def open_tab(win, where) -> RemoteView | None:
    """A tab for a location or an address (`sftp://user@host/folder`)."""
    loc = where if isinstance(where, address.Location) else address.parse(where)
    if loc is None:
        win.say_here("Not an address")
        return None
    # The same place already shown: that tab comes forward
    view = RemoteView(loc)
    from ..statusbar import StatusArea

    status = StatusArea()
    view.attach_status(status)  # parented first: set up as a parentless widget it would show as a small window of its own
    win.setup_status(status)
    view.other_folder = lambda: other_folder(win)
    view.setting = lambda key, default=None: win._settings.get(key, default)
    view.number = marks.identity(loc, view.setting)
    marks.KIND[0] = marks.kind_for(view.setting, getattr(getattr(win, "theme", None), "name", "Basic Light"))
    index = win.tabs.insertTab(win._n_tabs(), view, view_icon(view), shown_label(marks.labelled(view.title(), view.setting, num=view.number)))
    win._own_tab_buttons(index)
    win.tabs.setCurrentIndex(index)
    win.tabs.setTabToolTip(index, address.make(loc, loc.folder))
    sync_button(win)

    def retitle(text: str) -> None:
        i = win.tabs.indexOf(view)
        if i >= 0:
            win.tabs.setTabText(i, shown_label(marks.labelled(text, view.setting, num=view.number)))
            win.tabs.setTabToolTip(i, view.current_folder_path())

    view.title_changed.connect(retitle)
    view.mark_changed.connect(lambda: refresh_icons(win))
    if not getattr(win, "_remote_title_hooked", False):
        win._remote_title_hooked = True
        win.tabs.currentChanged.connect(lambda _i: (retitle_window(win), refresh_icons(win)))
    retitle_window(win)
    return view


BASE_TITLE = "Rill - Cascaded File Viewer"


def retitle_window(win) -> None:
    """The title carries the remote mark while a remote tab is in front (the window's other marks stay)."""
    here = win.tabs.currentWidget()
    base = BASE_TITLE
    base = win._private_label(BASE_TITLE, "title")  # A private window shows its own mark too: both show
    front = here if isinstance(here, RemoteView) else ((remote_views(win) or [None])[0] if getattr(win, "_remote_window", False) else None)
    if front is not None:
        base = marks.labelled(base, lambda k, d=None: win._settings.get(k, d), "title", num=front.number)
    win.setWindowTitle(base)


class _NumberLayer(QWidget):
    """The server number written on the clipboard mark of the toolbar, above the arrow that shows a transfer (text only, the mark and the arrow are other layers)."""

    def __init__(self, parent) -> None:
        super().__init__(parent)
        self.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.text = ""
        self.factor = 1.0

    def paintEvent(self, _e) -> None:  # noqa: N802 - Qt override
        if not self.text:
            return
        p = QPainter(self)
        p.setRenderHint(QPainter.TextAntialiasing)
        f = p.font()
        f.setBold(True)
        f.setPixelSize(max(7, int(self.height() * 0.5 * self.factor)))
        p.setFont(f)
        p.setPen(self.palette().text().color())
        p.drawText(QRectF(self.rect()).adjusted(0, -1, 0, 0), Qt.AlignTop | Qt.AlignHCenter, self.text)
        p.end()


def sync_button(win) -> None:
    """The server number of the tab shown, as Settings and the theme say: written on the clipboard mark of the toolbar (the local place shows 0 or nothing),
    or in a button of its own beside the mark (a tooltip with the server's name, host and user)."""
    from PySide6.QtCore import QSize
    from PySide6.QtWidgets import QToolButton

    from ..i18n import t, tid

    toolbar = getattr(win, "_toolbar", None)
    clip_btn = getattr(win, "_clip_button", None)
    if toolbar is None or clip_btn is None:
        return
    btn = getattr(win, "_server_button", None)
    if btn is None:
        btn = QToolButton(win)
        btn.setAutoRaise(True)
        btn.setObjectName("serverNumber")
        btn.clicked.connect(win._remote_dialog)
        acts = toolbar.actions()
        clip = next((a for a in acts if toolbar.widgetForAction(a) is clip_btn), None)
        before = acts[acts.index(clip) + 1] if clip is not None and acts.index(clip) + 1 < len(acts) else None
        win._server_action = toolbar.insertWidget(before, btn) if before is not None else toolbar.addWidget(btn)
        win._server_button = btn
        win._clip_tip_base = clip_btn.toolTip()
        win.tabs.currentChanged.connect(lambda _i: sync_button(win))
    layer = getattr(win, "_number_layer", None)
    if layer is None:
        layer = win._number_layer = _NumberLayer(clip_btn)
    look = marks.look_for(win)
    view = win.tabs.currentWidget()
    is_remote = isinstance(view, RemoteView)
    source = str(getattr(getattr(win, "clipboard", None), "source", "") or "") if win._settings.get("clipboard_source", True) else ""
    text = str(view.number) if is_remote else (source or ("0" if look["local"] == "zero" else ""))
    tip = ""
    if is_remote:
        loc = view.loc
        tip = tid("remote_server_tip", name=loc.name or loc.host, host=loc.host, user=loc.user or "-")
        if win._settings.get("show_key_exchange", True) and view.kex_line():
            tip += "\n" + view.kex_line()
        if view.pq_note():
            tip += "\n" + t(view.pq_note())
    on_mark = look["on_clip"] and look["place"] == "above" and bool(text)
    layer.text = text if on_mark else ""
    layer.factor = look["size"]
    layer.setGeometry(clip_btn.rect())
    layer.setVisible(on_mark)
    layer.raise_()
    layer.update()
    clip_btn.setToolTip(win._clip_tip_base + ("\n" + tip if tip and on_mark else ""))
    beside = is_remote and look["on_clip"] and look["place"] == "beside"
    win._server_action.setVisible(beside)
    if beside:
        size = toolbar.iconSize().height() or 20
        btn.setIcon(marks.icon(size=size, num=view.number))
        btn.setIconSize(QSize(int(size * (1 + 0.55 * len(str(view.number)))), size))
        btn.setToolTip(tip)
        btn.setProperty("number", view.number)


def apply_marks(win) -> None:
    """Every remote tab and the title again, after a mark setting changed."""
    marks.KIND[0] = marks.kind_for(lambda k, d=None: win._settings.get(k, d), getattr(getattr(win, "theme", None), "name", "Basic Light"))
    for v in remote_views(win):
        v.number = marks.identity(v.loc, v.setting)
        i = win.tabs.indexOf(v)
        win.tabs.setTabText(i, shown_label(marks.labelled(v.title(), v.setting, num=v.number)))
    refresh_icons(win)
    retitle_window(win)
    sync_button(win)


def remote_views(win) -> list[RemoteView]:
    return [w for w in (win.tabs.widget(i) for i in range(win.tabs.count())) if isinstance(w, RemoteView)]


def close_tab(view) -> None:
    if isinstance(view, RemoteView):
        view.close_remote()


def close_all(win) -> None:
    for v in remote_views(win):
        v.close_remote()
