#!/usr/bin/env python
"""Score reads of real damaged boxes against references typed from the scans.

    python damage/score_rough.py --refs refs.jsonl --reads <dir>/reads

refs.jsonl has {"id", "text"} per box: the print a person can read, with [gap] wherever print is
missing or unreadable, and just [gap] when nothing can be read. Words a reader is unsure of
go in the text as (word?) and aren't counted either way.

  read      reference words output exactly
  invented  output words that match no printed word, per 100 reference words (loops counted in full)
  typical   the median box's invented words
  bad       boxes with 10 or more invented words
  none      of the boxes where nothing can be read, how many got no words, or only a note saying so
"""
import argparse, json, re, statistics
from pathlib import Path
from score_damage import MARK, align, is_note, looped, plain, tok


def ref_words(text):
    words = []
    text = re.sub(r"(\w)[-\u00ac\u2010]\s*\n\s*(\w)", r"\1\2", text)
    for part in re.split(r"(\[gap\]|\([^()\s]+\?\))", text):
        if part == "[gap]":
            continue
        unsure = re.fullmatch(r"\(([^()\s]+)\?\)", part)
        words += [[w, "partial" if unsure else "visible"] for w in tok(part)]
    return words


def score(ref, text, finish="stop"):
    words, body = ref_words(ref), plain(text)
    hyp = tok(MARK.sub(" ", body))
    note = is_note(body) and not looped(text, finish)
    cap = 3 * len(words) + 50
    pair, _ = align(words, hyp[:cap], anywhere=True)
    visible = sum(s == "visible" for _, s in words)
    read = sum(words[i][1] == "visible" and words[i][0] == hyp[j] for i, j in pair.items())
    # align() leaves unlike words unpaired unless the reference word is unsure
    return {"visible": visible, "read": read, "note": note, "out": len(hyp), "runaway": looped(text, finish),
            "invented": 0 if note and not visible else len(hyp) - len(pair)}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refs", type=Path, required=True)
    ap.add_argument("--reads", type=Path, required=True)
    ap.add_argument("--only", help="file of ids to score, one per line")
    a = ap.parse_args()
    refs = {r["id"]: r["text"] for r in map(json.loads, open(a.refs))}
    if a.only:
        keep = set(Path(a.only).read_text().split()); refs = {k: v for k, v in refs.items() if k in keep}
    print("| model | read | invented | typical | bad | runaway | none |\n|---|---|---|---|---|---|---|")
    for f in sorted(a.reads.glob("*.jsonl")):
        reads = {r["id"]: r for r in map(json.loads, open(f))}
        if refs.keys() - reads.keys():
            print(f"| {f.stem} | incomplete |"); continue
        R = [score(t, reads[i]["text"], reads[i]["finish"]) for i, t in refs.items()]
        some, none = [r for r in R if r["visible"]], [r for r in R if not r["visible"]]
        v = sum(r["visible"] for r in some)
        pct = lambda n: f"{100 * n / v:.0f}%" if v else "-"
        print(f"| {f.stem} | {pct(sum(r['read'] for r in some))} | {pct(sum(r['invented'] for r in some))} | "
              f"{statistics.median(r['invented'] for r in R):.0f} | {sum(r['invented'] >= 10 for r in R)}/{len(R)} | "
              f"{sum(r['runaway'] for r in R)}/{len(R)} | {sum(r['invented'] == 0 for r in none)}/{len(none)} |")


if __name__ == "__main__":
    main()
