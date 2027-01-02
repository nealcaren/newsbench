#!/usr/bin/env python3
"""The checked boxes as gold text and each reader's text, for error_types.py --checked.

    python3 gold2/boxes_for_types.py --page <page dir> --answers <answers.jsonl> --key <key.txt> --out boxes.jsonl

key.txt has a line a box, "<box id>: s1=gq/p s2=...": which readers gave which option, in the order of the options
(g GLM-OCR, q Qwen3.5, p PaddleOCR-VL). A place answered by a person is the gold as answered; one settled by rule
(long s, split words, order) is the gold as settled, and each reader keeps what it read. Places with a fraction, places
that can't be read and places not answered yet are left out of both sides, with boxes that have none answered. Agreed
text is the gold for all three, so a mistake they share goes unseen. Boxes with nothing to settle count as agreed.
"""
import argparse, json
from pathlib import Path

from fourth import put

NAMES = dict(g="glm-ocr", q="qwen-plain", p="paddleocr-vl")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for x in ("page", "answers", "key", "out"):
        ap.add_argument("--" + x, required=True, type=Path)
    ap.add_argument("--fixes", type=Path, help="corrected gold, {place id: text}")
    a = ap.parse_args()
    load = lambda f: json.loads((a.page / f).read_text()) if (a.page / f).exists() else {}
    rule = load("settled.json") | load("order.json") | load("hyphens.json"); fractions = load("fractions.json")
    fixes = json.loads(a.fixes.read_text()) if a.fixes else {}
    key, got = {}, {}
    for l in a.key.read_text().splitlines():
        box, rest = l.split(": ")
        for z in rest.split():
            s, v = z.split("="); key[f"{box}-{s}"] = v.split("/")
    for l in a.answers.read_text().splitlines():
        if "{" in l:
            r = json.loads(l[l.index("{"):])
            if "id" in r: got[r["id"]] = r.get("data", r).get("spots") or {}
    begun = {i.rsplit("-b", 1)[0] for i, s in got.items() if s}
    n = out = 0
    with a.out.open("w") as f:
        for d in put(load("data.json"), load("fourth.json")):
            page = d["id"].rsplit("-b", 1)[0]
            if page not in begun: continue
            asks = [x for x in d["text"] if "q" in x and x["q"] not in rule and x["q"] not in fractions]
            spots = got.get(d["id"], {})
            if asks and not all(x["q"] in spots for x in asks): out += 1; continue
            gold, read = [], {m: [] for m in NAMES}
            for x in d["text"]:
                if "agreed" in x:
                    key[x["q"]] = ["gqp" if n == x["agreed"] else "" for n in range(len(x["o"]))]
                if "t" in x:
                    gold.append(x["t"]); [r.append(x["t"]) for r in read.values()]; continue
                s = spots.get(x["q"]) or ({"text": x["o"][rule[x["q"]]]} if rule.get(x["q"]) is not None else None)
                if x["q"] in fractions or s is None or s.get("unreadable") or x["q"] not in key: continue
                gold.append(fixes.get(x["q"], s["text"]))
                for o, who in zip(x["o"], key[x["q"]]):
                    for m in who:
                        if m in read: read[m].append(o)
            n += 1
            f.write(json.dumps({"id": d["id"], "page": page, "gold": " ".join(gold), "reads": {NAMES[m]: " ".join(r) for m, r in read.items()}}, ensure_ascii=False) + "\n")
    print(n, "boxes written,", out, "not finished yet")


if __name__ == "__main__":
    main()
