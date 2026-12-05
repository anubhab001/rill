from rill.names import describe_choice as d


def test_counts_by_kind():
    assert d(["Invoice.pdf"], []) == "1 PDF file"
    assert d(["a.png", "b.png"], []) == "2 PNG files"
    assert d(["a.pdf", "b.pdf", "c.pdf"], []) == "3 PDF files"
    assert d(["a.pdf", "b.png"], []) == "2 files (1 PDF, 1 PNG)"
    assert d(["a.pdf", "b.png"], ["X"]) == "2 files (1 PDF, 1 PNG), 1 folder"
    assert d(["1.pdf", "2.pdf", "3.pdf", "4.pdf", "a.png", "b.png", "c.png", "x.txt", "y.doc"], []) == \
        "9 files (4 PDF, 3 PNG, 1 DOC, 1 other)"
    assert d(["README"], []) == "1 file"


def test_names_and_plain():
    assert d(["Invoice.pdf"], [], names_up_to=1) == "1 file (Invoice.pdf)"
    assert d(["a.pdf", "b.png"], [], names_up_to=1) == "2 files (1 PDF, 1 PNG)"
    assert d(["a.pdf", "b.png"], [], by_type=False) == "2 files"
