"""The copies of shared/ in the package, the guarded extraction, the limits, the post-quantum rule, and that nothing is imported from outside the package."""

import json
import re
import zipfile
from pathlib import Path

import pytest

from rill import limits, shared_archive, shared_pq, shell_ops, theme

PKG = Path(__file__).resolve().parent.parent / "rill"
SHARED = PKG.parent.parent / "shared"
COPIES = {"archive.py": "shared_archive.py", "packing.py": "shared_packing.py", "limits.py": "shared_limits.py", "transfers.py": "shared_transfers.py",
          "privateflag.py": "shared_privateflag.py", "pq.py": "shared_pq.py", "notify.py": "shared_notify.py", "i18n.py": "i18n.py"}


@pytest.mark.parametrize("src,copy", COPIES.items())
def test_the_module_is_the_shared_one(src, copy):
    if not (SHARED / src).is_file():
        pytest.skip("only the tool's copy is here")
    assert (SHARED / src).read_text(encoding="utf-8") == (PKG / copy).read_text(encoding="utf-8")


def test_the_theme_data_is_the_shared_one():
    if not (SHARED / "themes").is_dir():
        pytest.skip("only the tool's copy is here")
    for f in (SHARED / "themes").iterdir():
        assert f.read_bytes() == (PKG / "assets" / "themes" / f.name).read_bytes()


def test_the_package_imports_nothing_from_shared_at_run_time():
    for p in PKG.rglob("*.py"):
        text = p.read_text(encoding="utf-8")
        assert not re.search(r"^\s*(from|import)\s+shared\b", text, re.M), p.name
        assert "../shared" not in text and "'shared'" not in text


def test_the_palettes_come_from_the_shared_file():
    data = json.loads((PKG / "assets" / "themes" / "palettes.json").read_text(encoding="utf-8"))
    assert theme.THEME_CORNERS == data["corners"] and theme.TAB_CHIP == data["chip"]
    assert set(data["themes"]) == set(theme.THEMES)
    assert theme._colors("Marble")["window"] == tuple(data["themes"]["Marble"]["window"])


def test_an_extraction_that_escapes_is_refused(tmp_path):
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../escaped.txt", "x")
    with pytest.raises(shared_archive.ArchiveError):
        shell_ops.extract(str(evil), tmp_path / "out")
    assert not (tmp_path / "escaped.txt").exists()


def test_a_bomb_is_stopped_by_the_number_of_members(tmp_path, monkeypatch):
    z = tmp_path / "many.zip"
    with zipfile.ZipFile(z, "w") as f:
        for i in range(30):
            f.writestr(f"f{i}.txt", "x")
    monkeypatch.setattr(shell_ops, "archive_limits", lambda: shared_archive.Limits(max_files=10))
    with pytest.raises(shared_archive.ArchiveError):
        shell_ops.extract(str(z), tmp_path / "out")
    assert not any((tmp_path / "out").glob("*")) if (tmp_path / "out").exists() else True


def test_an_archive_name_loses_all_of_its_ending(tmp_path):
    src = tmp_path / "data.tar.gz"
    assert shell_ops._stem(src.name) == "data" and shell_ops._stem("a.zip") == "a" and shell_ops._stem("b.7z") == "b"
    from rill import tools

    a = tmp_path / "a.txt"
    a.write_text("hi")
    z, t, x = tools.compress([str(a)], "zip"), tools.compress([str(a)], "tar.gz"), tmp_path / "plain.txt"
    x.write_text("no")
    assert shell_ops.is_archive(str(z)) and shell_ops.is_archive(str(t)) and not shell_ops.is_archive(str(x))


def test_limits_are_a_number_or_auto():
    s = {"undo_limit": 7, "archive_max_gb": "auto"}
    lim = limits.Limits(s)
    lim.update(limits.Context(ram_free_mb=4096, disk_free_mb=20480))
    assert lim.get("undo_limit") == 7 and lim.mode("undo_limit") == "set"
    assert lim.get("archive_max_gb") == 10 and lim.mode("archive_max_gb") == "auto"
    lim.update(limits.Context(ram_free_mb=100, disk_free_mb=500))
    assert lim.get("archive_max_gb") == 1
    assert limits.valid("undo_limit", "auto") and limits.valid("undo_limit", 50) and not limits.valid("undo_limit", 0) and not limits.valid("undo_limit", True)


def test_the_post_quantum_gate_warns_once_and_refuses_on_request():
    seen, said = set(), []
    shared_pq.gate("http://example.org/a", False, said.append, seen)
    shared_pq.gate("http://example.org/b", False, said.append, seen)
    assert said == [shared_pq.WARNINGS["none"]]
    with pytest.raises(shared_pq.PQRequired):
        shared_pq.gate("http://example.org/a", True)
    assert shared_pq.gate("http://localhost/a", True).ok


def test_the_web_save_refuses_a_plain_address_when_required(tmp_path, monkeypatch):
    from rill import web

    monkeypatch.setattr(web, "_require_pq", lambda: True)
    got = []
    w = web.WebSave(["http://example.org/a.pdf"], str(tmp_path))
    w.done.connect(got.append)
    w.run()
    assert got and "refused" in got[0] and not list(tmp_path.iterdir())


def test_a_browsed_archive_is_unpacked_once_and_old_ones_are_purged(tmp_path, monkeypatch):
    import os
    import tempfile
    import time

    monkeypatch.setattr(tempfile, "tempdir", str(tmp_path))
    z = tmp_path / "a.zip"
    with zipfile.ZipFile(z, "w") as f:
        f.writestr("in.txt", "x")
        f.writestr("deep/in2.txt", "y")
    first = shell_ops.browse_archive(str(z))
    assert (first / "in.txt").read_text() == "x" and (first / "deep" / "in2.txt").exists()
    assert shell_ops.browse_archive(str(z)) == first
    old = first.parent
    os.utime(old, (time.time() - 5 * 86400,) * 2)
    other = tmp_path / "b.zip"
    with zipfile.ZipFile(other, "w") as f:
        f.writestr("q.txt", "q")
    shell_ops.browse_archive(str(other))
    assert not old.exists()


def test_a_link_is_looked_at_before_it_is_downloaded(tmp_path, monkeypatch):
    from rill import web

    asked = []

    class R:
        status = 200
        headers = {"content-type": "application/pdf", "content-length": str(300 << 20)}

        def read(self, n):
            return b"%PDF"

        def close(self):
            pass

    monkeypatch.setattr(web, "opener", lambda url, h: (asked.append(url), R())[1])
    monkeypatch.setattr(web, "_require_pq", lambda: False)
    monkeypatch.setattr(web, "peek_limit_mb", lambda: 200)
    got = []
    w = web.WebSave(["https://localhost/big.pdf"], str(tmp_path))
    w.done.connect(got.append)
    w.run()
    assert asked == ["https://localhost/big.pdf"] and "too large" in got[0] and not list(tmp_path.iterdir())
