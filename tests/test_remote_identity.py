"""The identity of a server on the marks: number, Greek letter, custom name, user@host; the computer icon; the clipboard source."""

from rill.remote import address, marks


def loc(host="h.example", user="me", port=22, name=""):
    return address.Location(host=host, user=user, port=port, name=name)


def settings(**kw):
    return lambda k, d=None: kw.get(k, d)


def test_the_four_styles():
    a, b = loc("one.example"), loc("two.example", name="Work")
    n = marks.identity(a, settings())
    assert isinstance(n, int) and 1 <= n <= 99 and marks.identity(a, settings()) == n  # the same server, the same number
    assert marks.identity(a, settings(server_name_style="greek")) == marks.greek(n)
    assert marks.identity(a, settings(server_name_style="userhost")) == "me@one.example"
    assert marks.identity(loc("x", user=""), settings(server_name_style="userhost")) == "x"
    assert marks.identity(b, settings(server_name_style="name")) == "Work"
    assert marks.identity(a, settings(server_name_style="name", server_names={a.key(): "Home box"})) == "Home box"
    assert marks.identity(a, settings(server_name_style="name")) == str(n)  # nothing named: the number


def test_greek_letters_go_round():
    assert marks.greek(1) == "α" and marks.greek(24) == "ω" and marks.greek(25) == "α2" and marks.greek(99) == "γ5"


def test_the_icon_kind_follows_the_theme_and_the_choice(qtbot=None):
    assert marks.kind_for(settings(), "Retro Dark") == "computer" and marks.kind_for(settings(), "Marble") == "clipboard"
    assert marks.kind_for(settings(remote_icon="computer"), "Marble") == "computer"
    assert marks.kind_for(settings(remote_icon="clipboard"), "Neon") == "clipboard"


def test_both_icons_draw_with_a_label(qapp=None):
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    for kind in ("clipboard", "computer"):
        marks.KIND[0] = kind
        try:
            for label in (7, "α", "me@one.example"):
                pm = marks.icon(size=32, num=label, arrow="down").pixmap(200, 32)
                assert not pm.isNull() and pm.width() >= 32
        finally:
            marks.KIND[0] = "clipboard"
    assert marks.icon(size=32, num="me@one.example").pixmap(400, 32).width() > marks.icon(size=32, num=7).pixmap(400, 32).width()
