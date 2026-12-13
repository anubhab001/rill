"""Every timing has a setting and a theme default; the plain value stands where the theme says nothing."""

from rill import settings30, theme, timing


def test_every_timing_has_a_plain_value_and_known_themes():
    for key, per_theme in settings30.THEME_DEFAULTS.items():
        assert key in settings30.PLAIN and settings30.SPECS[key].default is None and set(per_theme) <= set(theme.THEMES)
    for key, spec in settings30.SPECS.items():
        if spec.kind == "int" and spec.default is None:
            assert key in settings30.PLAIN, key


def test_the_setting_wins_then_the_theme_then_the_plain_value():
    assert timing.ms("flash_ms", {}, "Retro Dark") == 0 and timing.ms("flash_ms", {}, "Marble") == 260
    assert timing.ms("flash_ms", {"flash_ms": 90}, "Retro Dark") == 90
    assert timing.ms("hover_stack_ms", {}, "Neon") == 250 and timing.ms("loading_slow_ms", {}, "Basic Light") == 400


def test_a_window_reads_its_own_theme(tmp_path):
    from tests.ui30 import close_window, open_window

    app, w = open_window(tmp_path)
    try:
        w._settings["flash_ms"] = None
        w._set_theme("Retro Light")
        assert w._ms("flash_ms") == 0 and timing.of(w._active_view(), "message_stay_ms") == 8000
        w._settings["message_stay_ms"] = 1234
        assert timing.of(w._active_view().status, "message_stay_ms") == 1234
    finally:
        close_window(w)
