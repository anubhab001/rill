"""Automatic rules: compress, expand, encrypt, hide; the rule's pattern, size and folder; no rule on what a rule made."""

import zipfile

import pytest

from rill import autorules, shared_packing


def rule(**kw):
    return autorules.Rule.from_dict({"pattern": r"\.txt$", **kw})


def test_a_rule_from_the_settings_must_be_whole():
    assert autorules.Rule.from_dict({"pattern": "a", "action": "hide"}) is not None
    assert autorules.Rule.from_dict({"pattern": "(", "action": "hide"}) is None  # not a regular expression
    assert autorules.Rule.from_dict({"pattern": "a", "action": "delete"}) is None
    assert autorules.Rule.from_dict("x") is None and autorules.Rule.from_dict({"action": "hide"}) is None
    assert len(autorules.rules_from({"auto_rules": [{"pattern": "a", "action": "hide"}, {"bad": 1}]})) == 1


def test_the_pattern_the_size_and_the_folder(tmp_path):
    f = tmp_path / "Report.TXT"
    f.write_text("x" * 2048)
    assert autorules.matches(rule(action="hide"), str(f))
    assert not autorules.matches(rule(action="hide", min_mb=1), str(f))
    (tmp_path / "in").mkdir()
    assert autorules.matches(rule(action="hide", folder=str(tmp_path)), str(f))
    assert not autorules.matches(rule(action="hide", folder=str(tmp_path / "in")), str(f))
    assert not autorules.matches(autorules.Rule(r"\.sealed$", "encrypt"), str(tmp_path / "a.sealed"))


def test_compress_and_expand(tmp_path):
    d = tmp_path / "docs"
    d.mkdir()
    (d / "a.txt").write_text("one")
    said = autorules.apply([str(d)], {"auto_rules": [{"pattern": "^docs$", "action": "compress"}]})
    assert said == ["Compress docs.zip"] and zipfile.ZipFile(tmp_path / "docs.zip").namelist() == ["docs/", "docs/a.txt"] and d.exists()
    said = autorules.apply([str(tmp_path / "docs.zip")], {"auto_rules": [{"pattern": r"\.zip$", "action": "expand", "remove_original": True}]})
    assert said == ["Extract docs"] or said[0].startswith("Extract docs")
    assert not (tmp_path / "docs.zip").exists()


def test_encrypt_seals_and_opens_and_needs_the_passphrase(tmp_path):
    f = tmp_path / "secret.txt"
    f.write_text("my secret")
    rules = {"auto_rules": [{"pattern": "secret", "action": "encrypt"}]}
    said = autorules.apply([str(f)], rules, "pw")
    sealed = tmp_path / "secret.txt.sealed"
    assert said == ["Seal secret.txt.sealed"] and sealed.exists() and b"my secret" not in sealed.read_bytes()
    out = autorules.open_sealed(sealed, "pw")
    assert out.read_text() == "my secret" and out.name != "secret.txt"  # a free name beside the original
    with pytest.raises(shared_packing.DecryptError):
        autorules.open_sealed(sealed, "wrong")
    assert "failed" in autorules.apply([str(f)], rules, None)[0]  # no passphrase: nothing is written
    assert len(list(tmp_path.glob("*.sealed"))) == 1
    assert autorules.apply([str(sealed)], rules, "pw") == []  # not again on what a rule made


def test_hide_and_the_sensitive_text(tmp_path, monkeypatch):
    from rill import shell_ops

    hidden = []
    monkeypatch.setattr(shell_ops, "set_hidden", lambda p, h: hidden.append((p, h)))
    a, b = tmp_path / "a.txt", tmp_path / "card.csv"
    a.write_text("plain")
    b.write_text("number 4532 0151 1283 0366 here")
    assert autorules.apply([str(a)], {"auto_rules": [{"pattern": "a.txt", "action": "hide"}]}) == ["Hide a.txt"]
    assert hidden == [(str(a), True)]
    assert autorules.looks_sensitive(str(b)) and not autorules.looks_sensitive(str(a))
    assert autorules.apply([str(b), str(a)], {"auto_hide_sensitive": True}) == ["Hide card.csv"]
