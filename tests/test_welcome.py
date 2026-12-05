"""The welcome page: three short lines, shown once at the first start (the setting is kept), found again under Help."""
import sys

from PySide6.QtCore import QStandardPaths


def test_welcome_page_lines_and_setting(monkeypatch):
    from PySide6.QtWidgets import QApplication, QDialog, QLabel

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication(sys.argv)
    from rill import theme as T
    from rill.app import _SYSTEM_FONT, MainWindow

    if not _SYSTEM_FONT:
        _SYSTEM_FONT.append(app.font())
    monkeypatch.setattr(QDialog, "exec", lambda self: 0)  # no modal loop in a test
    w = MainWindow()
    w.show()
    try:
        w._save_setting("welcome_seen", False)
        w._show_welcome(first=True)
        texts = [x.text() for x in w._welcome.findChildren(QLabel)]
        assert 2 <= len(texts) <= 3 and "Ctrl+T" in " ".join(texts) and all(len(x) < 90 for x in texts)
        assert w._settings["welcome_seen"] is True and T.load_settings().get("welcome_seen") is True  # once
        w._save_setting("welcome_seen", True)
        w._show_welcome()  # from Help: shown again, the setting stays
        assert w._settings["welcome_seen"] is True
        helps = [m for m in w.menuBar().findChildren(type(w.menuBar().actions()[0].menu())) if m.title().replace("&", "") == "Help"]
        assert helps and "Welcome" in [a.text() for a in helps[0].actions()]
    finally:
        w._closing = True
        w.close()
