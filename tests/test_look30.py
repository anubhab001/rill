"""Rill 30 look fixes: the column width stays put across theme switches, the open folder's dot is filled and the others are rings, a long name never covers the chevron (every theme, every way of fitting names) and shows whole in its tooltip, Picture strength and Icon strength."""
import sys
import time

import pytest
from PySide6.QtCore import QPoint, QRect, QStandardPaths, Qt
from PySide6.QtGui import QColor, QImage, QPainter

THEMES = ("Basic Light", "Basic Dark", "Retro Light", "Retro Dark", "Neon", "Glass", "Marble", "Iceberg", "Ruby", "Panda", "Peacock", "Temple")
LONG = "very_long_name_" * 5


def _app():
    from PySide6.QtWidgets import QApplication

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill.app import _SYSTEM_FONT

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    return app


def pump(app, seconds):
    end = time.time() + seconds
    while time.time() < end:
        app.processEvents()
        time.sleep(0.01)


def _tree(tmp_path):
    for n in ("short", LONG, "open", "closed"):
        (tmp_path / "a" / n / "child").mkdir(parents=True)
    (tmp_path / "a" / "plain.txt").write_text("x")
    return str(tmp_path / "a")


def _window(tmp_path, theme="Basic Light"):
    app = _app()
    from rill import theme as T
    from rill.app import MainWindow

    path = _tree(tmp_path)
    T.save_settings({"theme": theme, "session": None, "at_start": "home", "column_width_px": None, "name_fit": None, "background_strength": None, "icon_boost": None})
    T.apply_theme(app, theme)
    w = MainWindow(path)
    w._settings["confirm_close"] = False
    w.resize(1200, 700)
    w.show()
    pump(app, 0.8)
    w._tree_path = path
    return app, w


def _column(w):
    """A column listing the test folder, on a model of its own (no window needed)."""
    from PySide6.QtWidgets import QFileSystemModel

    from rill.file_view import _DirectoryArrowDelegate, _MillerListRow

    app = _app()
    model = QFileSystemModel()
    model.setRootPath(w._tree_path)
    col = _MillerListRow()
    col.setModel(model)
    col.setRootIndex(model.index(w._tree_path))
    col.setItemDelegate(_DirectoryArrowDelegate(lambda: model, parent=col))
    col.show_tooltips = True
    col.resize(220, 300)
    w._keep = (model, col)
    for _ in range(100):
        pump(app, 0.05)
        if model.rowCount(col.rootIndex()) >= 5:
            break
    return col


def _widths(w):
    return list(w._active_view().columns._widths)


def test_the_column_width_never_changes_with_the_theme(tmp_path) -> None:
    app, w = _window(tmp_path)
    first = _widths(w)
    assert first and set(first) == {220}
    for name in ("Peacock", "Marble", "Neon", "Retro Dark", "Basic Light"):
        w._set_theme(name)
        pump(app, 0.3)
        a = _widths(w)
        pump(app, 1.0)
        assert a == _widths(w) == [220] * len(a), (name, a, _widths(w))


def test_a_chosen_column_width_stays_across_themes(tmp_path) -> None:
    app, w = _window(tmp_path)
    w._save_setting("column_width_px", 300)
    w._rebuild_all_tabs()
    pump(app, 0.5)
    for name in ("Peacock", "Marble", "Basic Light"):
        w._set_theme(name)
        pump(app, 0.8)
        assert set(_widths(w)) == {300}, (name, _widths(w))


def _row_image(column, index, theme):
    """The row painted on a plain ground, its chevron's corner returned."""
    from PySide6.QtWidgets import QStyleOptionViewItem

    option = QStyleOptionViewItem()
    column.initViewItemOption(option)
    option.rect = QRect(0, 0, 220, 26)
    option.widget = column
    img = QImage(220, 26, QImage.Format_RGB32)
    img.fill(QColor("white"))
    p = QPainter(img)
    column.itemDelegate().paint(p, option, index)
    p.end()
    return img


def _palettes():
    from rill import theme

    names = (("Basic Dark", "_dark_palette"), ("Retro Light", "_retro_palette"), ("Retro Dark", "_retro_dark_palette"), ("Neon", "_neon_palette"),
             ("Glass", "_glass_palette"), ("Marble", "_marble_palette"), ("Iceberg", "_iceberg_palette"), ("Ruby", "_ruby_palette"),
             ("Panda", "_panda_palette"), ("Peacock", "_peacock_palette"), ("Temple", "_temple_palette"), ("Basic Light", "_light_palette"))
    return {n: getattr(theme, f)() for n, f in names}


@pytest.mark.parametrize("fit", ["end", "middle", "wrap", "widen"])
def test_a_long_name_never_covers_the_chevron(tmp_path, fit) -> None:
    app, w = _window(tmp_path)
    from rill import icons
    from rill.file_view import _DirectoryArrowDelegate

    col = _column(w)
    model, root = col.model(), col.rootIndex()
    names = {model.index(r, 0, root).data(): model.index(r, 0, root) for r in range(model.rowCount(root))}
    assert LONG in names and "short" in names
    old = (_DirectoryArrowDelegate.name_fit, _DirectoryArrowDelegate.place, icons.ARROW_SHAPE)
    _DirectoryArrowDelegate.name_fit, _DirectoryArrowDelegate.place = fit, "right"
    try:
        bad = []
        for theme, pal in _palettes().items():
            col.setPalette(pal)
            for shape in ("triangle", "chevron", "dot", "rounded", "plus", "leaf"):
                icons.ARROW_SHAPE = shape
                a = _row_image(col, names["short"], theme)
                b = _row_image(col, names[LONG], theme)
                room = QRect(220 - 18, 0, 18, 26)  # the chevron's room
                if a.copy(room) != b.copy(room):
                    bad.append((theme, shape))
        assert bad == [], bad
    finally:
        _DirectoryArrowDelegate.name_fit, _DirectoryArrowDelegate.place, icons.ARROW_SHAPE = old


def test_the_chevron_can_follow_the_name_hide_for_long_names_or_wait_for_the_pointer(tmp_path) -> None:
    app, w = _window(tmp_path)
    from rill.file_view import _DirectoryArrowDelegate

    col = _column(w)
    model, root = col.model(), col.rootIndex()
    names = {model.index(r, 0, root).data(): model.index(r, 0, root) for r in range(model.rowCount(root))}
    old = _DirectoryArrowDelegate.place
    try:
        def ink(img, x0, x1):
            return any(img.pixelColor(x, y) != QColor("white") for x in range(x0, x1) for y in range(26))

        _DirectoryArrowDelegate.place = "right"
        assert ink(_row_image(col, names["short"], ""), 200, 220)
        _DirectoryArrowDelegate.place = "after"
        short = _row_image(col, names["short"], "")
        assert not ink(short, 200, 220) and ink(short, 40, 120)  # not at the edge, but after the name
        _DirectoryArrowDelegate.place = "long_hidden"
        assert ink(_row_image(col, names["short"], ""), 200, 220)
        hidden = _row_image(col, names[LONG], "")
        _DirectoryArrowDelegate.place = "right"
        assert hidden != _row_image(col, names[LONG], "")  # the long name has the whole row (its text runs on where the chevron stood)
        _DirectoryArrowDelegate.place = "long_hidden"
        _DirectoryArrowDelegate.place = "hover"
        assert not ink(_row_image(col, names["short"], ""), 200, 220)  # no pointer over it
    finally:
        _DirectoryArrowDelegate.place = old


@pytest.mark.parametrize("fill,open_,centre_filled", [("open", True, True), ("open", False, False), ("filled", False, True), ("outline", True, False), ("theme", True, True), ("theme", False, False)])
def test_chevron_fill_for_the_dot(tmp_path, fill, open_, centre_filled) -> None:
    from PySide6.QtWidgets import QStyleOptionViewItem

    from rill import icons
    from rill.file_view import _DirectoryArrowDelegate

    app, w = _window(tmp_path)
    col = _column(w)
    model, root = col.model(), col.rootIndex()
    idx = next(model.index(r, 0, root) for r in range(model.rowCount(root)) if model.index(r, 0, root).data() == "short")
    old = (icons.ARROW_SHAPE, _DirectoryArrowDelegate.fill)
    icons.ARROW_SHAPE, _DirectoryArrowDelegate.fill = "dot", fill
    try:
        d = _DirectoryArrowDelegate(lambda: model, open_checker=lambda _i: open_, parent=col)
        option = QStyleOptionViewItem()
        col.initViewItemOption(option)
        option.rect, option.widget = QRect(0, 0, 220, 26), col
        img = QImage(220, 26, QImage.Format_RGB32)
        img.fill(QColor("white"))
        p = QPainter(img)
        d.paint(p, option, idx)
        p.end()
        c, ground = img.pixelColor(210, 13), img.pixelColor(150, 13)  # the middle of the chevron, and the row's own ground
        far = abs(c.red() - ground.red()) + abs(c.green() - ground.green()) + abs(c.blue() - ground.blue()) > 80
        assert far is centre_filled, (fill, open_, c.name(), ground.name())
    finally:
        icons.ARROW_SHAPE, _DirectoryArrowDelegate.fill = old


@pytest.mark.parametrize("fit", ["end", "middle", "wrap"])
def test_every_place_section_fits_long_names_and_names_them_whole(tmp_path, fit) -> None:
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QToolTip, QTreeWidgetItem

    from rill.file_view import _DirectoryArrowDelegate

    app, w = _window(tmp_path)
    old = _DirectoryArrowDelegate.name_fit
    _DirectoryArrowDelegate.name_fit = fit
    try:
        w.sidebar.apply_name_fit()
        sections = w.sidebar.sections()
        assert len(sections) == 5
        for sec in sections:
            tree = sec.list
            item = QTreeWidgetItem([LONG])
            tree.addTopLevelItem(item)
            assert tree.textElideMode() == (Qt.ElideMiddle if fit == "middle" else Qt.ElideRight), sec.name
            assert tree.wordWrap() is (fit == "wrap"), sec.name
            pos = tree.visualItemRect(item).center()
            tree.event(QHelpEvent(QEvent.ToolTip, pos, tree.viewport().mapToGlobal(pos)))
            assert LONG in QToolTip.text(), sec.name
            QToolTip.hideText()
            tree.takeTopLevelItem(tree.indexOfTopLevelItem(item))
    finally:
        _DirectoryArrowDelegate.name_fit = old
        w.sidebar.apply_name_fit()


def test_the_place_pane_arrows_follow_the_chevron_fill_and_size() -> None:
    from rill import icons

    _app()
    old = (icons.ARROW_SHAPE, icons.ARROW_FILL, icons.ARROW_SCALE)

    def centre(name, fill, scale=1.0):
        icons.ARROW_SHAPE, icons.ARROW_FILL, icons.ARROW_SCALE = "dot", fill, scale
        img = icons.icon(name, QColor("black"), size=24).pixmap(24, 24).toImage()
        return img.pixelColor(12, 12).alpha() > 128

    try:
        assert centre("arrow down", "theme") and not centre("arrow right", "theme")  # open: a disc, closed: a ring
        assert centre("arrow right", "filled") and not centre("arrow down", "outline")
        assert centre("arrow right", "open") is False and centre("arrow down", "open") is True
    finally:
        icons.ARROW_SHAPE, icons.ARROW_FILL, icons.ARROW_SCALE = old


def test_the_tooltip_has_the_whole_name(tmp_path) -> None:
    from PySide6.QtCore import QEvent
    from PySide6.QtGui import QHelpEvent
    from PySide6.QtWidgets import QToolTip

    app, w = _window(tmp_path)
    col = _column(w)
    model, root = col.model(), col.rootIndex()
    row = next(r for r in range(model.rowCount(root)) if model.index(r, 0, root).data() == LONG)
    rect = col.visualRect(model.index(row, 0, root))
    pos = rect.center()
    col.event(QHelpEvent(QEvent.ToolTip, pos, col.viewport().mapToGlobal(pos)))
    assert LONG in QToolTip.text()
    QToolTip.hideText()


def test_the_chevron_is_a_little_smaller() -> None:
    import inspect

    from rill import file_view, icons

    src = inspect.getsource(file_view._DirectoryArrowDelegate.paint)
    assert "drawEllipse(c, 3.4, 3.4)" in src
    assert "4.0, 4.0" not in src
    assert "3.6, 3.6" in inspect.getsource(icons)


def _luma(pix) -> float:
    img = pix.toImage().convertToFormat(QImage.Format_ARGB32)
    total, n = 0.0, 0
    for y in range(img.height()):
        for x in range(img.width()):
            c = img.pixelColor(x, y)
            if c.alpha() > 128:
                total += 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
                n += 1
    return total / max(n, 1)


def test_icon_strength_treats_every_kind_alike(tmp_path) -> None:
    app = _app()
    from rill import iconpack

    prov = iconpack.PackIcons()
    pack = iconpack.shipped() / "flat"
    got = {}
    for boost in (100, iconpack.boost_for("Peacock")):
        prov.boost = boost
        prov.set_pack(pack, "#0f6e6e")
        got[boost] = {n: _luma(prov._picture(n).pixmap(64, 64)) for n in ("folder", "file", "exe", "txt")}
    lo, hi = got[100], got[iconpack.boost_for("Peacock")]
    assert iconpack.boost_for("Peacock") > 100 and iconpack.boost_for("Basic Light") == 100
    for n in lo:
        assert hi[n] > lo[n] + 15, (n, lo[n], hi[n])


def test_the_picture_strength_slider_and_its_theme_default(tmp_path) -> None:
    app, w = _window(tmp_path)
    from rill import theme as T
    from rill.options import _Dialog

    assert T.picture_strength("Peacock") < T.picture_strength("Ruby")

    d = _Dialog("t", w._settings, w._save_setting, ["background_strength"], w)
    box = d.slider("background_strength", 0, 100, lambda: 60)
    s = box.slider
    assert s.value() == 60
    s.setValue(20)
    assert w._settings["background_strength"] == 20
    from PySide6.QtWidgets import QPushButton

    next(b for b in box.findChildren(QPushButton)).click()
    assert w._settings["background_strength"] is None


def test_a_weaker_picture_lets_less_through() -> None:
    app = _app()
    from rill import theme as T

    def average(strength):
        T.save_settings({"background_strength": strength})
        tex = T._peacock_palette().brush(__import__("PySide6.QtGui", fromlist=["QPalette"]).QPalette.Window).texture()
        return tex.toImage().scaled(1, 1).pixelColor(0, 0)

    try:
        under = T._under("Peacock")
        weak, full = average(10), average(100)
        d = lambda c: abs(c.red() - under.red()) + abs(c.green() - under.green()) + abs(c.blue() - under.blue())
        assert d(weak) < d(full)
    finally:
        T.save_settings({"background_strength": None})
