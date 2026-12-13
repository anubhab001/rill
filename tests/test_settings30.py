"""The settings of Rill 30: every one has a default, a note, a label with a Bengali text, a line in docs/CUSTOMIZE.md, and the settings file keeps them."""

import sys
from pathlib import Path

import yaml

from rill import i18n, limits, settings30, theme

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))


def test_every_setting_is_in_the_defaults_and_the_file_notes():
    for _title, specs in settings30.GROUPS:
        for s in specs:
            assert s.key in theme.DEFAULTS and theme._COMMENTS.get(s.key) == s.note, s.key
            assert s.kind in ("choice", "int", "limit", "bool", "list", "text")
            if s.kind == "limit":
                assert s.key in limits.LIMITS and s.default == "auto"
            if s.kind == "choice":
                assert s.default in [v for _l, v in s.arg] or s.default == "theme", s.key


def test_a_timing_has_the_theme_default_and_the_plain_one():
    assert settings30.value({}, "filter_delay_ms", "Neon") == 80
    assert settings30.value({}, "filter_delay_ms", "Marble") == settings30.PLAIN["filter_delay_ms"]
    assert settings30.value({"filter_delay_ms": 5}, "filter_delay_ms", "Neon") == 5
    for key, per_theme in settings30.THEME_DEFAULTS.items():
        assert set(per_theme) <= set(theme.THEMES) and key in settings30.PLAIN and settings30.SPECS[key].default is None


def test_the_settings_file_keeps_them(tmp_path):
    f = tmp_path / "theme.yaml"
    theme.save_settings({"undo_limit": 12, "filter_mode": "regex"}, f)
    got = theme.load_settings(f)
    assert got["undo_limit"] == 12 and got["filter_mode"] == "regex" and got["archive_max_gb"] == "auto"
    assert "# number or auto: steps of Undo and Redo" in f.read_text(encoding="utf-8")


def test_every_label_has_a_bengali_text():
    i18n.configure(Path(i18n.__file__).parent / "assets" / "lang")
    bn = i18n._read(i18n.shipped_dir() / "bn.yaml")[1]
    en = i18n.english_ids()
    have = {v for k, v in en.items() if k in bn}
    missing = []
    for title, specs in settings30.GROUPS:
        for text in [title] + [s.label for s in specs] + [label for s in specs if s.kind == "choice" for label, _v in s.arg]:
            if text not in have:
                missing.append(text)
    assert missing == []


def test_the_manual_lists_every_setting_as_written_by_the_script():
    import settings30_doc

    text = (ROOT / "docs" / "CUSTOMIZE.md").read_text(encoding="utf-8")
    assert settings30_doc.render(text) == text
    for _title, specs in settings30.GROUPS:
        for s in specs:
            assert f"`{s.key}`" in text


def test_the_defaults_are_yaml():
    assert yaml.safe_load(yaml.safe_dump(settings30.DEFAULTS)) == settings30.DEFAULTS


def test_every_note_has_a_bengali_text():
    i18n.configure(Path(i18n.__file__).parent / "assets" / "lang")
    bn = i18n._read(i18n.shipped_dir() / "bn.yaml")[1]
    have = {v for k, v in i18n.english_ids().items() if k in bn}
    assert [s.note for _t, specs in settings30.GROUPS for s in specs if s.note not in have] == []
