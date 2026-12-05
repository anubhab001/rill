"""The search's ways of matching names."""

from rill.search import Query, matcher


def m(text, name, **kw):
    return matcher(Query(text, **kw))(name)


def test_contains_ignores_case_and_spaces() -> None:
    assert m("baa dum", "Baadum.txt")
    assert m("baadum", "baa dum.txt")
    assert not m("baa dum", "baa dum.txt", ignore_spaces=False, case=True) is False


def test_start_wildcard_regex() -> None:
    assert m("rep", "report.pdf", match="start")
    assert not m("port", "report.pdf", match="start")
    assert m("re?ort*", "report.pdf", match="wildcard")
    assert m(r"^\d{4}-", "2026-notes.md", match="regex")
    assert not m("(", "a(b", match="regex")  # an invalid expression matches nothing


def test_case() -> None:
    assert not m("README", "readme.md", case=True)
    assert m("README", "readme.md")


def test_filters_size_type(tmp_path) -> None:
    from rill.search import item_matcher

    big = tmp_path / "big.pdf"; big.write_bytes(b"x" * 5000)
    small = tmp_path / "small.txt"; small.write_bytes(b"x" * 10)
    ok = item_matcher(Query(min_size=1000))
    assert ok(str(big)) and not ok(str(small))
    ok = item_matcher(Query(types="pdf"))
    assert ok(str(big)) and not ok(str(small))
    ok = item_matcher(Query(text="sma", within_days=1))
    assert ok(str(small)) and not ok(str(big))
