"""Files copied in a server tab: the clipboard format RillRemote (for a clipboard manager and for a paste in another tab), the private mark, and the paste that downloads. Offline: fake tabs, no server, no window, no real clipboard."""

import json
import sys
from pathlib import Path

import pytest
from PySide6.QtCore import QMimeData

from rill import privacy
from rill.remote import address, between, clip
from rill.remote.sftp import Entry


@pytest.fixture(autouse=True)
def no_old_tabs():
    between._views.clear()  # Tabs of earlier tests may still be alive
    yield
    between._views.clear()


class FakeView:
    def __init__(self, host="h.example", path="/data/photos", names=("a.jpg", "b folder", "c.txt")):
        self.loc = address.Location(host=host, user="me", port=22)
        self.path = path
        self.number = 2
        self._entries = [Entry(n, n == "b folder", 100 * (i + 1)) for i, n in enumerate(names)]
        self.token = between.register(self)
        self.downloads = []

    def download(self, entries, folder, move=False):
        self.downloads.append(([e.name for e in entries], folder, move))


def entries_named(view, *names):
    return [e for e in view._entries if e.name in names]


def test_the_note_names_the_server_the_folder_and_the_files_and_nothing_secret():
    v = FakeView()
    m = clip.mime_for(v, entries_named(v, "a.jpg", "b folder"))
    note = json.loads(bytes(m.data("RillRemote")).decode())
    assert note["address"] == address.make(v.loc, v.path) and note["names"] == ["a.jpg", "b folder"] and note["v"] == 1 and note["number"] == 2
    assert set(note) == {"v", "address", "names", "label", "number", "size"}  # No password, no key file
    assert m.text().splitlines()[0].endswith("/data/photos/a.jpg") and m.text().startswith("sftp://")
    assert not m.hasFormat("RillPrivate")


def test_a_private_window_marks_the_copy_as_any_other_copy():
    v = FakeView()
    for mode, want in (("skip", b"skip"), ("once", b"once")):
        m = clip.mime_for(v, entries_named(v, "a.jpg"), privacy.clipboard_marker(mode))
        assert bytes(m.data("RillPrivate")) == want and m.hasFormat("RillRemote")
    assert not clip.mime_for(v, entries_named(v, "a.jpg"), privacy.clipboard_marker("off")).hasFormat("RillPrivate")  # Mode off: no mark


def test_parse_accepts_its_own_note_even_zero_padded_and_refuses_the_rest():
    v = FakeView()
    m = clip.mime_for(v, entries_named(v, "a.jpg"))
    assert clip.parse(m)["names"] == ["a.jpg"]
    padded = QMimeData()
    padded.setData("RillRemote", bytes(m.data("RillRemote")) + b"\x00\x00")
    assert clip.parse(padded)["names"] == ["a.jpg"]
    assert clip.parse(None) is None and clip.parse(QMimeData()) is None
    for bad in (b"junk", b"[]", b"{}", json.dumps({"address": "sftp://x/y", "names": ["../up"]}).encode(), json.dumps({"address": "sftp://x/y", "names": []}).encode(),
                json.dumps({"address": 3, "names": ["a"]}).encode(), json.dumps({"address": "sftp://x/y", "names": ["a/b"]}).encode()):
        x = QMimeData()
        x.setData("RillRemote", bad)
        assert clip.parse(x) is None


def test_a_paste_in_a_local_folder_downloads_from_the_tab_the_files_are_in(tmp_path):
    v = FakeView()
    m = clip.mime_for(v, entries_named(v, "a.jpg", "c.txt"))
    assert clip.paste_to_local(m, str(tmp_path)) == "ok"
    assert v.downloads == [(["a.jpg", "c.txt"], str(tmp_path), False)]
    assert clip.paste_to_local(QMimeData(), str(tmp_path)) == ""  # Not a note: the caller goes on with its own clipboard


def test_the_tab_is_looked_for_by_address_so_a_moved_or_closed_tab_is_not_guessed(tmp_path):
    v = FakeView()
    m = clip.mime_for(v, entries_named(v, "a.jpg"))
    v.path = "/elsewhere"  # The tab went on to another folder
    assert clip.paste_to_local(m, str(tmp_path)) == "gone" and v.downloads == []
    other = FakeView(host="other.example")  # Another server with the same folder is not the source
    assert clip.paste_to_local(m, str(tmp_path)) == "gone" and other.downloads == []
    v.path = "/data/photos"
    assert clip.paste_to_local(m, str(tmp_path)) == "ok"
    n = clip.parse(m)
    v._entries = []  # The names are not in the listing any more
    assert clip.source_view(n) == (None, [])


def test_a_paste_in_another_server_tab_goes_through_this_computer(monkeypatch):
    v, dst = FakeView(), FakeView(host="b.example", path="/in")
    got = []
    monkeypatch.setattr(between, "to_remote", lambda src, entries, d, folder, move: got.append((src, [e.name for e in entries], d, folder, move)))
    m = clip.mime_for(v, entries_named(v, "b folder"))
    assert clip.paste_to_remote(m, dst) == "ok" and got == [(v, ["b folder"], dst, "/in", False)]
    assert clip.paste_to_remote(m, v) == "ok" and len(got) == 1  # Into its own folder: nothing to do
    assert clip.paste_to_remote(QMimeData(), dst) == ""


def test_the_two_new_texts_have_both_languages_and_the_same_parts():
    from rill import i18n

    en = i18n.english_ids()
    bn = i18n._read(i18n.shipped_dir() / "bn.yaml")[1]
    for k in ("remote_copied", "remote_paste_gone", "remote_copy_item"):
        assert k in en and k in bn and bn[k].strip()
    assert "{host}" in en["remote_paste_gone"] and "{host}" in bn["remote_paste_gone"]
