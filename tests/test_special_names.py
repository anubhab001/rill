"""Names with $ % & # emoji and the like: Allowed and kept as typed; the characters Windows refuses (< > : " / \\ | ? *) refused with a reason."""
from rill.addressbar import expand
from rill.names import shown_label
from rill.operations import name_problem


def test_allowed_names():
    for name in ["$HOME$ 😘.txt", "100% & #1.txt", "Привет мир.txt", "Ærø Øst Åse.txt",
                 "Žluťoučký kůň Łódź.txt", "தமிழ்நாடு.txt", "a&amp;b", "#1 'q' ;=[x]{y}~`^+,!"]:
        assert name_problem(name) is None, name


def test_refused_names():
    for name in ["a>b.txt", "a<b", 'say "hi"', "a|b", "why?", "a*b", "a:b", "a/b", "a\\b",
                 "con.txt", "LPT1", "end.", "end ", "tab\there"]:
        assert name_problem(name), name
    assert "“>”" in name_problem("a>b.txt")


def test_address_keeps_an_existing_dollar_folder(tmp_path):
    odd = tmp_path / "$dir & 😘 %PATH%"
    odd.mkdir()
    assert expand(str(odd)) == str(odd)
    assert expand("%PATH%") != "%PATH%"


def test_ampersand_shown_in_tabs_and_crumbs():
    assert shown_label("$dir & 😘") == "$dir && 😘"
