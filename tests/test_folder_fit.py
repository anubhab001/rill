"""A copy's folder names: shortened in the middle or at the end, in full, or scrolling, as chosen or as the theme has it."""

from PySide6.QtCore import QStandardPaths


def test_folder_name_fits(qapp=None):
    from PySide6.QtWidgets import QApplication, QToolButton

    QStandardPaths.setTestModeEnabled(True)
    app = QApplication.instance() or QApplication([])
    from rill import theme
    from rill.statusbar import fit_name

    name = "folder-copying-from-here-with-a-long-name"
    path = theme.ensure_exists()
    try:
        theme.save_settings({"theme": "Basic Light", "folder_name_fit": None, "folder_name_length": 22}, path)
        middle = fit_name(name)
        assert len(middle) == 22 and "…" in middle and middle.startswith("folder") and middle.endswith("name")
        theme.save_settings({"theme": "Retro Light"}, path)  # Retro's own: scrolling
        b = QToolButton()
        b.setProperty("full_name", name)
        assert fit_name(name, b) == name[:22] and b._scroll.isActive()
        theme.save_settings({"folder_name_fit": "end", "folder_name_length": 14}, path)
        assert fit_name(name) == name[:13] + "…"
        theme.save_settings({"folder_name_fit": "full"}, path)
        assert fit_name(name) == name
        assert fit_name("Short") == "Short"
        b.deleteLater()
        app.processEvents()
    finally:
        theme.save_settings({"theme": "Basic Light", "folder_name_fit": None, "folder_name_length": 22}, path)
