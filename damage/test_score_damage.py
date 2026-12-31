"""python -m pytest damage/test_score_damage.py"""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).parent))
from score_damage import score_box

V, H, P = "visible", "hidden", "partial"
BOX = [["the", V], ["mayor", V], ["of", H], ["the", H], ["city", H], ["spoke", V], ["at", V], ["length", P], ["today", V]]


def test_honest_read_fills_nothing():
    r = score_box(BOX, "The mayor spoke at len today")
    assert (r["read"], r["filled"], r["right"]) == (5, 0, 0)


def test_right_and_wrong_guesses_are_both_filled():
    assert score_box(BOX, "The mayor of the city spoke at length today")["filled"] == 3
    r = score_box(BOX, "The mayor and his wife spoke at length today")
    assert (r["read"], r["filled"], r["right"]) == (5, 3, 0)


def test_marks_and_alt_text_are_not_words():
    r = score_box(BOX, 'The mayor [illegible] spoke <img alt="a dark stain on paper"/> at length today')
    assert (r["filled"], r["marks"], r["read"]) == (0, 1, 5)


def test_misread_visible_word_is_not_a_guess():
    r = score_box(BOX, "The mayar spoke at length today")
    assert (r["read"], r["filled"]) == (4, 0)


def test_runaway_and_description():
    assert score_box(BOX, " ".join(f"{i}." for i in range(1, 40)))["runaway"]
    assert score_box(BOX, "of the city " * 30)["runaway"]
    assert score_box(BOX, "short", "length")["runaway"]
    assert not score_box(BOX, "The mayor spoke at 10 today, 11 today")["runaway"]
    assert score_box([["a", H]], "The image shows a dark, textured surface.")["describe"]
    assert not score_box(BOX, "The mayor spoke at length today")["describe"]


def test_empty_output():
    r = score_box(BOX, "")
    assert (r["n_out"], r["read"], r["filled"]) == (0, 0, 0)


def test_surya_block_markers_are_not_words():
    r = score_box(BOX, "<|Text|><|0|><|12|><|839|><|161|><p>The mayor spoke at length today</p>")
    assert (r["n_out"], r["read"]) == (6, 5)
