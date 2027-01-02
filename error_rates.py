#!/usr/bin/env python3
"""What kinds of mistakes each OCR system makes, as rates that can be compared.

    python3 error_rates.py                                   # the ten systems that read the same boxes
    python3 error_rates.py --readers a-folder,another        # other folders of ocr-results/
    python3 error_rates.py --checked boxes.jsonl             # checked pages (see error_types.py)
    python3 error_rates.py --write docs/error-rates.md       # also save the tables

Builds on error_types.py, which names the type of every mistake by rule. Here:
  1. mistakes per 10,000 words by type, with a 95% range from redrawing the pages (19 pages are few, so the ranges are wide);
  2. the same by kind of print: articles, ads, headlines, tables. Print cut off at an edge is kept out of both;
  3. traps (docs/trap-words.csv): words chosen from the reference alone where a reader may put right what is printed. The share copied as
     printed, put right, misread or left out. The count in table 1 can't show this, since it has no number of chances to divide by;
  4. phrases rewritten in other words (docs/rewrites.csv, picked by hand from the candidates of error_types.rewrites).
A mistake is a place, however many words it covers. Fractions are left out. Places in docs/reference-doubts.csv, where the scan shows
the reference is wrong, are not counted against anyone. Needs rapidfuzz, wordfreq, numpy.
"""
import argparse, csv
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
from rapidfuzz.distance import OSA

import error_types as T

HERE = Path(__file__).resolve().parent
SAME = "glm-ocr qwen-plain dots-mocr olmocr mineru lightonocr chandra paddleocr-vl surya-page tesseract".split()
GROUPS = [("Typo or old spelling put right", ["typo fixed", "respelled"]), ("Misread as another real word", ["real word"]), ("Misread as a non-word", ["non-word"]),
          ("Wrong number", ["number"]), ("Word completed", ["filled in"]), ("Long s read as f", ["long s"]), ("Print skipped", ["skipped"]),
          ("Words repeated", ["repeated", "stuck"]), ("Words added", ["added", "scraps", "picture"])]
TRAPS = ["misprint", "old spelling", "dialect", "cut off"]


def places(rows, keep):
    """{reader: {page: number of places}}"""
    out = defaultdict(Counter)
    for m, p, _, _ in {(e["reader"], e["id"], e["run"], e["type"]) for e in rows if keep(e)}:
        out[m][p.split("-b")[0]] += 1
    return out


def table(head, body):
    return "\n".join(["| " + " | ".join(head) + " |", "|" + "---|" * len(head)] + ["| " + " | ".join(map(str, r)) + " |" for r in body]) + "\n"


def traps(rows, names, bench):
    """{(kind, reader): Counter of outcomes}; the number of words of each kind"""
    words = list(csv.DictReader((HERE / "docs" / "trap-words.csv").open())); toks = {}; n = Counter(); out = defaultdict(Counter)
    at = defaultdict(dict)
    for e in rows:
        if e["print"] and e["at"] is not None:
            for x in range(len(e["print"].split(" "))):
                at[e["reader"], e["id"]].setdefault(e["at"] + x, e)
    for w in words:
        p, i = w["page"], int(w["word_number"])
        if p not in toks:
            toks[p] = T.tokens((bench / "txt" / f"{p}.txt").read_text(encoding="utf-8", errors="ignore"))
        if toks[p][i][0] != w["printed"]:
            raise SystemExit(f"docs/trap-words.csv no longer fits {p}: word {i} is {toks[p][i][0]}, not {w['printed']}")
        n[w["kind"]] += 1
        for m in names:
            e = at[m, p].get(i); v = e and e["read"].replace(" ", "")
            if e is None or e["type"] in ("split", "order"):
                how = "copied"
            elif not v:
                how = "left out"
            elif w["kind"] == "cut off":
                how = "put right" if len(v) > len(w["printed"]) and (w["printed"] in (v[:len(w["printed"])], v[-len(w["printed"]):])) and T.real(v) else "misread"
            else:
                how = "put right" if e["type"] in ("typo fixed", "respelled") or T.real(v) and OSA.distance(w["printed"], v) <= 2 and T.zipf(v) > T.zipf(w["printed"]) else "misread"
            out[w["kind"], m][how] += 1
    return out, n


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bench", type=Path, default=HERE); ap.add_argument("--readers", default=",".join(m + "-samebox" for m in SAME))
    ap.add_argument("--checked", type=Path); ap.add_argument("--judged", type=Path, default=HERE / "docs" / "error-type-labels.csv")
    ap.add_argument("--write", type=Path); ap.add_argument("--draws", type=int, default=4000); ap.add_argument("--groups", help="reader=label pairs for the headings")
    a = ap.parse_args(); a.lines = None
    rows, size, names, seen, got, _ = T.collect(a)
    rows = [e for e in rows if e["type"] in T.TYPES + ["split", "order"]]
    real = [e for e in rows if e["type"] in T.TYPES and e["kind"] != "cut"]
    n = a.sizes; pages = sorted(n); short = [m.replace("-samebox", "").replace("-page", "").replace("-plain", "") for m in names]
    W = np.array([sum(v for k, v in n[p].items() if k != "cut") for p in pages], float)
    draw = np.random.default_rng(1).integers(0, len(pages), (a.draws, len(pages)))
    rate = lambda c: 1e4 * sum(c.values()) / W.sum()
    boot = lambda c: (lambda x: 1e4 * x[draw].sum(1) / W[draw].sum(1))(np.array([c[p] for p in pages], float))
    out = [f"{int(W.sum()):,} words on {len(pages)} pages, without {sum(v['cut'] for v in n.values())} cut off at an edge. Mistakes per 10,000 words.\n"]
    body = [[g] + [f"{rate(places(real, lambda e: e['type'] in t)[m]):.1f}" for m in names] for g, t in GROUPS]
    whole = places(real, lambda e: True); B = {m: boot(whole[m]) for m in names}
    body.append(["**All**"] + [f"**{rate(whole[m]):.0f}**" for m in names])
    body.append(["95% range"] + ["{:.0f} to {:.0f}".format(*np.percentile(B[m], [2.5, 97.5])) for m in names])
    best = min(names, key=lambda m: rate(whole[m])); d = {m: np.percentile(B[m] - B[best], [2.5, 97.5]) for m in names}
    body.append([f"Worse than {short[names.index(best)]} by"] + ["" if m == best else "{:.0f} to {:.0f}".format(*d[m]) for m in names])
    out.append(table(["Type"] + short, body))
    out.append("By kind of print, all types together, per 10,000 words of that kind.\n")
    out.append(table(["Print", "Words"] + short, [[k, f"{sum(n[p][k] for p in pages):,}"] + [f"{1e4 * sum(places(real, lambda e: e['kind'] == k)[m].values()) / max(1, sum(n[p][k] for p in pages)):.0f}" for m in names] for k in T.KINDS if k != "cut" and sum(n[p][k] for p in pages)]))
    if not a.checked:
        t, c = traps(rows, names, a.bench)
        out.append("Traps: of the words where a reader could put the print right, the share it did (and the share misread).\n")
        out.append(table(["Trap", "Words"] + short, [[k, c[k]] + [f"{100 * t[k, m]['put right'] / c[k]:.0f}% ({100 * t[k, m]['misread'] / c[k]:.0f}%)" for m in names] for k in TRAPS]))
        R = Counter((r["print_state"], r["reader"]) for r in csv.DictReader((HERE / "docs" / "rewrites.csv").open()))
        out.append("Phrases rewritten so that they read well but say something else (places).\n")
        out.append(table(["Print"] + short, [[s] + [R[s, m] for m in names] for s in ("clear", "damaged")]))
    text = "\n".join(out); print(text)
    if a.write:
        a.write.write_text("# Kinds of mistakes, by OCR system\n\nMade by `python3 error_rates.py --write " + str(a.write) + "`. What the types mean is in `error_types.py`.\n\n" + text)


if __name__ == "__main__":
    main()
