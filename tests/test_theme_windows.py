"""Windows wear their own themes: a theme chosen in one leaves the others as they are, and a new window starts with the one chosen last."""
import os
import sys
import time

from PySide6.QtCore import QStandardPaths


def _pump(app, seconds=0.5):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def test_two_windows_wear_two_themes(tmp_path) -> None:
    from PySide6.QtGui import QImage, QPainter, QPalette
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import icons, theme
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    (tmp_path / "a").mkdir()
    theme.save_settings({"theme": "Basic Light", "session": None, "at_start": "home"})
    theme.apply_theme(app, "Basic Light")
    first = MainWindow(str(tmp_path))
    first.resize(700, 420)
    first.show()
    _pump(app)
    second = MainWindow(str(tmp_path))
    second.resize(700, 420)
    second.show()
    _pump(app)
    assert first.theme.name == second.theme.name == "Basic Light"
    second._set_theme_now("Basic Dark")
    _pump(app)
    assert first.theme.name == "Basic Light" and second.theme.name == "Basic Dark"
    assert theme.last_theme() == "Basic Dark"
    assert first.palette().color(QPalette.Base) != second.palette().color(QPalette.Base)
    assert first.styleSheet() != second.styleSheet() or first.palette() != second.palette()
    # The state that follows the theme follows the window handled: a toolbar picture of each is tinted in its own ink.
    ink_light, ink_dark = icons.ink_for(first.palette()), icons.ink_for(second.palette())
    assert ink_light != ink_dark

    def picture(win):
        theme.activate(win)
        img = QImage(32, 32, QImage.Format_ARGB32)
        img.fill(0)
        p = QPainter(img)
        icons.icon("home", icons.ink_for(win.palette())).paint(p, 0, 0, 32, 32)
        p.end()
        return img

    assert picture(first) != picture(second)
    assert theme.load_theme() == "Basic Dark"  # the window handled last
    theme.activate(first)
    assert theme.load_theme() == "Basic Light"
    # The parts that read the palette when they are made (the address bar, the scroll bars) wear the window's, and the pictures come from the window's own pack.
    from PySide6.QtWidgets import QWidget

    for win in (first, second):
        base = win.palette().color(QPalette.Base)
        stray = [type(c).__name__ for c in win.findChildren(QWidget) if c.isVisible() and type(c).__name__ in ("QScrollBar", "QListView", "QStackedWidget", "_MillerListRow", "AddressBar", "QTabBar")
                 and c.palette().color(QPalette.Base) != base]
        assert stray == [], (win.theme.name, stray)
    crumbs = [c for c in second.findChildren(QWidget) if c.objectName() == "crumbs" and c.isVisible()]
    assert crumbs and second.palette().color(QPalette.Base).name() in crumbs[0].styleSheet()
    second._set_theme_now("Retro Dark")
    _pump(app)
    assert first.icon_provider.pack() is None and str(second.icon_provider.pack()).endswith("flat")
    assert first.icon_provider is not second.icon_provider
    theme.activate(first)
    assert theme.last_theme() == "Retro Dark"
    # A new window starts with the theme chosen last.
    third = MainWindow(str(tmp_path))
    assert third.theme.name == "Retro Dark"
    assert first.theme.name == "Basic Light"
    # The two side by side, as a picture for the README (set RILL_THEME_PAIR to a file name).
    out = os.environ.get("RILL_THEME_PAIR")
    if out:
        a, b = first.grab().toImage(), second.grab().toImage()
        pair = QImage(a.width() + b.width() + 12, max(a.height(), b.height()), QImage.Format_RGB32)
        pair.fill(0xFFFFFF)
        p = QPainter(pair)
        p.drawImage(0, 0, a)
        p.drawImage(a.width() + 12, 0, b)
        p.end()
        pair.save(out)
    for w in (first, second, third):
        w._settings["confirm_close"] = False
        w._closing = True
