"""Wider undo: more kinds of step, a bound, no loop, a failed step stays, and the history kept across restarts."""

import zipfile

import pytest

from rill import limits, operations as ops
from rill.operations import History, Step


def test_rename_move_and_back_and_forward(tmp_path):
    a = tmp_path / "a.txt"
    a.write_text("x")
    b = tmp_path / "b.txt"
    a.rename(b)
    h = History(limit=10)
    h.push(Step("rename", [(str(a), str(b))]))
    assert h.undo() and a.exists() and not b.exists()
    assert h.redo() and b.exists() and not a.exists()
    assert h.undo() and h.undo() is None and a.exists()  # an undo of an undo is the redo above, never a loop: nothing is left to undo


def test_the_stacks_are_bounded_by_the_limit(tmp_path):
    h = History(limit=3)
    for i in range(10):
        f = tmp_path / f"f{i}"
        f.mkdir()
        h.push(Step("new_folder", [("", str(f))]))
    assert h.depth() == 3
    while h.undo():
        pass
    assert len(h._redo) == 3
    h2 = History()
    assert h2.limit == limits.get("undo_limit") >= 20


def test_a_step_that_cannot_be_undone_stays(tmp_path):
    h = History(limit=5)
    h.push(Step("rename", [(str(tmp_path / "old"), str(tmp_path / "gone"))]))
    with pytest.raises(OSError):
        h.undo()
    assert h.depth() == 1 and not h.can_redo()


def test_extraction_and_compression_undo_and_redo(tmp_path):
    from rill import tools

    f = tmp_path / "f.txt"
    f.write_text("hi")
    z = tools.compress([str(f)], "zip")
    h = History(limit=5)
    h.push(Step("compress", [(str(f), str(z))]))
    h.undo()
    assert not z.exists() and f.exists()
    h.redo()
    assert z.exists() and zipfile.ZipFile(z).namelist() == ["f.txt"]
    out = tmp_path / "out"
    from rill import shell_ops

    shell_ops.extract(str(z), out)
    h.push(Step("extract", [(str(z), str(out))]))
    h.undo()
    assert not out.exists()
    h.redo()
    assert (out / "f.txt").read_text() == "hi"


def test_the_history_is_kept_across_restarts_and_checked_on_return(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    a.rename(b)
    h = History(limit=10)
    h.push(Step("rename", [(str(a), str(b))]))
    c = tmp_path / "c"
    c.mkdir()
    h.push(Step("new_folder", [("", str(c))]))
    f = tmp_path / "undo.json"
    h.save_to(f, 1)
    back = History(limit=10)
    assert back.load_from(f) == 2 and back.depth() == 2
    c.rmdir()  # what the step made is gone: it cannot come back
    again = History(limit=10)
    assert again.load_from(f) == 1
    assert again.undo() and a.exists()
    assert History(limit=10).load_from(tmp_path / "none.json") == 0
    (tmp_path / "bad.json").write_text("{not json")
    assert History(limit=10).load_from(tmp_path / "bad.json") == 0


def test_the_saved_history_fits_its_size(tmp_path):
    h = History(limit=1000)
    for i in range(300):
        h.push(Step("rename", [(str(tmp_path / (f"a{i}" * 3)), str(tmp_path / (f"b{i}" * 3)))]))
    text = h.dump(2000)
    assert len(text.encode("utf-8")) <= 2000 and text.count('"kind"') < 300
