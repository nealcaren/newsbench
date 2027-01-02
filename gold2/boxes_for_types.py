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


def inputs(ap):
    for x in ("page", "answers", "key"):
        ap.add_argument("--" + x, required=True, type=Path)
    ap.add_argument("--fixes", type=Path, help="corrected gold, {place id: text}")


def boxes(a):
    """(box id, page id, looked, places) for every box of the pages a person has started. places is None if the box has
    questions left, else a list of agreed text and of {"q", "text", "options", "unreadable", "rule", "reads"}. looked is
    False for a box that had nothing to settle, which nobody opened."""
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
    for d in put(load("data.json"), load("fourth.json")):
        page = d["id"].rsplit("-b", 1)[0]
        if page not in begun: continue
        asks = [x for x in d["text"] if "q" in x and x["q"] not in rule and x["q"] not in fractions]
        spots, out = got.get(d["id"], {}), []
        if asks and not all(x["q"] in spots for x in asks):
            yield d["id"], page, bool(spots), None; continue
        for x in d["text"]:
            if "t" in x:
                out.append(x["t"]); continue
            who = ["gqp" if n == x["agreed"] else "" for n in range(len(x["o"]))] if "agreed" in x else key.get(x["q"])
            s = spots.get(x["q"]) or ({"text": x["o"][rule[x["q"]]]} if rule.get(x["q"]) is not None else None)
            if x["q"] in fractions or s is None: continue
            if who is None: raise SystemExit(f"{a.key} doesn't say who read what at {x['q']}")
            reads = {NAMES[m]: o for o, w in zip(x["o"], who) for m in w if m in NAMES}
            out.append(dict(q=x["q"], text=fixes.get(x["q"], s["text"]), options=x["o"], unreadable=bool(s.get("unreadable")), rule=x["q"] not in spots, reads=reads))
        yield d["id"], page, bool(spots), out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    inputs(ap); ap.add_argument("--out", required=True, type=Path)
    a = ap.parse_args(); n = out = 0
    with a.out.open("w") as f:
        for box, page, _, places in boxes(a):
            if places is None: out += 1; continue
            places = [x for x in places if isinstance(x, str) or not x["unreadable"]]; n += 1
            line = lambda m: " ".join(x if isinstance(x, str) else x["text"] if m is None else x["reads"].get(m, "") for x in places)
            f.write(json.dumps({"id": box, "page": page, "gold": line(None), "reads": {m: line(m) for m in NAMES.values()}}, ensure_ascii=False) + "\n")
    print(n, "boxes written,", out, "not finished yet")


if __name__ == "__main__":
    main()
