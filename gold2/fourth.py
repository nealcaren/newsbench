#!/usr/bin/env python3
"""Ask about words all three readers agree on where the print looks like a misprint they put right.

    python3 gold2/fourth.py <page dir> <places.tsv>

places.tsv has a line a place, from two old-style readers (docTR, Tesseract) that read the same non-word, each looked at
on the scan first: box id, the agreed word, what is printed, the agreed words around it with the word in [ ], and its
rectangles as fractions of the box picture, "l,t,r,b" with ";" between two. Writes <page>/fourth.json,
{"<box id>": [{"q", "i", "at", "n", "o", "y", "b"}]}: split text i of the box at character at, n long. The page does that
when it loads, so data.json stays as it was and removing fourth.json takes the questions away again. Saved answers are
kept under their own place ids ("-x1", ...), which no other place uses. The order of the two options is random.
"""
import json, random, re, sys
from pathlib import Path


def put(data, fourth):
    """data.json with the extra places in it, as the page shows them"""
    for d in data:
        for e in sorted(fourth.get(d["id"], []), key=lambda e: (-e["i"], -e["at"])):
            t = d["text"][e["i"]]["t"]
            agreed = e["o"].index(t[e["at"]:e["at"] + e["n"]])       # what all three readers have
            d["text"][e["i"]:e["i"] + 1] = [x for x in ({"t": t[:e["at"]].strip()}, {"q": e["q"], "o": e["o"], "y": e["y"], "agreed": agreed}, {"t": t[e["at"] + e["n"]:].strip()}) if x.get("t") != ""]
    return data


def main():
    page, rng = Path(sys.argv[1]), random.Random(20270102)
    by = {d["id"]: d for d in json.loads((page / "data.json").read_text())}; out = {}
    low = lambda s: re.sub(r"[^a-z0-9 ]", "", s.lower())
    for l in Path(sys.argv[2]).read_text().splitlines():
        box, w, v, around, rects = l.split("\t")
        near = set(low(around).split()); best = None; seen = 0
        for i, x in enumerate(by[box]["text"]):
            for m in re.finditer(r"\S*" + w + r"\S*", x.get("t", ""), re.I):
                seen += 1
                a = low(x["t"][max(0, m.start() - 60):m.start()]).split()[-5:] + low(x["t"][m.end():m.end() + 60]).split()[:5]
                best = max(best or (-1,), (len(near & set(a)), i, m.start(), m[0]))
        if not best or best[0] < 3 and seen > 1:
            print("not found:", box, w, best); continue
        _, i, at, word = best
        new = re.sub(w, lambda m: v.upper() if m[0].isupper() else v.capitalize() if m[0][0].isupper() else v, word, flags=re.I)
        o = [word, new]; rng.shuffle(o)
        b = [[float(n) for n in r.split(",")] for r in rects.split(";")]
        L = out.setdefault(box, []); L.append(dict(q=f"{box}-x{len(L) + 1}", i=i, at=at, n=len(word), o=o, y=round((b[0][1] + b[0][3]) / 2, 3), b=b))
    (page / "fourth.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))
    print(sum(map(len, out.values())), "places in", len(out), "boxes")


if __name__ == "__main__":
    main()
