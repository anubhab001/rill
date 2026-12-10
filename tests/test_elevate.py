"""Administrator rights for one operation: the question, the setting, the arguments of the helper. Nothing here is run with real rights."""
import sys
import zipfile
from pathlib import Path

import pytest

from rill import adminui, elevate
from rill.elevate import Request


def abs_(p) -> str:
    return str(Path(p).absolute())


def test_the_question_names_what_runs_and_where(tmp_path) -> None:
    a, b, c = (abs_(tmp_path / n) for n in ("a.txt", "b.txt", "c.txt"))
    folder = str(tmp_path)
    assert elevate.describe(Request("delete", (a, b, c))) == f"Delete 3 items in {folder}"
    assert elevate.describe(Request("delete", (a,))) == f"Delete a.txt in {folder}"
    assert elevate.describe(Request("copy", (a,), "D:\\x")) == f"Copy a.txt from {folder} to D:\\x"
    assert elevate.describe(Request("move", (a, b), "D:\\x")) == f"Move 2 items from {folder} to D:\\x"
    assert elevate.describe(Request("rename", (a,), "z.txt")) == f"Rename a.txt to z.txt in {folder}"
    assert elevate.describe(Request("mkdir", (folder,), "new")) == f"Create folder new in {folder}"
    assert elevate.describe(Request("readonly", (a,), "", "on")) == f"Make a.txt in {folder} read-only"
    assert elevate.describe(Request("readonly", (a,), "", "off")).endswith("writable")
    assert elevate.describe(Request("extract", (abs_(tmp_path / "z.zip"),), folder)) == f"Extract z.zip into {folder}"


def test_a_request_goes_round_and_its_digest_follows_it(tmp_path) -> None:
    req = Request("copy", (abs_(tmp_path / "a b 'c' \"d\".txt"),), abs_(tmp_path))
    assert elevate.decode(elevate.encode(req)) == req
    other = Request("copy", req.sources, abs_(tmp_path / "other"))
    assert elevate.digest(req) != elevate.digest(other) and elevate.digest(req) == elevate.digest(req)


def test_a_request_that_is_not_well_formed_is_refused(tmp_path) -> None:
    ok = abs_(tmp_path / "a")
    bad = [Request("format", (ok,)), Request("delete", ()), Request("delete", ("relative.txt",)), Request("delete", (ok + "/../x",)),
           Request("delete", (ok + "\x00",)), Request("delete", (str(Path(ok).anchor),)), Request("copy", (ok,), "relative"),
           Request("rename", (ok,), "a/b"), Request("rename", (ok,), ".."), Request("rename", (ok,), ""), Request("mkdir", (ok, ok), "n"),
           Request("readonly", (ok,), "", "maybe"), Request("delete", tuple(abs_(tmp_path / str(k)) for k in range(elevate.MAX_ITEMS + 1)))]
    for req in bad:
        assert elevate.problem(req), req
    assert elevate.problem(Request("delete", (ok,))) == ""


def test_the_helper_needs_the_digest_of_the_request_it_received(tmp_path) -> None:
    victim = tmp_path / "keep.txt"
    victim.write_text("x")
    req = Request("delete", (abs_(victim),))
    blob = elevate.encode(req)
    assert elevate.main([blob, "0" * 64]) == elevate.EXIT_REFUSED and victim.exists()  # a wrong digest runs nothing
    swapped = elevate.encode(Request("delete", (abs_(tmp_path / "other.txt"),)))
    assert elevate.main([swapped, elevate.digest(req)]) == elevate.EXIT_REFUSED  # a request other than the one shown
    assert elevate.main(["not a request", "0" * 64]) == elevate.EXIT_REFUSED and elevate.main([]) == elevate.EXIT_REFUSED
    assert elevate.main([blob + "x" * 20000, elevate.digest(req)]) == elevate.EXIT_REFUSED
    assert elevate.main([blob, elevate.digest(req)]) == elevate.EXIT_OK and not victim.exists()


def test_the_arguments_are_a_list_without_a_shell_string(tmp_path, monkeypatch) -> None:
    name = "it's a 'name'; & calc.exe \"x\".txt"
    req = Request("delete", (abs_(tmp_path / name),))
    for frozen in (False, True):
        monkeypatch.setattr(sys, "frozen", frozen, raising=False)
        args = elevate.command(req)
        assert isinstance(args, list) and all(isinstance(a, str) for a in args)
        assert len(args) == (4 if frozen else 5) and args[-2] == elevate.encode(req) and args[-1] == elevate.digest(req)
        assert ("--elevated" in args) == frozen and ("rill.elevate" in args) == (not frozen)
        assert not any("calc.exe" in a or "Remove-Item" in a or "powershell" in a.lower() for a in args)  # the name travels only inside the encoded request


def test_where_rights_can_be_asked_for(monkeypatch) -> None:
    monkeypatch.setattr(sys, "platform", "win32")
    assert elevate.available() == (True, "")
    monkeypatch.setattr(sys, "platform", "linux")
    monkeypatch.setattr(elevate.shutil, "which", lambda n: "/usr/bin/pkexec")
    assert elevate.available() == (True, "")
    monkeypatch.setattr(elevate.shutil, "which", lambda n: None)
    ok, why = elevate.available()
    assert not ok and "pkexec" in why
    monkeypatch.setattr(sys, "platform", "darwin")
    ok, why = elevate.available()
    assert not ok and "macOS" in why
    assert elevate.run_elevated(Request("delete", ("/tmp/x",))) == elevate.EXIT_REFUSED  # nothing started where it cannot be asked


def test_each_operation_runs_in_python(tmp_path) -> None:
    f = tmp_path / "f.txt"
    f.write_text("data")
    (tmp_path / "d").mkdir()
    (tmp_path / "d" / "in.txt").write_text("in")
    dest = tmp_path / "dest"
    dest.mkdir()
    elevate.run_here(Request("copy", (abs_(f), abs_(tmp_path / "d")), abs_(dest)))
    assert (dest / "f.txt").read_text() == "data" and (dest / "d" / "in.txt").exists() and f.exists()
    with pytest.raises(FileExistsError):
        elevate.run_here(Request("copy", (abs_(f),), abs_(dest)))  # nothing is replaced
    elevate.run_here(Request("move", (abs_(dest / "f.txt"),), abs_(tmp_path / "d")))
    assert (tmp_path / "d" / "f.txt").exists() and not (dest / "f.txt").exists()
    elevate.run_here(Request("rename", (abs_(f),), "g.txt"))
    assert (tmp_path / "g.txt").exists() and not f.exists()
    elevate.run_here(Request("mkdir", (abs_(tmp_path),), "made"))
    assert (tmp_path / "made").is_dir()
    elevate.run_here(Request("readonly", (abs_(tmp_path / "g.txt"),), "", "on"))
    import os

    assert not os.access(tmp_path / "g.txt", os.W_OK)
    elevate.run_here(Request("readonly", (abs_(tmp_path / "g.txt"),), "", "off"))
    assert os.access(tmp_path / "g.txt", os.W_OK)
    elevate.run_here(Request("delete", (abs_(tmp_path / "d"), abs_(tmp_path / "g.txt"))))
    assert not (tmp_path / "d").exists() and not (tmp_path / "g.txt").exists()


def test_an_extraction_stays_inside_the_folder(tmp_path) -> None:
    good = tmp_path / "good.zip"
    with zipfile.ZipFile(good, "w") as z:
        z.writestr("a/b.txt", "x")
    out = tmp_path / "out"
    out.mkdir()
    elevate.run_here(Request("extract", (abs_(good),), abs_(out)))
    assert (out / "a" / "b.txt").read_text() == "x"
    evil = tmp_path / "evil.zip"
    with zipfile.ZipFile(evil, "w") as z:
        z.writestr("../escaped.txt", "x")
    with pytest.raises(OSError):
        elevate.run_here(Request("extract", (abs_(evil),), abs_(out)))
    assert not (tmp_path / "escaped.txt").exists()
    assert elevate.main([elevate.encode(Request("extract", (abs_(evil),), abs_(out))), elevate.digest(Request("extract", (abs_(evil),), abs_(out)))]) == elevate.EXIT_FAILED


class FakeStatus:
    def __init__(self) -> None:
        self.asked, self.rows, self.removed = [], [], []

    def ask(self, text, on_answer, **kw) -> None:
        self.asked.append((text, on_answer, kw))

    def add_row(self, row):
        self.rows.append(row)
        return row

    def remove_transfer(self, row) -> None:
        self.removed.append(row)


class FakeView:
    def __init__(self, **settings) -> None:
        self.settings, self.status, self.said = settings, FakeStatus(), []

    def setting(self, key, default=None):
        return self.settings.get(key, default)

    def say(self, text) -> None:
        self.said.append(text)

    def _redraw_after_transfer(self) -> None:
        self.said.append("redrawn")


def test_the_setting_and_the_offer(tmp_path, monkeypatch) -> None:
    from rill import options

    assert options.DEFAULTS["admin_rights"] == "ask"
    req = Request("delete", (abs_(tmp_path / "a"), abs_(tmp_path / "b"), abs_(tmp_path / "c")))
    started = []
    monkeypatch.setattr(adminui, "start", lambda view, r: started.append(r))
    monkeypatch.setattr(elevate, "available", lambda: (True, ""))
    view = FakeView()
    assert adminui.offer(view, req, "failed") is True
    text, answer, kw = view.status.asked[0]
    assert text == f"Delete 3 items in {tmp_path} as administrator" and kw["cancel_default"] is True and kw["ok"] == "As administrator"
    answer(None, False)
    answer(False, False)
    assert started == []  # Cancel runs nothing
    answer(True, False)
    assert started == [req]
    never = FakeView(admin_rights="never")
    assert adminui.offer(never, req, "Delete failed") is False and never.status.asked == [] and never.said == ["Delete failed"]
    monkeypatch.setattr(elevate, "available", lambda: (False, "Rights are missing, and pkexec is not installed to ask for them"))
    none = FakeView()
    assert adminui.offer(none, req) is False and none.status.asked == [] and "pkexec" in none.said[0]
    monkeypatch.setattr(elevate, "available", lambda: (True, ""))
    bad = FakeView()
    assert adminui.offer(bad, Request("delete", ("relative",)), "nope") is False and bad.said == ["nope"]


def test_the_row_carries_the_shield_and_a_note_follows(tmp_path, monkeypatch) -> None:
    from PySide6.QtWidgets import QApplication

    QApplication.instance() or QApplication(sys.argv)
    req = Request("delete", (abs_(tmp_path / "a"),))
    monkeypatch.setattr(elevate, "run_elevated", lambda r: elevate.EXIT_OK)
    view = FakeView()
    job = adminui.start(view, req)
    row = view.status.rows[0]
    assert row.word.text() == "administrator" and not row.badge.pixmap().isNull() and row.transfer.kind == "delete"
    job.wait(5000)
    from PySide6.QtCore import QCoreApplication

    QCoreApplication.processEvents()
    assert view.status.removed == [row]
    assert view.said[0] == f"Delete a in {tmp_path} as administrator: done".replace("Delete a in", "Delete a in") and "redrawn" in view.said
    assert [adminui.outcome(c) for c in (0, 2, 3, 1)] == ["done", "refused", "failed", "not done: the prompt was dismissed"]


def test_the_helper_is_started_by_the_program_without_a_window(tmp_path, monkeypatch) -> None:
    from rill import app

    seen = []
    monkeypatch.setattr(elevate, "main", lambda argv: seen.append(argv) or 3)
    with pytest.raises(SystemExit) as exc:
        app.main(["--elevated", "BLOB", "DIGEST"])
    assert exc.value.code == 3 and seen == [["BLOB", "DIGEST"]]
