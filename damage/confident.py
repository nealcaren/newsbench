#!/usr/bin/env python
"""Keep only the words a model was sure of, as new read files the scorers can use.

    python damage/confident.py <reads>/glm-ocr@p.jsonl --out <reads> --keep .5 .7 .9

Needs reads made with run_boxes.py --logprobs. A word's confidence is that of its least sure token.
Writes <out>/<model>@conf50.jsonl and so on. Loops and notes are emptied before the cut.
"""
import argparse, json, math, re
from pathlib import Path

from combine import words_of


def confidences(read):
    """[(word, lowest token probability)] for the words the scorers would see."""
    text, prob = "", []
    for t, lp in read["tokens"]:
        text += t; prob += [math.exp(lp)] * len(t)
    # same letters as tok(): lower case, apostrophes gone
    keep = [k for k, c in enumerate(text) if c not in "'\u2019" and len(c.lower()) == 1]
    flat = "".join(text[k].lower() for k in keep)
    out, at = [], 0
    for w in words_of(read):
        m = re.compile(r"(?:[-\u00ac\u2010]\s*\n\s*)?".join(map(re.escape, w))).search(flat, at)
        if not m:
            out.append((w, None)); continue     # changed by clean-up: confidence unknown
        out.append((w, min(prob[keep[k]] for k in range(m.start(), m.end()))))
        at = m.end()
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("reads", type=Path)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--keep", type=float, nargs="+", default=[.3, .5, .7, .8, .9, .95])
    a = ap.parse_args()
    rows = [json.loads(l) for l in open(a.reads)]
    conf = [confidences(r) for r in rows]
    unknown = sum(p is None for c in conf for _, p in c)
    print(f"{sum(map(len, conf))} words, {unknown} without a confidence (dropped)")
    for t in a.keep:
        name = f"{a.reads.stem.split('@')[0]}@conf{round(100 * t)}"
        with open(a.out / f"{name}.jsonl", "w") as fh:
            for r, c in zip(rows, conf):
                fh.write(json.dumps({"id": r["id"], "finish": "stop",
                                     "text": " ".join(w for w, p in c if p is not None and p >= t)}) + "\n")


if __name__ == "__main__":
    main()
