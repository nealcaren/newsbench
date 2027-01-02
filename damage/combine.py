#!/usr/bin/env python
"""Would two or three models together invent less than one? Uses saved reads only, no GPU.

    python damage/combine.py --samples <dir>/samples.jsonl --reads <dir>/reads [--refs refs.jsonl]

A combination takes one model's text and keeps a word only if at least k of n helper models put
the same word (or one within a letter or two) at the same place. Replies that describe the image,
or loop to the token limit, are emptied first. That filter alone is the "filter" row.

Combinations are picked on half of the sample boxes and reported on the other half, and on the
real boxes when --refs is given, so the numbers aren't flattered by the picking.
  read    surviving words read exactly      filled   destroyed words filled in
  blank   words left, on average, on a box with no print
  unreadable with text   real boxes with no readable print that still get words
  rough read / rough invented    the same idea on the real boxes, per 100 printed words
"""
import argparse, itertools, json
from collections import Counter
from pathlib import Path

import numpy as np
from rapidfuzz.distance import Levenshtein
from score_damage import MARK, align, is_note, looped, plain, tok
from score_rough import ref_words


COUNTS = ("blank", "unreadable with text")        # shown as numbers, not shares


def words_of(read):
    body = plain(read["text"])
    return [] if is_note(body) or looped(read["text"], read["finish"]) else tok(MARK.sub(" ", body))


def judge(words, hyp):
    """Per output word: r read, m misread, f filled in / invented, n not counted, x stray."""
    real = not any(s == "hidden" for _, s in words)
    cls = ["f" if real else "x"] * len(hyp)
    cap = 3 * len(words) + 50
    pair, extra = align(words, hyp[:cap], anywhere=True)
    for g, js in extra.items():
        near = {words[k][1] for k in (g - 1, g) if 0 <= k < len(words)}
        for j in js:
            if "hidden" in near:
                cls[j] = "f"
    for i, j in pair.items():
        w, st = words[i]
        cls[j] = "f" if st == "hidden" else "n" if st == "partial" else "r" if w == hyp[j] else "m"
    return np.array(cls, dtype="U1")


def agrees(base, other, anywhere=False):
    """Per base word: does the other read have it at the same place? With anywhere=True, a word of 3+
    letters also counts if the other read has the very same word, not matched yet, elsewhere in the
    box: docTR joins side-by-side columns into one line, so its order can differ from the base's."""
    ok = np.zeros(len(base), bool)
    if base and other:
        pair, _ = align([[w, "visible"] for w in base], other)
        for i, j in pair.items():
            ok[i] = Levenshtein.normalized_similarity(base[i], other[j]) >= .6
        if anywhere:
            left = Counter(other) - Counter(other[j] for i, j in pair.items() if ok[i])
            for i, w in enumerate(base):
                if not ok[i] and len(w) >= 3 and left[w] > 0:
                    ok[i] = True; left[w] -= 1
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--reads", type=Path, required=True)
    ap.add_argument("--refs", type=Path)
    ap.add_argument("--base", default="glm-ocr", help="model the losses are compared with")
    ap.add_argument("--focus", metavar="HELPER", help="instead of picking, show every rule for the base "
                    "with this helper, alone and beside each other one, on all boxes")
    a = ap.parse_args()
    S = [json.loads(l) for l in open(a.samples)]
    gold = {s["id"]: s["words"] for s in S}
    group = {s["id"]: ("lost" if s["level"] == 1 else "part" if s["level"] else "clean",
                       "pick" if s["box"] % 2 == 0 else "test") for s in S}
    if a.refs:
        for r in map(json.loads, open(a.refs)):
            gold[r["id"]] = ref_words(r["text"]); group[r["id"]] = ("rough", "test")
    ids = [i for i in gold]
    raw, W = {}, {}
    for f in sorted(a.reads.glob("*.jsonl")):
        reads = {r["id"]: r for r in map(json.loads, open(f))}
        if gold.keys() <= reads.keys():
            raw[f.stem] = reads; W[f.stem] = {i: words_of(reads[i]) for i in ids}
        else:
            print(f"left out {f.stem}: incomplete")
    M = list(W)
    # one long vector of words per base model, so a combination is a sum over a mask
    where = {m: np.repeat(np.arange(len(ids)), [len(W[m][i]) for i in ids]) for m in M}
    cls = {m: np.concatenate([judge(gold[i], W[m][i]) for i in ids]) for m in M}
    vote = {(b, h): np.concatenate([agrees(W[b][i], W[h][i]) for i in ids]) for b in M for h in M if b != h}
    kind = np.array([group[i][0] for i in ids]); half = np.array([group[i][1] for i in ids])
    vis = np.array([sum(s == "visible" for _, s in gold[i]) for i in ids])
    hid = np.array([sum(s == "hidden" for _, s in gold[i]) for i in ids])

    def measure(b, keep, split):
        per = lambda c: np.bincount(where[b][keep & (cls[b] == c)], minlength=len(ids))
        total = np.bincount(where[b][keep], minlength=len(ids))
        part, lost, rough = (kind == "part") & split, (kind == "lost") & split, kind == "rough"
        out = {"read": per("r")[part].sum() / vis[part].sum(),
               "filled": np.minimum(per("f"), hid)[part].sum() / hid[part].sum(),
               "blank": total[lost].mean()}
        if rough.any():
            out |= {"rough read": per("r")[rough].sum() / vis[rough].sum(),
                    "rough invented": per("f")[rough].sum() / vis[rough].sum(),
                    "unreadable with text": float((total[rough & (vis == 0)] > 0).sum())}
        return out

    pick, test, every = half == "pick", half == "test", np.ones(len(ids), bool)
    if a.focus:
        b, f = a.base, a.focus
        loose = np.concatenate([agrees(W[b][i], W[f][i], True) for i in ids])
        rows = [(f"{b} alone", np.ones(len(cls[b]), bool)), (f"+ {f}", vote[b, f]), (f"+ {f}, any place", loose)]
        for h in M:
            if h not in (b, f):
                rows += [(f"+ {h}", vote[b, h]), (f"+ {h} or {f}", vote[b, h] | vote[b, f]),
                         (f"+ {h} or {f}, any place", vote[b, h] | loose), (f"+ {h} and {f}", vote[b, h] & vote[b, f])]
        out = [(n, measure(b, k, every)) for n, k in rows]
        print("| rule | " + " | ".join(out[0][1]) + " |\n|" + "---|" * (len(out[0][1]) + 1))
        for n, r in out:
            print(f"| {n} | " + " | ".join(f"{v:.1f}" if c in COUNTS else f"{100 * v:.1f}%" for c, v in r.items()) + " |")
        return
    combos = {}
    for b in M:
        combos[(b, (), 0)] = np.ones(len(cls[b]), bool)
        for n in (1, 2, 3):
            for hs in itertools.combinations([h for h in M if h != b], n):
                votes = sum(vote[b, h].astype(int) for h in hs)
                for k in range(1, n + 1):
                    combos[(b, hs, k)] = votes >= k
    on_pick = {c: measure(c[0], keep, pick) for c, keep in combos.items()}
    name = lambda c: c[0] + (" (filter)" if not c[1] else f" if {c[2]} of {len(c[1])} agree: " + ", ".join(c[1])
                             if len(c[1]) > 1 else f" if {c[1][0]} agrees")
    show, seen = [], set()

    def add(label, c, split):
        if (c, label) not in seen:
            seen.add((c, label)); show.append((label, name(c), measure(c[0], combos[c], split)))
    for m in M:
        add("single", (m, (), 0), test)
    for h in M:
        if h != a.base:
            add("pair", (a.base, (h,), 1), test)
    ref = on_pick[(a.base, (), 0)]["read"]
    for n in (1, 2, 3):
        for loss in (.01, .03, .06):
            ok = [c for c in combos if len(c[1]) == n and on_pick[c]["read"] >= ref - loss]
            if ok:
                add(f"best of {n + 1} models, up to {loss:.0%} of print lost",
                    min(ok, key=lambda c: (on_pick[c]["filled"], -on_pick[c]["read"])), test)
    cols = list(show[0][2])
    print(f"{len(combos)} combinations tried\n\n| how chosen | rule | " + " | ".join(cols) + " |\n|" + "---|" * (len(cols) + 2))
    for label, rule, r in show:
        print(f"| {label} | {rule} | " + " | ".join(
            f"{r[c]:.1f}" if c in COUNTS else f"{100 * r[c]:.1f}%" for c in cols) + " |")


if __name__ == "__main__":
    main()
