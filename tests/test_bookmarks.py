from rill import bookmarks


def test_load_missing_file_returns_empty(tmp_path):
    assert bookmarks.load(tmp_path / "bookmarks.yaml") == []


def test_add_and_load_roundtrip(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/home/user/Projects")
    bookmarks.add(path, "/home/user/Downloads")
    assert bookmarks.load(path) == ["/home/user/Projects", "/home/user/Downloads"]


def test_add_is_idempotent(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/a")
    bookmarks.add(path, "/a")
    assert bookmarks.load(path) == ["/a"]


def test_remove(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/a")
    bookmarks.add(path, "/b")
    bookmarks.remove(path, "/a")
    assert bookmarks.load(path) == ["/b"]


def test_ensure_exists_writes_a_real_file_on_first_run(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    assert not path.is_file()
    returned = bookmarks.ensure_exists(path)
    assert returned == path
    assert path.is_file()
    assert bookmarks.load(path) == []


def test_ensure_exists_does_not_overwrite_existing(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/a")
    bookmarks.ensure_exists(path)
    assert bookmarks.load(path) == ["/a"]


def test_set_and_load_color(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/a")
    bookmarks.set_color(path, "/a", "Red")
    assert bookmarks.load_colors(path) == {"/a": "Red"}


def test_set_color_none_clears_it(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/a")
    bookmarks.set_color(path, "/a", "Red")
    bookmarks.set_color(path, "/a", None)
    assert bookmarks.load_colors(path) == {}


def test_remove_bookmark_also_clears_its_color(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/a")
    bookmarks.set_color(path, "/a", "Blue")
    bookmarks.remove(path, "/a")
    assert bookmarks.load_colors(path) == {}


def test_groups_roundtrip_and_cleared_on_remove(tmp_path):
    path = tmp_path / "bookmarks.yaml"
    bookmarks.add(path, "/a")
    bookmarks.set_group(path, "/a", "Work")
    assert bookmarks.load_groups(path) == {"/a": "Work"}
    bookmarks.set_group(path, "/a", "")
    assert bookmarks.load_groups(path) == {}
    bookmarks.set_group(path, "/a", "Work")
    bookmarks.remove(path, "/a")
    assert bookmarks.load_groups(path) == {}
