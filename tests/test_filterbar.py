"""The filter bar: three modes, case, red for a bad expression, and the list narrowing as one types."""

import pytest

from rill import filterbar
from rill.search import item_matcher
from tests.ui30 import close_window, open_window, settle, visible_names


def match(text, mode, case=False):
    ok = item_matcher(filterbar.make_query(text, mode, case))
    return (lambda n: True) if ok is None else ok


def test_the_three_modes():
    assert match("rep", "plain")("Report.pdf") and not match("rep", "plain", True)("Report.pdf")
    assert match("*.txt", "wildcard")("a.txt") and not match("*.txt", "wildcard")("a.txt.bak")
    assert match("a?c", "wildcard")("abc") and not match("a?c", "wildcard")("abbc")
    assert match(r"^\d+\.log$", "regex")("123.log") and not match(r"^\d+\.log$", "regex")("x123.log")
    assert match("a b", "plain")("a b") and not match("a b", "plain")("ab")  # spaces count in a filter


def test_an_invalid_expression_matches_nothing_and_is_marked():
    assert not filterbar.is_valid("([", "regex") and filterbar.is_valid("([", "plain") and filterbar.is_valid("a+", "regex")
    assert match("([", "regex")("anything") is False


def test_the_bar_narrows_the_list_and_esc_shows_all(tmp_path):
    for n in ("a.txt", "b.txt", "c.log", "report.pdf"):
        (tmp_path / n).write_text("x")
    app, w = open_window(tmp_path)
    try:
        v = w._active_view()
        v.open_filter()
        bar = v._filter_bar
        bar.mode.setCurrentIndex(bar.mode.findData("wildcard"))
        bar.edit.setText("*.txt")
        bar._timer.stop()
        bar.apply()
        settle(app)
        assert visible_names(v, tmp_path) == ["a.txt", "b.txt"]
        bar.mode.setCurrentIndex(bar.mode.findData("regex"))
        bar.edit.setText("([")
        bar._timer.stop()
        bar.apply()
        assert "ffd0d0" in bar.edit.styleSheet()
        bar.close_bar()
        settle(app)
        assert visible_names(v, tmp_path) == ["a.txt", "b.txt", "c.log", "report.pdf"] and not bar.isVisible()
    finally:
        close_window(w)
