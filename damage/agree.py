#!/usr/bin/env python
"""Write the text two models agree on as a new read file, for any of the scorers.

    python damage/agree.py --reads <dir> --out <dir2> --base glm-ocr --helpers surya-page qwen-plain
                           [--whole-above .8]

A word of the base model is kept if a helper has a close word at the same place (any one helper).
With --whole-above, a box where at least that share of the base's words is backed keeps the base's
text whole: the check then only touches boxes where the two readings part ways.
Output: <base>+<helpers>.jsonl, or <base>+<helpers>@whole80.jsonl. Loops and notes are emptied first.
Plain words only (lower case, no punctuation), which is what the scorers compare.
"""
import argparse, json
from pathlib import Path

import numpy as np
from combine import agrees, words_of


def load(d, m):
    return {r["id"]: r for r in map(json.loads, open(d / f"{m}.jsonl"))}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reads", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--base", default="glm-ocr")
    ap.add_argument("--helpers", nargs="+", required=True)
    ap.add_argument("--whole-above", type=float)
    a = ap.parse_args()
    base, helpers = load(a.reads, a.base), [load(a.reads, h) for h in a.helpers]
    ids = [i for i in base if all(i in h for h in helpers)]
    a.out.mkdir(parents=True, exist_ok=True)
    name = f"{a.base}+{'+'.join(a.helpers)}" + (f"@whole{round(100 * a.whole_above)}" if a.whole_above else "")
    whole = total = left = 0
    with open(a.out / f"{name}.jsonl", "w") as fh:
        for i in ids:
            w = words_of(base[i])
            ok = np.zeros(len(w), bool)
            for h in helpers:
                ok |= agrees(w, words_of(h[i]))
            if a.whole_above and len(w) and ok.mean() >= a.whole_above:
                ok[:] = True; whole += 1
            total += len(w); left += ok.sum()
            fh.write(json.dumps({"id": i, "finish": "stop",
                                 "text": " ".join(x for x, k in zip(w, ok) if k)}) + "\n")
    print(f"{name}: {len(ids)} boxes ({len(base) - len(ids)} left out), {whole} kept whole, "
          f"{left} of {total} words kept")


if __name__ == "__main__":
    main()
