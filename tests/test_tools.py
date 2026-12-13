import hashlib
import tarfile
import zipfile

import pytest

from rill import tools


def test_compress_formats_and_digest(tmp_path) -> None:
    a = tmp_path / "a.txt"
    a.write_text("hello")
    for fmt, ext in tools.formats():
        out = tools.compress([str(a)], fmt)
        assert out.name.endswith(ext)
        if fmt == "zip":
            assert zipfile.ZipFile(out).namelist() == ["a.txt"]
        elif fmt.startswith("tar") and fmt != "tar.zst":
            assert tarfile.open(out).getnames() == ["a.txt"]
        else:
            from rill import shared_archive

            assert [e.name for e in shared_archive.list_entries(out)] == ["a.txt"]
    sha = hashlib.sha256(b"hello").hexdigest()
    assert tools.digest(str(a)) == sha
    assert tools.matches(str(a), sha.upper())
    assert not tools.matches(str(a), hashlib.md5(b"other").hexdigest())


def test_search_by_checksum(tmp_path) -> None:
    from rill.search import Query, item_matcher

    a, b = tmp_path / "a.txt", tmp_path / "b.txt"
    a.write_text("one")
    b.write_text("two")
    ok = item_matcher(Query(checksum=hashlib.sha256(b"two").hexdigest()))
    assert not ok(str(a)) and ok(str(b))
