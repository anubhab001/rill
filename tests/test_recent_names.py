"""Recent: two folders with the same name show their parents, as many as it takes to tell them apart."""
import sys


def labels(paths):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    from rill.sidebar import Sidebar

    return Sidebar.recent_labels(paths)


def test_unique_names_stay_plain():
    assert labels(["/home/a/Music", "/home/a/Photos"]) == ["Music", "Photos"]


def test_equal_names_get_the_parent():
    got = labels(["/home/a/Work/Documents", "/home/a/Home/Documents", "/home/a/Photos"])
    assert got == ["Documents (Work)", "Documents (Home)", "Photos"]


def test_equal_names_and_parents_go_one_level_up():
    got = labels(["/srv/x/team/Docs", "/srv/y/team/Docs", "/srv/y/other"])
    assert got[0] == "Docs (x/team)" and got[1] == "Docs (y/team)" and got[2] == "other"


def test_case_does_not_hide_a_clash():
    got = labels(["/a/Reports", "/b/reports"])
    assert got == ["Reports (a)", "reports (b)"]


def test_the_parent_is_drawn_in_grey_by_a_delegate_and_the_text_stays_the_name(tmp_path):
    import os

    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication

    app = QApplication.instance() or QApplication(sys.argv)
    from rill.sidebar import _PARENT_ROLE, Sidebar, _RecentDelegate

    for p in ("Work/Documents", "Home/Documents", "Photos"):
        (tmp_path / p).mkdir(parents=True)
    bar = Sidebar(tmp_path / "bookmarks.json")
    try:
        bar._own_recent = [str(tmp_path / p) for p in ("Work/Documents", "Home/Documents", "Photos")]
        bar.recent_scope = "window"
        bar._fill_recent()
        items = [bar.recent.list.topLevelItem(i) for i in range(bar.recent.list.topLevelItemCount())]
        assert [i.text(0) for i in items] == ["Documents", "Documents", "Photos"]
        assert [i.data(0, _PARENT_ROLE) for i in items] == ["Work", "Home", None]
        assert isinstance(bar.recent.list.itemDelegate(), _RecentDelegate)
        bar.resize(300, 400)
        bar.show()
        app.processEvents()
        shots = os.environ.get("RILL_SHOTS")
        if shots:
            bar.grab().save(os.path.join(shots, "recent_grey.png"))
    finally:
        bar.close()
