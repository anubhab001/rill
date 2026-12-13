"""Search inside files: modes, types, skip lists, archives through temporary expansion, saved searches, and the window."""

import threading
import zipfile

from rill import contentsearch as cs


def make_tree(root):
    (root / "a.txt").write_text("alpha\nBeta line\ngamma")
    (root / "b.py").write_text("print('beta')\n")
    (root / "c.bin").write_bytes(b"\x00\x01beta\x00")
    (root / "d.log").write_text("beta in a log")
    (root / ".git").mkdir()
    (root / ".git" / "x.txt").write_text("beta hidden")
    (root / "sub").mkdir()
    (root / "sub" / "e.txt").write_text("nothing\nbeta again")
    with zipfile.ZipFile(root / "pack.zip", "w") as z:
        z.writestr("in.txt", "inside beta here")
        z.writestr("in.exe", "beta binary-ish")
        z.writestr("deep/more.md", "no match\nand beta")
    return root


def found(spec):
    return sorted((Path_name(h.where()), h.line) for h in cs.search(spec))


def Path_name(w):
    return w.replace("\\", "/").split("/")[-1]


def test_line_matchers_and_validity():
    assert cs.line_matcher("", "plain") is None
    assert cs.line_matcher("Beta", "plain")("a beta b") and not cs.line_matcher("Beta", "plain", True)("a beta b")
    assert cs.line_matcher("b*a", "wildcard")("beta") and not cs.line_matcher("b?a", "wildcard")("beta")
    assert cs.line_matcher(r"^\d+$", "regex")("123") and not cs.line_matcher(r"^\d+$", "regex")("12a")
    assert cs.line_matcher("(", "regex")("anything") is False and not cs.valid("(", "regex") and cs.valid("(", "plain")


def test_types_skips_and_binary_files(tmp_path):
    make_tree(tmp_path)
    spec = cs.Spec("beta", str(tmp_path), types=["txt", "py"], archives=False)
    assert found(spec) == [("a.txt", 2), ("b.py", 1), ("e.txt", 2)]  # no .git, no .bin, no .log
    assert found(cs.Spec("beta", str(tmp_path), types=["*"], archives=False, skip_types=["py", "log"])) == [("a.txt", 2), ("e.txt", 2)]
    assert found(cs.Spec("beta", str(tmp_path), types=["txt"], archives=False, skip_folders=["sub", ".git"])) == [("a.txt", 2)]
    assert found(cs.Spec("beta", str(tmp_path), types=["txt"], archives=False, skip_folders=[], max_mb=0)) == []  # larger than the size set
    assert found(cs.Spec("", str(tmp_path))) == [] and found(cs.Spec("beta", str(tmp_path / "none"))) == []


def test_archives_are_searched_through_a_temporary_expansion(tmp_path):
    make_tree(tmp_path)
    spec = cs.Spec("beta", str(tmp_path), types=["txt", "md"], archives=True)
    hits = list(cs.search(spec))
    inside = sorted((h.member, h.line) for h in hits if h.member)
    assert inside == [("deep/more.md", 2), ("in.txt", 1)]  # not in.exe
    assert all(h.path.endswith("pack.zip") for h in hits if h.member) and "!" in [h for h in hits if h.member][0].where()
    import tempfile
    from pathlib import Path

    assert not any(p.name.startswith("archive-browse-") for p in Path(tempfile.gettempdir()).iterdir() if p.is_dir() and p.stat().st_mtime > __import__("time").time() - 60)  # the expansion is removed
    assert not [h for h in cs.search(cs.Spec("beta", str(tmp_path), types=["txt"], archives=False)) if h.member]


def test_stop_and_the_cap(tmp_path, monkeypatch):
    make_tree(tmp_path)
    stop = threading.Event()
    stop.set()
    assert list(cs.search(cs.Spec("beta", str(tmp_path)), stop)) == []
    monkeypatch.setattr(cs, "MAX_HITS", 2)
    assert len(list(cs.search(cs.Spec("beta", str(tmp_path), types=["*"])))) == 2


def test_saved_searches(tmp_path):
    spec = cs.Spec("beta", str(tmp_path), "regex", True, ["md"], False)
    store = cs.save_search({}, "mine", spec)
    store = cs.save_search(store, "  ", spec)
    assert list(store) == ["mine"] and cs.load_search(store, "mine") == spec
    assert cs.load_search(store, "none") is None and cs.load_search(None, "x") is None
    assert cs.delete_search(store, "mine") == {}
    assert cs.Spec.from_dict({"text": "x", "unknown": 1}).text == "x"


def test_the_window_searches_and_saves(tmp_path):
    from PySide6.QtWidgets import QApplication

    make_tree(tmp_path)
    QApplication.instance() or QApplication([])
    kept = {}
    shown = []
    dlg = cs.ContentSearchDialog(str(tmp_path), {}, lambda k, v: kept.update({k: v}), shown.append)
    dlg.text.setText("beta")
    dlg.types.setText("txt py")
    dlg.archives.setChecked(False)
    dlg.start()
    dlg.worker.wait(10000)
    for _ in range(50):
        QApplication.processEvents()
    assert dlg.results.topLevelItemCount() == 3
    dlg._open(dlg.results.topLevelItem(0))
    assert shown and shown[0].endswith("a.txt")
    dlg.text.setText("(")
    dlg.mode.setCurrentIndex(dlg.mode.findData("regex"))
    dlg.start()
    assert dlg.results.topLevelItemCount() == 3 and dlg.status.text()  # not valid: nothing runs
    dlg.close()
