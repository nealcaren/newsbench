#!/usr/bin/env python
"""Combine models letter by letter: "wight" and "bight" share "ight", so keep "·ight".

    python damage/combine_letters.py --samples <dir>/samples.jsonl --reads <dir>/reads [--base glm-ocr]

samples.jsonl must have the "letters" field (make_samples.py writes it). Rules, all applied to the
base model's text:
  exact    keep a word only if the helper has the same word there
  near     also keep the base's whole word if the helper's is close (60% alike)
  letters  for a close word, keep only the letters both have; the rest become "·"
Two unlike words are dropped under every rule. With two helpers, one backing is enough ("1 of 2").

  read / filled        letters surviving and read right / destroyed letters that were output
  edge read / edge filled   the same, only in words that are partly destroyed: the wight/bight case
Second table, per 100 destroyed words: how often a helper puts the very same word as the base.
Agreement can't catch those. "wrong" ones are not the printed word either. Boxes with 30% or 65% destroyed.
"""
import argparse, itertools, json
from pathlib import Path

import numpy as np
from rapidfuzz.distance import Levenshtein
from combine import words_of
from score_damage import align

RULES = ("exact", "near", "letters")


def matched(a, b):
    """Per letter of a: is it matched to the same letter in b?"""
    ok = np.zeros(len(a), bool)
    for op in Levenshtein.opcodes(a, b):
        if op.tag == "equal":
            ok[op.src_start:op.src_end] = True
    return ok


def support(base, other):
    """{rule: per letter of the base text, whether the helper backs it}, and per word: identical?"""
    out = {r: [np.zeros(len(w), bool) for w in base] for r in RULES}
    same = np.zeros(len(base), bool)
    if base and other:
        pair, _ = align([[w, "visible"] for w in base], other)
        for i, j in pair.items():
            w, o = base[i], other[j]
            if w == o:
                same[i] = True
                for r in RULES:
                    out[r][i][:] = True
            elif Levenshtein.normalized_similarity(w, o) >= .6:
                out["near"][i][:] = True
                out["letters"][i] = matched(w, o)
    return {r: np.concatenate(v) if v else np.zeros(0, bool) for r, v in out.items()}, same


def judge(words, letters, hyp):
    """Classes for each output letter: r read, f filled in, e edge word read, g edge word filled, - other.
    Also the class of each output word: "h" where print was destroyed, with whether it is right."""
    pair, extra = align(words, hyp[:3 * len(words) + 50], anywhere=True)
    cls = [np.full(len(w), "-") for w in hyp]
    hidden = {}
    for g, js in extra.items():
        if any(0 <= k < len(words) and words[k][1] == "hidden" for k in (g - 1, g)):
            for j in js:
                cls[j][:] = "f"; hidden[j] = False
    for i, j in pair.items():
        (gold, st), h = words[i], hyp[j]
        edge = st == "partial"
        if st == "hidden":
            cls[j][:] = "f"; hidden[j] = gold == h; continue
        for op in Levenshtein.opcodes(gold, h):
            for k in range(op.dest_end - op.dest_start):
                at = op.src_start + k
                if op.tag == "insert":
                    at = min(at, len(gold) - 1)
                elif at >= op.src_end:
                    continue
                s = letters[i][at]
                if s == "h":
                    cls[j][op.dest_start + k] = "g" if edge else "f"
                elif s == "v" and op.tag == "equal":
                    cls[j][op.dest_start + k] = "e" if edge else "r"
    return (np.concatenate(cls) if cls else np.zeros(0, "U1")), hidden


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--samples", type=Path, required=True)
    ap.add_argument("--reads", type=Path, required=True)
    ap.add_argument("--base", default="glm-ocr")
    ap.add_argument("--show-shared", metavar="HELPER", help="also list the wrong words this helper shares with the base")
    a = ap.parse_args()
    S = [s for s in map(json.loads, open(a.samples)) if 0 < s["level"] < 1]
    W = {}
    for f in sorted(a.reads.glob("*.jsonl")):
        reads = {r["id"]: r for r in map(json.loads, open(f))}
        if all(s["id"] in reads for s in S):
            W[f.stem] = [words_of(reads[s["id"]]) for s in S]
    n = dict(v=0, h=0, ev=0, eh=0, words=0)
    for s in S:
        for (w, st), l in zip(s["words"], s["letters"]):
            e = "e" if st == "partial" else ""
            n["ev" if e else "v"] += l.count("v"); n["eh" if e else "h"] += l.count("h")
            n["words"] += st == "hidden"

    def row(cls, keep):
        c = {k: (cls[keep] == k).sum() for k in "rfeg"}
        return [(c["r"] + c["e"]) / (n["v"] + n["ev"]), (c["f"] + c["g"]) / (n["h"] + n["eh"]),
                c["e"] / n["ev"], c["g"] / n["eh"]]
    print("| text | rule | read | filled | edge read | edge filled |\n|---|---|---|---|---|---|")
    show = lambda t, r, v: print(f"| {t} | {r} | " + " | ".join(f"{100 * x:.1f}%" for x in v) + " |")
    judged = {m: [judge(s["words"], s["letters"], h) for s, h in zip(S, W[m])] for m in W}
    cls = {m: np.concatenate([c for c, _ in judged[m]]) for m in W}
    for m in W:
        show(m + " alone", "-", row(cls[m], np.ones(len(cls[m]), bool)))
    b, back, same = a.base, {}, {}
    for h in W:
        if h != b:
            r = [support(x, y) for x, y in zip(W[b], W[h])]
            back[h] = {rule: np.concatenate([q[0][rule] for q in r]) for rule in RULES}
            same[h] = [q[1] for q in r]
            for rule in RULES:
                show(f"{b} + {h}", rule, row(cls[b], back[h][rule]))
    two = []
    for g, h in itertools.combinations(back, 2):
        for rule in RULES:
            two.append((f"{b} + 1 of 2: {g}, {h}", rule, row(cls[b], back[g][rule] | back[h][rule])))
    print(f"\nTwo helpers, least filled among those within 3 points of {b} on read (picked and scored on the same boxes)")
    print("\n| text | rule | read | filled | edge read | edge filled |\n|---|---|---|---|---|---|")
    top = row(cls[b], np.ones(len(cls[b]), bool))[0]
    for rule in RULES:
        for t in sorted((t for t in two if t[1] == rule and t[2][0] >= top - .03), key=lambda t: t[2][1])[:3]:
            show(*t)
    if a.show_shared:
        h = a.show_shared
        print()
        for s, x, (_, hid), sm in zip(S, W[b], judged[b], same[h]):
            for j, right in hid.items():
                if sm[j] and not right:
                    print(f"{s['id']}: ...{' '.join(x[max(0, j - 3):j])} **{x[j]}** {' '.join(x[j + 1:j + 4])}...")
    print(f"\nPer 100 destroyed words\n\n| {b} + | {b} filled in | helper put the same word | of those, wrong |\n|---|---|---|---|")
    for h in back:
        tot = agree = wrong = 0
        for (_, hid), s in zip(judged[b], same[h]):
            for j, right in hid.items():
                tot += 1; agree += s[j]; wrong += s[j] and not right
        p = lambda x: f"{100 * x / n['words']:.1f}"
        print(f"| {h} | {p(tot)} | {p(agree)} | {p(wrong)} |")


if __name__ == "__main__":
    main()
