"""Dragging a window by its title bar over another: the hold timing, and the tabs joining."""

from rill.titledrag import Hold
from tests.ui30 import close_window, open_window, settle


def test_the_hold_needs_the_whole_delay_over_one_window():
    h = Hold(500)
    assert not h.update("A", 0) and not h.update("A", 499) and h.update("A", 500) and h.drop_target() == "A"
    assert not h.update("B", 600) and h.drop_target() is None  # moved to another: starts again
    assert h.update("B", 1100)
    assert not h.update(None, 1200) and h.drop_target() is None
    h.update("C", 2000)
    h.reset()
    assert h.drop_target() is None and not h.armed
    assert Hold(0).update("A", 5)  # no delay: at once


def test_a_window_joins_another(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    app, w1 = open_window(a)
    app, w2 = open_window(b)
    try:
        n = w2._n_tabs()
        w1._open_new_tab(str(b))
        assert w1._n_tabs() == 2
        w1.join_window(w2)
        settle(app, 10)
        assert w2._n_tabs() == n + 2 and w1._closing
        w2._drop_hint(True)
        assert w2._hint_frame.isVisibleTo(w2)
        w2._drop_hint(False)
        assert not w2._hint_frame.isVisibleTo(w2)
    finally:
        close_window(w2)
        close_window(w1)
