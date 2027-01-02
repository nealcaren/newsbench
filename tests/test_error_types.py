import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import error_types as T


def kinds_of(gold, read, areas=()):
    return [(e["type"], e["print"], e["read"]) for e in T.sort_errors(gold, read, areas)[0]]


LEAD, TAIL = "the people of this city were ", " to hear the news of the day"


def test_types():
    for printed, read, want in [("wiliing", "willing", "typo fixed"), ("pleased", "pleascd", "non-word"), ("glad", "sad", "real word"),
                                ("1881", "1831", "number"), ("glad", "", "skipped")]:
        assert kinds_of(LEAD + printed + TAIL, LEAD + read + TAIL)[0][0] == want, printed


def test_fractions_are_left_out():
    assert kinds_of(LEAD + "at 10 3/4c" + TAIL, LEAD + "at 10½c" + TAIL) == []


def test_line_end_hyphen_is_joined():
    assert kinds_of("the people were will-\ning to hear the news", "the people were willing to hear the news") == []


def test_cut_edge():
    gold = "ompany was formed in the city\nof Boston by the men"
    (e,), _ = T.sort_errors(gold, "company was formed in the city\nof Boston by the men", [(1, 2, "cut", "left")])
    assert (e["type"], e["kind"]) == ("filled in", "cut")


def test_rewrite():
    gold = "we will be in a better position to act wisely next year than we are today"
    assert T.rewrites(gold, gold.replace("act wisely next year", "read the papers"))[0][:2] == ("act wisely next year", "read the papers")
