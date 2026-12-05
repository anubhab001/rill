from rill.theme import (
    DEFAULT_THEME,
    ensure_exists,
    load_show_hidden,
    load_theme,
    save_show_hidden,
    save_theme,
)


def test_load_missing_file_returns_default(tmp_path):
    assert load_theme(tmp_path / "theme.yaml") == DEFAULT_THEME


def test_save_and_load_roundtrip(tmp_path):
    path = tmp_path / "theme.yaml"
    save_theme("Basic Dark", path)
    assert load_theme(path) == "Basic Dark"


def test_load_rejects_unknown_theme_name(tmp_path):
    path = tmp_path / "theme.yaml"
    path.write_text('{"theme": "Purple"}', encoding="utf-8")
    assert load_theme(path) == DEFAULT_THEME


def test_ensure_exists_writes_a_real_file_on_first_run(tmp_path):
    path = tmp_path / "theme.yaml"
    assert not path.is_file()
    returned = ensure_exists(path)
    assert returned == path
    assert path.is_file()
    assert load_theme(path) == DEFAULT_THEME


def test_ensure_exists_does_not_overwrite_existing(tmp_path):
    path = tmp_path / "theme.yaml"
    save_theme("Basic Dark", path)
    ensure_exists(path)
    assert load_theme(path) == "Basic Dark"


def test_load_show_hidden_missing_file_returns_default(tmp_path):
    assert load_show_hidden(tmp_path / "theme.yaml") is False  # hidden items hidden unless asked for


def test_save_and_load_show_hidden_roundtrip(tmp_path):
    path = tmp_path / "theme.yaml"
    save_show_hidden(False, path)
    assert load_show_hidden(path) is False


def test_theme_and_show_hidden_persist_independently(tmp_path):
    path = tmp_path / "theme.yaml"
    save_theme("Basic Dark", path)
    save_show_hidden(False, path)
    assert load_theme(path) == "Basic Dark"
    assert load_show_hidden(path) is False


def test_sort_setting_round_trips_and_rejects_unknown(tmp_path) -> None:
    from rill import theme

    path = tmp_path / "theme.yaml"
    theme.save_settings({"sort_by": "modified", "sort_descending": True}, path)
    data = theme.load_settings(path)
    assert (data["sort_by"], data["sort_descending"]) == ("modified", True)
    theme.save_settings({"sort_by": "colour"}, path)
    assert theme.load_settings(path)["sort_by"] == "name"
