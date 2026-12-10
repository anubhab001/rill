"""The Temple theme: sandstone picture behind the window, ivory lists with dark text and nothing over the picture."""
from PySide6.QtGui import QPalette

from rill import theme


def test_the_theme_is_listed_with_its_parts() -> None:
    assert "Temple" in theme.THEMES and len(theme.THEMES) == 12
    assert theme.THEME_VARIANT["Temple"] == "Spacious" and theme.THEME_CORNERS["Temple"] == 6
    assert "Temple" in theme.THEME_CSS and "Temple" in theme.TAB_MARK


def test_ivory_lists_with_dark_text() -> None:
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication([])
    p = theme._temple_palette()
    base, text = p.color(QPalette.Base), p.color(QPalette.Text)
    assert base.alpha() == 255 and base.lightness() > 230  # ivory, solid: no picture behind the names
    assert text.lightness() < 70
    assert not p.brush(QPalette.Window).texture().isNull()  # the picture is behind the window


def test_the_sheet_overlays_nothing() -> None:
    css = theme.THEME_CSS["Temple"]
    assert "rgba(251,246,234,0.88)" in css and "qlineargradient" not in css  # plain ivory, no glow or gradient over the picture
    assert theme.THEME_CSS["Temple"].count("QListView, QTreeView { background: #fbf6ea") == 1

