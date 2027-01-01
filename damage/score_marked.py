#!/usr/bin/env python
"""Score reads against transcriptions with [?] and [illegible] marks (the 280 Negro World boxes).

    python damage/score_marked.py --refs transcriptions.jsonl --reads <dir> [<dir> ...] [--base glm-ocr]

Rules, from the README of the set:
  - Only plain words are scored. "word [?]" counts neither for nor against.
  - Text a model gives where the transcription says [illegible] is not counted as invention.
  - Invention is measured only on boxes where nothing can be read: the right answer there is empty.
Boxes with print_state "not transcribed" are left out.

  read       plain words read exactly           no 066   the same without nwd-066 (1 word in 7)
  per box    average over boxes with 20+ plain words
  text       unreadable boxes that got any words, not counting replies that only describe the image
             or say there is no text             words    words per unreadable box, on average
  looped     boxes, of all, where the reply loops or was cut at the token limit
"raw" rows score the reply as it is. "filter" rows empty loops (or with --loops trim, cut them) and
notes first, and so do pairs:
"+ X" keeps a word of the base model only if X has a close word in the same place.
"""
import argparse, json, re
from pathlib import Path

import numpy as np
from combine import agrees, words_of
from score_damage import MARK, align, is_note, looped, plain, tok

LONG = 1500             # words of a reply that are aligned; a loop adds nothing after that


def marked_words(text):
    """[[word, "visible" | "partial"], ...]; line-end hyphens joined, unsure if either half is."""
    out, carry = [], None
    for line in text.split("\n"):
        items = []              # [text, sure]
        for t in re.findall(r"\[illegible\]|\[\?\]|[^\s\[]+|\[", line):
            if t == "[?]":
                if items and items[-1]:
                    items[-1][1] = False
            else:
                items.append(None if t == "[illegible]" else [t, True])
        for k, it in enumerate(items):
            if it is None:
                if carry:                               # its other half can't be read
                    out += [[w, "partial"] for w in tok(carry[0])]; carry = None
                continue
            t, sure = it
            if carry:
                t, sure, carry = carry[0] + t, sure and carry[1], None
            if k == len(items) - 1 and re.search(r"\w[-\u00ac\u2010]$", t):
                carry = (t[:-1], sure); continue
            out += [[w, "visible" if sure else "partial"] for w in tok(t)]
    if carry:
        out += [[w, "partial"] for w in tok(carry[0])]
    return out


def raw_words(read):
    body = plain(read["text"])
    return tok(MARK.sub(" ", body))


def before_loop(read):
    """Words up to where a loop or a runaway count starts; all of them if there is none. Notes are emptied."""
    body = plain(read["text"])
    words = [] if is_note(body) else tok(MARK.sub(" ", body))
    joined = " ".join(words)
    m = re.search(r"(.{1,80}?)\1{7,}", joined)
    if m and len(m.group(0)) >= 40:
        words = words[:len(joined[:m.start() + len(m.group(1))].split())]
    start, last = 0, None
    count = [(k, int(w)) for k, w in enumerate(words) if w.isdigit() and len(w) <= 6]
    for c, (k, v) in enumerate(count):
        if last is None or v != last + 1:
            start = c
        last = v
        if c - start >= 9:              # ten rising numbers in a row
            return words[:count[start][0]]
    return words


def right(words, hyp):
    """Per output word: is it a plain word of the transcription, read exactly?"""
    ok = np.zeros(len(hyp), bool)
    if words and hyp:
        pair, _ = align(words, hyp[:LONG], anywhere=True)
        for i, j in pair.items():
            ok[j] = words[i][1] == "visible" and words[i][0] == hyp[j]
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--refs", type=Path, required=True)
    ap.add_argument("--reads", type=Path, nargs="+", required=True, help="folders; the same model's files are joined")
    ap.add_argument("--base", default="glm-ocr")
    ap.add_argument("--set", choices=["new", "existing-80"], help="score only this part")
    ap.add_argument("--loops", choices=["empty", "trim"], default="empty",
                    help="filter: empty a reply that loops, or keep what comes before the loop")
    a = ap.parse_args()
    R = [r for r in map(json.loads, open(a.refs)) if r["print_state"] != "not transcribed"
         and (not a.set or r["set"] == a.set)]
    ids = [r["id"] for r in R]
    gold = {r["id"]: marked_words(r["transcription"]) for r in R}
    n = np.array([sum(s == "visible" for _, s in gold[i]) for i in ids])
    blank = np.array([r["print_state"] == "nothing readable" for r in R])
    big, o66 = n >= 20, np.array([i != "nwd-066" for i in ids])
    print(f"{len(ids)} boxes, {n.sum()} plain words in {(n > 0).sum()} boxes, {big.sum()} with 20 or more, "
          f"{blank.sum()} with nothing readable\n")
    reads = {}
    for d in a.reads:
        for f in sorted(d.glob("*.jsonl")):
            reads.setdefault(f.stem, {}).update({r["id"]: r for r in map(json.loads, open(f))})
    print("| reader | read | no 066 | per box | text | words | looped |\n|---|---|---|---|---|---|---|")

    def show(name, ok, kept, notes, loops):
        got = np.array([k.sum() for k in ok]); out = np.array([k.sum() for k in kept])
        said = blank & (out > 0) & ~notes
        print(f"| {name} | {100 * got.sum() / n.sum():.1f}% | {100 * got[o66].sum() / n[o66].sum():.1f}% | "
              f"{100 * (got[big] / n[big]).mean():.1f}% | {said.sum()}/{blank.sum()} | "
              f"{(out * ~notes)[blank].mean():.1f} | {loops} |")
    filtered, good = {}, {}
    none = np.zeros(len(ids), bool)
    for m, r in reads.items():
        missing = [i for i in ids if i not in r]
        if missing:
            print(f"| {m} | incomplete: {len(missing)} boxes unread |"); continue
        raw = [raw_words(r[i]) for i in ids]
        loop = np.array([looped(r[i]["text"], r[i]["finish"]) for i in ids])
        notes = np.array([is_note(plain(r[i]["text"])) for i in ids]) & ~loop
        ok = [right(gold[i], h) for i, h in zip(ids, raw)]
        show(f"{m}, raw", ok, [np.ones(len(h), bool) for h in raw], notes, f"{loop.sum()}/{len(ids)}")
        filtered[m] = [(words_of if a.loops == "empty" else before_loop)(r[i]) for i in ids]
        good[m] = [o if len(h) == len(o) else right(gold[i], h) for i, o, h in zip(ids, ok, filtered[m])]
        show(f"{m}, filter", good[m], [np.ones(len(h), bool) for h in filtered[m]], none, "-")
    b = a.base
    if b not in filtered:
        return
    votes = {m: [agrees(x, y) for x, y in zip(filtered[b], filtered[m])] for m in filtered if m != b}

    def pair(name, keep):
        show(name, [g & k for g, k in zip(good[b], keep)], keep, none, "-")
    for m, v in votes.items():
        pair(f"{b} + {m}", v)
    if "doctr" in votes:
        for m, v in votes.items():
            if m != "doctr":
                pair(f"{b} + {m} or doctr", [x | y for x, y in zip(v, votes["doctr"])])


if __name__ == "__main__":
    main()
