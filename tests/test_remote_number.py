"""The server number: on the clipboard mark, beside it or behind the list, as the theme and Settings say."""
import pytest

pytest.importorskip("paramiko")

from test_remote_view import pump, setup, _open  # noqa: E402,F401


def look(theme, **settings):
    from rill.remote import marks

    return marks.number_look(lambda k, d=None: settings.get(k, d), theme)


@pytest.mark.parametrize("theme", ["Basic Light", "Basic Dark", "Retro Light", "Retro Dark"])
def test_plain_themes_default(theme) -> None:
    got = look(theme)
    assert got["background"] is False and got["local"] == "zero" and got["on_clip"] is True and got["place"] == "above" and got["size"] == 1.0


@pytest.mark.parametrize("theme", ["Neon", "Glass", "Marble", "Iceberg", "Ruby", "Panda", "Peacock", "Temple"])
def test_busy_themes_default(theme) -> None:
    got = look(theme)
    assert got["background"] is False and got["local"] == "none" and got["on_clip"] is True


def test_each_choice_overrides_the_theme() -> None:
    assert look("Peacock", number_background="on")["background"] is True
    assert look("Basic Light", number_background="off")["background"] is False
    assert look("Peacock", local_number="zero")["local"] == "zero"
    assert look("Basic Light", local_number="none")["local"] == "none"
    assert look("Basic Light", number_on_clip="off")["on_clip"] is False
    assert look("Basic Light", number_place="beside")["place"] == "beside"
    assert [look("Basic Light", number_size=s)["size"] for s in ("small", "medium", "large")] == [0.8, 1.0, 1.3]


def test_the_mark_beside_and_the_local_place(setup, tmp_path) -> None:
    from rill.remote import window as rw

    w, server, root, local, mgr = setup
    w._settings["remote_open_in"] = "tab"
    for key in ("number_background", "number_on_clip", "number_place", "local_number", "number_size"):
        w._settings.pop(key, None)  # the settings file is shared by the tests
    w._set_theme("Basic Light")
    pump(lambda: False, 0.3)
    rw.sync_button(w)
    assert w._number_layer.text == "0" and w._number_layer.isVisible() is not None  # the local place of a plain theme
    view = _open(w, server)
    assert pump(lambda: w.tabs.currentWidget() is view)
    rw.sync_button(w)
    assert w._number_layer.text == str(view.number)
    assert server.user in w._clip_button.toolTip() and "127.0.0.1" in w._clip_button.toolTip()
    w._settings["number_on_clip"] = "off"
    rw.sync_button(w)
    assert w._number_layer.text == "" and not w._server_action.isVisible()
    w._settings["number_on_clip"] = "on"
    w._settings["number_place"] = "beside"
    rw.sync_button(w)
    assert w._number_layer.text == "" and w._server_button.property("number") == view.number
    w._settings["number_place"] = "above"
    w._settings["number_size"] = "large"
    rw.sync_button(w)
    assert w._number_layer.factor == 1.3
    w.tabs.setCurrentIndex(0)  # a local tab
    w._settings["local_number"] = "none"
    rw.sync_button(w)
    assert w._number_layer.text == ""
    w._settings["local_number"] = "zero"
    rw.sync_button(w)
    assert w._number_layer.text == "0"


def test_the_background_number_follows_the_look(setup) -> None:
    from rill.remote import marks

    w, server, root, local, mgr = setup
    w._set_theme("Basic Light")
    w._settings.pop("number_background", None)
    assert marks.look_for(w)["background"] is False  # off unless enabled
    w._settings["number_background"] = "on"
    assert marks.look_for(w)["background"] is True


def test_the_choices_are_saved_per_window(setup) -> None:
    from rill import theme as T

    w, server, root, local, mgr = setup
    w._save_setting("number_size", "large")
    w._save_setting("local_number", "none")
    try:
        saved = T.load_settings(w._theme_file)
        assert saved["number_size"] == "large" and saved["local_number"] == "none"
    finally:  # the settings file is shared by the tests
        w._save_setting("number_size", "medium")
        w._save_setting("local_number", None)
    assert T.DEFAULTS["number_on_clip"] == "on" and T.DEFAULTS["number_place"] == "above" and T.DEFAULTS["number_background"] is None


def test_a_busy_theme_in_the_window_drops_the_background_and_the_local_number(setup) -> None:
    from rill.remote import marks

    w, server, root, local, mgr = setup
    for key in ("number_background", "number_on_clip", "number_place", "local_number", "number_size"):
        w._settings.pop(key, None)
    w._set_theme("Peacock")
    pump(lambda: False, 0.3)
    assert w.theme.name == "Peacock"
    assert marks.look_for(w)["background"] is False
    assert w._number_layer.text == ""  # a busy theme shows nothing for the local place
    w._set_theme("Basic Light")
    pump(lambda: False, 0.3)
    assert marks.look_for(w)["background"] is False and w._number_layer.text == "0"
