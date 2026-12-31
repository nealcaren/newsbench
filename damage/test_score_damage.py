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


def test_marked_transcriptions():
    from score_marked import marked_words, right
    t = "[illegible]\nHindu Poet [?]\nthe hand never de-\nceives. amaz- [?]\n[illegible] an- [?]\nother de-\n[illegible] end"
    assert marked_words(t) == [["hindu", V], ["poet", P], ["the", V], ["hand", V], ["never", V], ["deceives", V],
                               ["amaz", P], ["another", P], ["de", P], ["end", V]]
    assert marked_words("") == []
    ok = right(marked_words(t), "some hindu bard the hand newer deceives end".split())
    assert ok.tolist() == [False, True, False, True, True, False, True, True]


def test_cut_at_the_loop():
    from score_marked import before_loop
    read = lambda t: before_loop({"text": t, "finish": "length"})
    assert read("the mayor spoke " + " ".join(f"{i}." for i in range(1, 60))) == ["the", "mayor", "spoke"]
    assert read("the mayor spoke " + "of the city " * 40)[:4] == ["the", "mayor", "spoke", "of"]
    assert len(read("the mayor spoke " + "of the city " * 40)) <= 7
    assert read("on may 10, 11 and 12 the mayor spoke") == "on may 10 11 and 12 the mayor spoke".split()


def test_word_confidence():
    from confident import confidences
    toks = [["The", 0], [" may", -.1], ["or", -2], ["'s", 0], [" de", 0], ["-\n", 0], ["ceives", -1], [" us", 0]]
    got = confidences({"text": "".join(t for t, _ in toks), "tokens": toks, "finish": "stop"})
    assert [w for w, _ in got] == ["the", "mayors", "deceives", "us"]
    assert [round(p, 2) for _, p in got] == [1, .14, .37, 1]


def test_checked_text_keeps_the_look_of_the_print():
    from checked_text import checked as marked
    from score_damage import MARK, tok
    checked = lambda reader, checkers: marked(reader, checkers, "")
    r = lambda t, f="stop": {"text": t, "finish": f}
    base = "# The MAYOR's Speech\n\n\u201cWe meet to-\nday,\u201d said Mr. Jones; 1,500 came.\nZebra quilts fly."
    text, n, k = checked(r(base), [r("the mayor's speech we meet today said mr jones 1,500 came")])
    assert text == "# The MAYOR's Speech\n\n\u201cWe meet to-\nday,\u201d said Mr. Jones; 1,500 came."
    assert checked(r(base), [r("x"), r(base)])[0] == base               # any one checker is enough
    assert checked(r(base), [r("")])[0] == "" and checked(r(""), [r(base)])[0] == ""
    # half a number is another number
    assert checked(r("He paid 1,500 dollars"), [r("he paid 1 dollars")])[0] == "He paid dollars"
    # a hyphen can't reach over a hole and join two words
    assert checked(r("a well- quilted\nman came"), [r("a well man came")])[0] == "a well\nman came"
    assert marked(r("The mayor zebra quilts spoke"), [r("the mayor spoke")])[0] == "The mayor [...] spoke"
    assert checked(r("The mayor spoke. " + "of the city " * 40, "length"), [r("the mayor spoke")])[0] == "The mayor spoke."
    assert marked(r("Buy Cascara-Zebra-Quinine now"), [r("buy cascara quinine now")])[0] == "Buy Cascara-[...]-Quinine now"
    line = marked(r("[For the zebra week ending June 20]"), [r("for the week ending june 20")])[0]
    assert line == "[For the [...] week ending June 20]"
    assert tok(MARK.sub(" ", line)) == "for the week ending june 20".split()
    assert marked(r("Zebra quilts"), [r("the mayor spoke")])[0] == ""
    stars = checked(r("The mayor\n" + "***\n\n" * 270 + "spoke " + "*" * 5000), [r("the mayor spoke")])[0]
    assert stars.startswith("The mayor\n***") and "spoke" in stars and len(stars) < 60
    assert checked(r("The image shows a dark page"), [r("The image shows a dark page")])[0] == ""


def test_checked_text_holds_exactly_the_kept_words():
    import random
    import numpy as np
    from checked_text import keep_whole_numbers, placed_words, rebuild
    from score_damage import MARK, plain, tok
    rng = random.Random(3)
    bits = ["The", "mayor\u2019s", "well-known", "to-", "\u2014", "1,500", "$4.50", "\u201cYes,\u201d", "A.B.C.", "*", "caf\u00e9", "-",
            "[illegible]", "o'er", "\u0130x", "end-\u201d", "(so-", "Smith.", "-ing", "\u00acx"]
    for _ in range(3000):
        text = "".join(rng.choice(bits) + rng.choice([" ", " ", "\n", "\n\n", " \n "]) for _ in range(rng.randint(1, 14)))
        text = plain(text, join=False)
        words = placed_words(text)
        assert [w for w, _, _ in words] == tok(MARK.sub(" ", plain(text)))
        ok = np.array([rng.random() < .6 for _ in words], bool)
        keep_whole_numbers(text, words, ok)
        kept = [w for (w, _, _), k in zip(words, ok) if k]
        for gap in ("", "[...]"):
            assert tok(MARK.sub(" ", plain(rebuild(text, words, ok, gap)))) == kept, (text, ok)
