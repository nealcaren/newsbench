"""python3 -m pytest gold2/test_score_pages.py   (needs fill_unread from score.py)"""
import json, sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
import score_pages
from score_pages import LETTER, letters, right

place = lambda text, *options: dict(text=text, options=list(options))


def test_any_letter_or_none_passes_where_it_cannot_be_read():
    for text, reads in (("?ut", ["but", "cut", "ut"]), ("stat?", ["state", "stat"]), ("Al?o", ["Also", "Alo"])):
        for r in reads:
            assert right(place(text, *reads), r) == [r.lower()]


def test_the_letters_that_can_be_read_still_count():
    assert right(place("?ut", "bat", "but"), "bat") != ["bat"]
    assert right(place("1?TH", "16TH", "10TH"), "15H") != ["15h"]


def test_a_question_mark_stays_one():
    assert letters("gossips?", ["gossips?", "gos sips?"]) == "gossips?"
    assert letters("an?", ["an", "and"]) == "an" + LETTER


def test_unreadable_print_is_left_out_and_counted_only_in_the_footnote(tmp_path, capsys, monkeypatch):
    data = [dict(id="p1-b01", text=[{"t": "one two"}, {"q": "p1-b01-s1", "o": ["made up", ""]}, {"q": "p1-b01-s2", "o": ["three", "thrcc"]}]),
            dict(id="p1-b02", text=[{"t": "four five"}])]
    (tmp_path / "data.json").write_text(json.dumps(data))
    (tmp_path / "key.txt").write_text("p1-b01: s1=gq/p s2=g/qp\n")
    (tmp_path / "a.jsonl").write_text(json.dumps(dict(id="p1-b01", data=dict(spots={"p1-b01-s1": dict(unreadable=True, text=""), "p1-b01-s2": dict(pick=0, text="three")}))))
    argv = ["x", "--page", str(tmp_path), "--answers", str(tmp_path / "a.jsonl"), "--key", str(tmp_path / "key.txt")]
    monkeypatch.setattr(sys, "argv", argv); score_pages.main(); out = capsys.readouterr().out
    assert out.splitlines()[-1].split() == ["all", "5", "0.00", "20.00", "20.00"] and "Footnote" not in out
    monkeypatch.setattr(sys, "argv", argv + ["--filled"]); score_pages.main(); out = capsys.readouterr().out
    assert "of 1             " in out and out.splitlines()[-3].split()[-3:] == ["1", "1", "0"] and "1 boxes had nothing" in out
