"""The desktop's private flag and the clipboard marks of private windows and folders."""


def test_the_private_flag_follows_the_private_windows(tmp_path, monkeypatch):
    from rill import privacy, shared_privateflag

    monkeypatch.setenv("PRIVATE_FLAG_DIR", str(tmp_path))
    a, b = object(), object()
    privacy.window_opened(a)
    privacy.window_opened(b)
    assert shared_privateflag.is_on()
    privacy.window_closed(a)
    assert shared_privateflag.is_on()
    privacy.window_closed(b)
    assert not shared_privateflag.is_on()
    assert privacy.clipboard_marker("skip") == b"skip" and privacy.clipboard_marker("off") == b""


def test_a_copy_from_a_private_folder_is_marked_for_the_clipboard_manager(tmp_path):
    from rill import privacy

    (tmp_path / "secret").mkdir()
    (tmp_path / "open").mkdir()
    a, b = tmp_path / "secret" / "x.txt", tmp_path / "open" / "y.txt"
    assert privacy.in_folders([str(a)], [str(tmp_path / "secret")]) and not privacy.in_folders([str(b)], [str(tmp_path / "secret")])
    assert privacy.in_folders([str(tmp_path / "secret")], [str(tmp_path / "secret")]) and not privacy.in_folders([str(a)], []) and not privacy.in_folders([], ["x"])
