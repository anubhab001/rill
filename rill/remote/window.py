"""What a main window does for remote locations: the connection window, a remote tab, and letting go of the connections when tabs or the window close."""

from __future__ import annotations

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
    new = win._open_new_window()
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
    win.setStyleSheet(win.styleSheet() + f"QToolBar {{ border-top: 4px solid {marks.BAND.name()}; }}")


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
    win.setup_status(status)
    view.attach_status(status)
    view.other_folder = lambda: other_folder(win)
    view.setting = lambda key, default=None: win._settings.get(key, default)
    index = win.tabs.insertTab(win._n_tabs(), view, view_icon(view), shown_label(marks.labelled(view.title(), view.setting, num=view.number)))
    win._own_tab_buttons(index)
    win.tabs.setCurrentIndex(index)
    win.tabs.setTabToolTip(index, address.make(loc, loc.folder))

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
    front = here if isinstance(here, RemoteView) else ((remote_views(win) or [None])[0] if getattr(win, "_remote_window", False) else None)
    if front is not None:
        base = marks.labelled(base, lambda k, d=None: win._settings.get(k, d), "title", num=front.number)
    win.setWindowTitle(base)


def apply_marks(win) -> None:
    """Every remote tab and the title again, after a mark setting changed."""
    for v in remote_views(win):
        i = win.tabs.indexOf(v)
        win.tabs.setTabText(i, shown_label(marks.labelled(v.title(), v.setting, num=v.number)))
    retitle_window(win)


def remote_views(win) -> list[RemoteView]:
    return [w for w in (win.tabs.widget(i) for i in range(win.tabs.count())) if isinstance(w, RemoteView)]


def close_tab(view) -> None:
    if isinstance(view, RemoteView):
        view.close_remote()


def close_all(win) -> None:
    for v in remote_views(win):
        v.close_remote()
