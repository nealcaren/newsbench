#!/usr/bin/env python3
"""Each main reader's word errors on the patches a checker has finished.

    python3 gold2/tally.py --dir <dir> --page <page dir> --answers <answers.jsonl>

answers.jsonl has a line a patch: {"id": ..., "data": {"spots": ..., "check": ...}}, as the page saves them. The text a
person chose or typed is right; places in settled.json are right as settled. A reader's errors in a box are the
words it lacks or the words it has too many, whichever is more, wherever they stand, so two columns read in another
order aren't errors, and neither is a word split at a line end (hyphens.json). The last three numbers are what place-by-place edit distance adds: mostly order. Places that
can't be read, and places with a fraction, are left out. Agreed words count as right for all three, so an error they
share goes unseen. Prints "id words", errors for glm-ocr, qwen-plain and paddleocr-vl, and their order numbers, then
how many spot-check passages with a planted error had that word changed back, and how many without one were changed.
"""
import argparse, json
from collections import Counter
from pathlib import Path

from compare import MAIN, key
from fourth import put

words = lambda text: [k for k in (key(w) for w in text.split()) if k]


def distance(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return row[-1]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--answers", required=True, type=Path)
    a = ap.parse_args()
    load = lambda p: json.loads(p.read_text()) if p.exists() else {}
    data, keys, settled = load(a.page / "data.json"), load(a.dir / "key.json"), load(a.page / "settled.json") | load(a.page / "order.json")
    hyphens = load(a.page / "hyphens.json")       # one word or two: formatting, right for every reader
    settled |= hyphens
    fractions = load(a.page / "fractions.json")   # never scored
    pages = (a.page / "pages.json").exists()
    got = {}
    for l in a.answers.read_text().splitlines():
        if "{" in l:
            r = json.loads(l[l.index("{"):]); got[r["id"]] = r.get("data", r)
    shown = caught = touched = clean = other = 0
    print("id", "words", *MAIN, *(m + "-order" for m in MAIN))
    for d in put(data, load(a.page / "fourth.json")):
        ans = got.get(d["id"])
        asks = [x for x in d["text"] if "q" in x and x["q"] not in settled and x["q"] not in fractions]
        if not ans and pages and not asks:
            ans = {"spots": {}}   # full pages: a box with nothing to settle is never opened
        if not ans or not (ans.get("marked") or pages):
            continue
        n, wrong, k = 0, dict.fromkeys(MAIN, 0), keys[d["id"]]
        gold, read = Counter(), {m: Counter() for m in MAIN}
        for x in d["text"]:
            if "t" in x:
                n += len(words(x["t"])); continue
            if x["q"] in fractions:
                continue
            s = ans["spots"].get(x["q"]) or ({"text": x["o"][settled[x["q"]]]} if x["q"] in settled else None)
            if s is None:
                break
            if s.get("unreadable"):
                continue
            right = words(s["text"]); n += len(right); gold.update(right)
            for o in k["spots"][x["q"]]["options"] if "agreed" not in x else [{"text": x["o"][x["agreed"]], "readers": MAIN}]:
                for m in o["readers"]:
                    if m in wrong and x["q"] in hyphens:
                        read[m].update(right)
                    elif m in wrong:
                        wrong[m] += distance(right, words(o["text"])); read[m].update(words(o["text"]))
        else:
            free = [max(sum((gold - read[m]).values()), sum((read[m] - gold).values())) for m in MAIN]
            print(d["id"], n, *free, *(w - f for w, f in zip(wrong.values(), free)))
            c = ans.get("check")
            if d["check"] and c:
                p = k.get("planted")
                if p:
                    shown += 1
                    caught += c["text"].split().count(p["was"]) > d["check"]["t"].split().count(p["was"])
                    other += c["text"] != d["check"]["t"]
                else:
                    clean += 1; touched += c["text"] != d["check"]["t"]
    print(f"planted errors shown {shown}, put right {caught}, passage changed in any way {other}; passages without one {clean}, changed {touched}")


if __name__ == "__main__":
    main()
