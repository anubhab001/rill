import sys

from PySide6.QtWidgets import QApplication


def test_badges_for_plain_and_decorated_bookmarks(tmp_path):
    QApplication.instance() or QApplication(sys.argv)
    from rill.file_view import _DirectoryArrowDelegate, badge_of
    from rill.sidebar import Sidebar

    s = Sidebar(tmp_path / "bookmarks.yaml")
    a, b, c = (str(tmp_path / n).replace("\\", "/") for n in ("a", "b", "c"))
    for x in (a, b, c):
        __import__("os").mkdir(x)
    looks = {"@" + b: {"emoji": "*"}, "+" + b: [{"shape": "Star", "color": "Red"}]}
    s._badges([a, b, c], {c: "Green"}, {}, looks)  # a: nothing of its own
    # A bookmark is marked apart (the outlined ribbon), not as a badge.
    assert badge_of(a) == []
    assert badge_of(b) == []  # one shape badge at most; emoji and extra badges are parked
    assert badge_of(c) == ["Green"]
    assert len(_DirectoryArrowDelegate.badges) == 1
    assert len(_DirectoryArrowDelegate.bookmarked) == 3
