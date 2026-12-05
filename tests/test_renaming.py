"""Renaming many names at once."""

from rill.renaming import Rule, new_names


def test_replace_first_last_all() -> None:
    names = ["a-b-c.txt"]
    assert new_names(names, Rule(find="-", replace="_")) == ["a_b_c.txt"]
    assert new_names(names, Rule(find="-", replace="_", which="first")) == ["a_b-c.txt"]
    assert new_names(names, Rule(find="-", replace="_", which="last")) == ["a-b_c.txt"]


def test_regex_case_numbering() -> None:
    assert new_names(["IMG_0042.jpg"], Rule(find=r"IMG_(\d+)", replace=r"photo \1", regex=True)) == ["photo 0042.jpg"]
    assert new_names(["Report.PDF"], Rule(letters="lower", part="both")) == ["report.pdf"]
    assert new_names(["x.txt", "y.txt"], Rule(numbering="before", start=1, digits=3, separator="-")) == ["001-x.txt", "002-y.txt"]
    assert new_names(["notes.md"], Rule(prefix="old ", suffix=" v2")) == ["old notes v2.md"]
