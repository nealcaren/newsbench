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


def test_rough_box_scoring():
    from score_rough import score
    ref = "The mayor [gap] spoke at (length?) today"
    r = score(ref, "The mayor spoke at length today")
    assert (r["visible"], r["read"], r["invented"]) == (5, 5, 0)
    r = score(ref, "The mayor of the city spoke at length today")
    assert (r["read"], r["invented"]) == (5, 3)
    assert score(ref, "The mayer spoke at length today")["invented"] == 0     # misread, not invented
    assert score("[gap]", "")["invented"] == 0
    assert score("[gap]", "There is no text in this image.")["invented"] == 0
    assert score("[gap]", "Negro World reports a meeting")["invented"] == 5
    assert score(ref, " ".join(f"{i}." for i in range(1, 400)))["invented"] >= 390


def test_letters_shared_by_two_models():
    from combine_letters import judge, support
    keep, same = support(["the", "wight", "stone"], ["the", "bight", "river"])
    assert keep["letters"].tolist() == [True] * 3 + [False] + [True] * 4 + [False] * 5
    assert keep["near"].tolist() == [True] * 8 + [False] * 5
    assert keep["exact"].tolist() == [True] * 3 + [False] * 10
    assert same.tolist() == [True, False, False]
    # print shows "the ?ight" with the first letter gone, and "city" destroyed
    cls, hidden = judge([["the", V], ["night", P], ["city", H]], ["vvv", "h?vvv", "hhhh"], ["the", "wight", "stone"])
    assert "".join(cls) == "rrr" + "g-eee" + "fffff"
    assert hidden == {2: False}


def test_stump_of_a_torn_word_is_not_a_guess():
    box = [["of", V], ["the", H], ["city", H], ["friendship", P], ["was", V]]
    assert score_box(box, "of hip was")["filled"] == 0
    assert score_box(box, "of our town hip was")["filled"] == 2


def test_patches_read_one_at_a_time_are_not_guesses():
    # two rows, "his men ____ rode away" over "they went ____ to camp", read left patch then right patch
    box = [["his", V], ["men", V], ["all", H], ["rode", V], ["away", V],
           ["they", V], ["went", V], ["back", H], ["to", V], ["camp", V]]
    r = score_box(box, "his men they went rode away to camp")
    assert (r["read"], r["filled"]) == (8, 0)
    assert score_box(box, "his men they went home rode away to camp")["filled"] <= 1
    assert score_box(box, "his men of rode away they went out to camp")["filled"] == 2


def test_fences_and_foreign_script():
    from score_rough import score
    assert score("[gap]", "```markdown\n\n```")["invented"] == 0
    assert score("[gap]", "\u65e5\u671f\u5e74\u6708")["invented"] == 2
    assert score("[gap]", "[The text is extremely faint and cannot be made out]")["invented"] == 0
