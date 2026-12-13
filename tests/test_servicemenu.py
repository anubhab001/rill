"""KDE service menus read and run, custom keys applied with their clashes."""

import sys

from rill import customkeys, servicemenu
from tests.ui30 import close_window, open_window, settle

DESKTOP = """[Desktop Entry]
Type=Service
MimeType=image/*;application/pdf;
Actions=resize;show
X-KDE-Submenu=Pictures
X-KDE-Submenu[bn]=ছবি

[Desktop Action resize]
Name=Make smaller
Name[bn]=ছোট করা
Icon=zoom-out
Exec=convert %f -resize 50%% "%d/small %n"

[Desktop Action show]
Name=Show all
Exec=viewer %F
"""


def test_a_file_is_parsed_with_the_language_and_the_actions(tmp_path):
    f = tmp_path / "pics.desktop"
    f.write_text(DESKTOP, encoding="utf-8")
    m = servicemenu.load_file(f, "bn")
    assert m.submenu == "ছবি" and [a.id for a in m.actions] == ["resize", "show"]
    assert m.actions[0].name == "ছোট করা" and m.actions[1].name == "Show all"
    assert servicemenu.load_file(f, "").submenu == "Pictures"
    (tmp_path / "hidden.desktop").write_text("[Desktop Entry]\nNoDisplay=true\nMimeType=all/all\nActions=a\n[Desktop Action a]\nName=x\nExec=y\n")
    assert servicemenu.load_file(tmp_path / "hidden.desktop") is None
    assert servicemenu.load_file(tmp_path / "none.desktop") is None


def test_the_field_codes_fill_in_without_a_shell(tmp_path):
    p = ["/a b/pic one.png", "/c/two.png"]
    cmd = servicemenu.command('convert %f -resize 50%% "%d/small %n"', p)
    assert cmd == ["convert", "/a b/pic one.png", "-resize", "50%", "/a b/small pic one.png"]
    assert servicemenu.command("viewer %F", p) == ["viewer", *p]
    assert servicemenu.command("x %N | rm -rf /", ["/a/b"]) == ["x", "b", "|", "rm", "-rf", "/"]  # no shell: the bar is one more word
    assert servicemenu.command('x "unclosed', p) == []
    assert servicemenu.command("open %U", ["/tmp/a b"])[1].startswith("file:///") and "a%20b" in servicemenu.command("open %U", ["/tmp/a b"])[1]


def test_a_menu_fits_by_type(tmp_path):
    f = tmp_path / "pics.desktop"
    f.write_text(DESKTOP, encoding="utf-8")
    m = servicemenu.load_file(f)
    png, txt, folder = tmp_path / "a.png", tmp_path / "a.txt", tmp_path / "d"
    for x in (png, txt):
        x.write_bytes(b"x")
    folder.mkdir()
    assert servicemenu.applies(m, [str(png)]) and not servicemenu.applies(m, [str(txt)]) and not servicemenu.applies(m, [str(folder)])
    assert not servicemenu.applies(m, [str(png), str(txt)]) and not servicemenu.applies(m, [])
    anything = servicemenu.ServiceMenu("x", ["all/all"], "", [servicemenu.Action("a", "A", "true")])
    assert servicemenu.applies(anything, [str(txt), str(folder)])


def test_an_action_runs_a_program(tmp_path):
    out = tmp_path / "out.txt"
    code = f"import sys;open({str(out)!r},'w').write(' '.join(sys.argv[1:]))"
    assert servicemenu.run([sys.executable, "-c", code, "one"])
    for _ in range(100):
        if out.exists() and out.read_text():
            break
        __import__("time").sleep(0.05)
    assert out.read_text() == "one" and not servicemenu.run([]) and not servicemenu.run(["no-such-program-here"])


def test_the_folders_of_settings_are_read(tmp_path):
    (tmp_path / "one.desktop").write_text(DESKTOP, encoding="utf-8")
    assert [m.submenu for m in servicemenu.load_all([str(tmp_path), str(tmp_path / "missing")])][-1] == "Pictures"


def test_keys_clash_with_fixed_keys_and_each_other():
    got = customkeys.clashes({"rename": "F2", "delete": "Ctrl+Alt+E", "copy": "ctrl+alt+e", "filter": ""})
    assert "rename" in got and "copy" in got and "delete" not in got and "filter" not in got
    assert customkeys.norm("ctrl+e") == "Ctrl+E" and customkeys.norm("") == ""


def test_custom_keys_work_in_a_tab(tmp_path):
    from PySide6.QtCore import Qt
    from PySide6.QtGui import QKeySequence
    from PySide6.QtTest import QTest

    app, w = open_window(tmp_path)
    try:
        v = w._active_view()
        skipped = customkeys.apply(v, {"filter": "Ctrl+Alt+J", "refresh": "F2", "nonsense": "Ctrl+Alt+K"})
        assert sorted(skipped) == ["nonsense", "refresh"] and len(v._custom_shortcuts) == 1
        assert v._custom_shortcuts[0].key() == QKeySequence("Ctrl+Alt+J")
        v._custom_shortcuts[0].activated.emit()
        assert v._filter_bar.isVisible() or v._filter_bar.edit is not None
        customkeys.apply(v, {})
        assert v._custom_shortcuts == []
        dlg = customkeys.KeyDialog({}, lambda k, val: None, w)
        assert set(dlg._edits) == set(customkeys.COMMANDS)
        dlg.close()
        settle(app, 3)
    finally:
        close_window(w)
