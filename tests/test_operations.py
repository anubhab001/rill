import os
import time

from rill.operations import History, Step, Transfer, decide, free_name


def test_undo_and_redo_a_move(tmp_path):
    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("x")
    a.rename(b)
    h = History()
    h.push(Step("move", [(str(a), str(b))]))
    h.undo()
    assert a.exists() and not b.exists()
    h.redo()
    assert b.exists() and not a.exists()


def test_clash_choices(tmp_path):
    src, dest = tmp_path / "s.txt", tmp_path / "d.txt"
    src.write_text("longer text")
    dest.write_text("x")
    assert decide(src, dest, "replace") == dest
    assert decide(src, dest, "skip") is None
    assert decide(src, dest, "larger") == dest
    os.utime(src, (1, 1))
    assert decide(src, dest, "newer") is None
    assert free_name(dest).name == "d (2).txt"


def test_transfer_copies_and_keeps_both(tmp_path):
    src = tmp_path / "src"
    src.mkdir()
    (src / "f.txt").write_text("data")
    out = tmp_path / "out"
    out.mkdir()
    (out / "f.txt").write_text("old")
    results = []
    t = Transfer([str(src / "f.txt")], str(out), move=False, clash_choice="both")
    t.finished_step.connect(lambda step, text: results.append((step, text)))
    t.run()  # In this thread, for the test
    assert (out / "f (2).txt").read_text() == "data" and (out / "f.txt").read_text() == "old"
    step, text = results[0]
    assert step.kind == "copy" and text == "Copied f.txt"


def test_zip_extract_hide_and_lockers(tmp_path):
    from rill import shell_ops as ops

    folder = tmp_path / "docs"
    folder.mkdir()
    (folder / "a.txt").write_text("hello")
    from rill import tools

    z = tools.compress([str(folder)])
    assert z.name == "docs.zip"
    out = ops.extract(str(z))
    assert (out / "docs" / "a.txt").read_text() == "hello"
    f = folder / "a.txt"
    ops.set_hidden(str(f), True)
    assert ops.is_hidden(str(f)) or not f.exists()
    with open(folder / "held.txt", "w") as held:
        held.write("x")
        held.flush()
        import time

        started = time.monotonic()
        assert any(pid for pid, _ in ops.lockers(str(folder / "held.txt")))
        assert time.monotonic() - started < 5  # the Restart Manager (Windows) or /proc answers quickly; a search of every program's handles took seconds
