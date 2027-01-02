import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from score import bow_f1, cer, fill_unread

GOLD = "buyers continue light, and ?ut little improvement in the demand"


def test_any_reading_of_an_unreadable_letter_is_right():
    for w in ("but", "out", "Out", "ut"):
        hyp = GOLD.replace("?ut", w)
        r = fill_unread(GOLD, hyp)
        assert cer(r, hyp) == 0 and bow_f1(r, hyp) == 1


def test_wrong_readings_and_same_word_elsewhere_still_count():
    for w in ("ont", ""):
        hyp = "but it was so. " + GOLD.replace("?ut", w)
        assert fill_unread(GOLD, hyp) == GOLD


def test_unreadable_last_letter():
    gold = "it was a stat\ufffd of the union"
    for w in ("state", "stat"):
        hyp = gold.replace("stat\ufffd", w)
        assert fill_unread(gold, hyp) == hyp
    assert fill_unread(gold, gold.replace("stat\ufffd", "slate")) == gold


def test_question_marks_are_left_alone():
    s = "Who are they? Ourselves [?] (?)"
    assert fill_unread(s, "anything at all") == s
