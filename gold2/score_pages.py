#!/usr/bin/env python3
"""NewsBench 2.0: each reader's word errors on the checked pages.

    python3 gold2/score_pages.py --page <page dir> --answers <answers.jsonl> --key <key.txt>
    ... --by-page     a line a page too
    ... --filled      also the footnote: how often a reader wrote something where the print can't be read

The score is the share of words a reader got wrong: in each box, the words it lacks or the words it has too many,
whichever is more, wherever they stand, over the words in print. Lower is better. Print in bad shape counts like this:
  readable, however smudged    scored like any other print
  partly readable (?ut)        the letters that can be read count; anything passes for the ?, and so does leaving it out
  not readable at all          left out of the score, for and against every reader
A word split at a line end isn't an error, and neither is another order. Fractions are never scored.

The footnote (--filled, off by default) is no part of the score. It counts only places a person looked at and called
unreadable. Most boxes have nothing to settle, so nobody opens them; they are reported as not looked at, and are never
taken as clean. Where all three readers make up the same words, no one is asked, so the counts are a minimum.
"""
import argparse, re, sys
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent.parent))
from boxes_for_types import NAMES, boxes, inputs
from compare import key
from score import fill_unread

LETTER = "\ufffd"                                           # an unreadable letter, also at the end of a word
PAD = "aaa bbb ccc"                                         # the same neighbours on both sides, for fill_unread
words = lambda text: [k for k in (key(w) for w in text.split()) if k]


def letters(text, options):
    """Each ? a person typed for a letter, as LETTER. One that ends a word is a question mark if a reader has it too."""
    def last(m):
        return m[0] if any(re.search(re.escape(m[1]) + r"\W*\?", o, re.I) for o in options) else m[1] + LETTER * len(m[2])
    return re.sub(r"(\w)(\?+)(?!\w|\?)", last, re.sub(r"\?(?=[\w?]*\w)", LETTER, text))


def right(place, read):
    """the words of a place as this reader should have them: an unreadable letter is whatever it wrote"""
    text = letters(place["text"], place["options"])
    if LETTER not in text:
        return words(text)
    return words(fill_unread(f"{PAD} {text} {PAD}", f"{PAD} {read} {PAD}"))[3:-3]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    inputs(ap); ap.add_argument("--by-page", action="store_true"); ap.add_argument("--filled", action="store_true")
    a = ap.parse_args()
    readers = list(NAMES.values())
    size, wrong, left, closed, filled, lettered, blank, part = Counter(), defaultdict(Counter), 0, 0, Counter(), Counter(), 0, 0
    for box, page, looked, places in boxes(a):
        if places is None:
            left += 1; continue
        closed += not looked
        gold, read = {m: Counter() for m in readers}, {m: Counter() for m in readers}
        for x in places:
            if isinstance(x, str):
                size[page] += len(words(x)); continue
            if x["unreadable"]:
                blank += 1
                for m in readers: filled[m] += bool(words(x["reads"].get(m, "")))
                continue
            size[page] += len(words(x["text"])); some = LETTER in letters(x["text"], x["options"]); part += some
            for m in readers:
                r = x["reads"].get(m, ""); g = right(x, r)
                lettered[m] += some and len("".join(g)) > len("".join(words(x["text"])))
                gold[m].update(g); read[m].update(g if "".join(g) == "".join(words(r)) else words(r))      # split or joined only
        for m in readers:
            wrong[page][m] += max(sum((gold[m] - read[m]).values()), sum((read[m] - gold[m]).values()))
    line = lambda name, n, w: print(name.ljust(12), f"{n:7,}", *(f"{100 * w[m] / max(1, n):12.2f}" for m in readers))
    print("word errors, % (lower is better)\n" + "".ljust(12), "  words", *(m.rjust(12) for m in readers))
    if a.by_page:
        for p in size: line(p, size[p], wrong[p])
    line("all", sum(size.values()), sum(wrong.values(), Counter()))
    if left: print(left, "boxes with questions left, not scored")
    if a.filled:
        print(f"\nFootnote, not part of the score: print that can't be read\n{'':29}", *(m.rjust(12) for m in readers))
        print(f"wrote words there, of {blank:<7}", *(str(filled[m]).rjust(12) for m in readers))
        print(f"gave the ? letters, of {part:<6}", *(str(lettered[m]).rjust(12) for m in readers))
        print(closed, "boxes had nothing to settle and weren't looked at, so they aren't in these counts.")


if __name__ == "__main__":
    main()
