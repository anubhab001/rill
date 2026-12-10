"""Language files by id: every Bengali id is one of English's, and the screen's English words find their Bengali through the id."""

from rill import i18n


def test_bengali_ids_and_lookup() -> None:
    en = i18n.english_ids()
    bn = i18n._read(i18n.shipped_dir() / "bn.yaml")[1]
    assert en and set(bn) <= set(en)
    i18n.use("bn")
    try:
        assert i18n.t(en["file"]) == bn["file"] == i18n.tid("file")
        assert i18n.tid("no_such_id") == "no_such_id"
    finally:
        i18n.use(i18n.BASE)
    assert list(i18n.languages(None)) == ["en-US", "bn"]


def test_unspecified_found_in_any_language(tmp_path) -> None:
    import os

    from rill.operations import UNSPECIFIED
    from rill.search import Query, item_matcher

    plain, private = tmp_path / "a.txt", tmp_path / "b.txt"
    plain.write_text("x")
    private.write_text("y")
    os.utime(private, (UNSPECIFIED, UNSPECIFIED))  # as a private window writes it
    for typed in ("(Unspecified)", "unspecified", "(অনির্দিষ্ট)", "অনির্দিষ্ট"):
        ok = item_matcher(Query(text=typed))
        assert ok(str(private)) and not ok(str(plain)), typed


def test_i18n_module_is_the_shared_one():
    from pathlib import Path

    shared = Path(__file__).resolve().parents[2] / "shared" / "i18n.py"
    if not shared.is_file():
        return
    ours = Path(__file__).resolve().parents[1] / "rill" / "i18n.py"
    assert shared.read_text(encoding="utf-8") == ours.read_text(encoding="utf-8")
