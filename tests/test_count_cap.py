"""A count past its place's limit: 9999+ by default, the whole number when chosen (or the theme says so)."""

from PySide6.QtCore import QStandardPaths


def test_count_caps():
    QStandardPaths.setTestModeEnabled(True)
    from rill import names, theme

    path = theme.ensure_exists()
    try:
        theme.save_settings({**theme.DEFAULTS, "theme": "Basic Light"}, path)
        assert names.count(12345, "item", where="status") == "9999+ items"
        assert names.count(1234567, "item", where="transfer") == "999999+ items"
        assert names.count(12, "item", where="status") == "12 items"
        theme.save_settings({"count_cap": "extend"}, path)
        assert names.count(12345, "item", where="status") == "12345 items"
        theme.save_settings({"count_cap": None, "theme": "Retro Light"}, path)  # Retro's own: the whole number
        assert names.count(12345, "item", where="status") == "12345 items"
    finally:
        theme.save_settings({**theme.DEFAULTS}, path)
