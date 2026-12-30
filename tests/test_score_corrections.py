"""Run with `python -m pytest tests` from the repo root."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from score_corrections import Aligner, Page, Vocabulary, judge, targets

VOCAB = Vocabulary(
    "the president spoke to a large crowd in city hall on monday and people cheered "
    "resident company county september because committee of some old men were there "
    "about human natures".split(),
    names={"lincoln", "washington"})


def verdicts(gold, hyp):
    g, h = Page(gold, VOCAB), Page(hyp, VOCAB)
    find = Aligner(g.words, h.words)
    return {g.raw[i]: judge(g.words[i], find.read(i), k, VOCAB)
            for i, k in targets(g, VOCAB).items()}


MISPRINT = "The people cheered. Presldent Lincoln spoke to a large crowd."


def test_misprint_outcomes():
    def one(word):
        return verdicts(MISPRINT, MISPRINT.replace("Presldent", word))["Presldent"]
    assert one("Presldent") == "kept"
    assert one("President") == "fixed"
    assert one("Prcsldcnt") == "misread"
    assert one("") == "dropped"


def test_ordinary_misreading_is_not_a_fix():
    # A real printed word misread as a non-word is not a target at all.
    assert verdicts("The people cheered in the city hall.", "The peopie cheered in the city hall.") == {}


CUT = ("The city hall on Monday\n"
       "ompany spoke to people in the\n"
       "eptember and the large crowd of\n"
       "ommittee cheered on Monday in the\n"
       "resident Lincoln spoke in the hall")


def test_cut_edge_counts_fragments_that_are_words():
    restored = (CUT.replace("ompany", "company").replace("eptember", "September")
                .replace("resident", "President"))
    v = verdicts(CUT, restored)
    assert v == {"ompany": "fixed", "eptember": "fixed", "ommittee": "kept", "resident": "fixed"}
    assert set(verdicts(CUT, CUT).values()) == {"kept"}


def test_dictionary_word_away_from_a_cut_edge_is_not_a_target():
    text = "the large crowd cheered\nresident Lincoln spoke to people in the hall"
    assert verdicts(text, text.replace("resident", "President")) == {}


def test_reading_order_does_not_matter():
    gold = MISPRINT + "\nOn Monday some old men were there in the city hall."
    hyp = "On Monday some old men were there in the city hall.\n" + MISPRINT.replace("Presldent", "President")
    assert verdicts(gold, hyp) == {"Presldent": "fixed"}


def test_line_end_hyphens():
    page = Page("the presi-\ndent spoke\nin Sar-\nThe county", VOCAB)
    assert page.words == "the president spoke in sar the county".split()


def test_accents_and_unreadable_spots():
    assert Page("reënslave", VOCAB).words == ["reenslave"]
    text = "the people h[?]man and the large crowd"
    assert verdicts(text, text.replace("h[?]man", "human")) == {}
