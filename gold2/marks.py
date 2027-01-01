#!/usr/bin/env python3
"""Say where each open word and spot-check passage of the checking page sits on the scan, for the page to outline.

    python3 gold2/marks.py --dir <dir> --page <page dir> [--look <dir for overlays>]

Reads the page's data.json, which it never changes, and docTR's word boxes (<dir>/reads/doctr.jsonl), and writes
<page>/marks.json: {"<patch>": {"<spot id>" or "check": {"b": [[x0, y0, x1, y1], ...], "r": 1 if rough}}}, one box
a line, as shares of the picture. The agreed words on both sides of a spot are found among docTR's words; what docTR
has between them is the open word, if it looks like one of the options. If it doesn't, or docTR has nothing there,
the box is rough and runs from the word before to the word after. Nothing here uses key.json, so a box can't tell
which reader said what or where an error was planted.
"""
import argparse, json
from collections import Counter
from difflib import SequenceMatcher
from pathlib import Path
from statistics import median

from compare import key, match

LOOKS = .6                                                # how like an option docTR's words must be for an exact box


def lines(words):
    """docTR's words as lines, top to bottom, each left to right. Lines may slope."""
    rows = []
    for w in sorted(words, key=lambda w: w[1]):
        mid, tall = (w[2] + w[4]) / 2, w[4] - w[2]
        near = [(abs(mid - (r[-1][2] + r[-1][4]) / 2), i) for i, r in enumerate(rows)
                if r[-1][3] - w[1] < .5 * (w[3] - w[1])]
        d, i = min(near, default=(1e9, 0))
        if near and d < .45 * min(tall, rows[i][-1][4] - rows[i][-1][2]) + 1:
            rows[i].append(w)
        else:
            rows.append([w])
    return sorted(rows, key=lambda r: median((w[2] + w[4]) / 2 for w in r))


def like(a, b):
    return SequenceMatcher(None, a, b, autojunk=False).ratio() if a and b else 0


def no_specks(words):
    """Without the specks that docTR took for words."""
    tall = median(w[4] - w[2] for w in words) if words else 0
    return [w for w in words if w[4] - w[2] >= .4 * tall]


def hull(words, size, row):
    """One box for each line the words are on."""
    W, H = size
    out = []
    for r in sorted({row[id(w)] for w in words}):
        ws = [w for w in words if row[id(w)] == r]
        x0, y0, x1, y1 = min(w[1] for w in ws), min(w[2] for w in ws), max(w[3] for w in ws), max(w[4] for w in ws)
        px, py = .006 * W, .12 * median(w[4] - w[2] for w in ws)
        out.append([round(max(0, x0 - px) / W, 4), round(max(0, y0 - py) / H, 4), round(min(W, x1 + px) / W, 4), round(min(H, y1 + py) / H, 4)])
    return out


def mark(d, read):
    """{"<spot id>" | "check": {"b": boxes, "r": 1}} for one patch of data.json"""
    words = [w for w in read.get("words", []) if key(w[0])]
    if len(words) < 2 or not read.get("size"):
        return {}
    flat, spots, line = [], [], []                        # line: what the spot check was cut from, with its place in flat
    for x in d["text"]:
        if "t" in x:
            for w in x["t"].split(" "):
                line.append((w, len(flat)))
                if key(w):
                    flat.append((key(w), w))
        else:
            spots.append((x, len(flat))); line.append(("[…]", len(flat)))
    rows = lines(words)
    row = {id(w): i for i, r in enumerate(rows) for w in r}
    best = None
    for order in ([w for r in rows for w in r], words):   # by line, or as docTR gave them: whichever fits the text better
        m = match(flat, [(key(w[0]), w[0]) for w in order])
        n = sum(j is not None for j in m)
        if best is None or n > best[0]:
            best = n, m, order
    _, m, order = best
    known = [i for i, j in enumerate(m) if j is not None]
    out = {}
    if not known:
        return out
    for x, n in spots:
        a, b = max((i for i in known if i < n), default=None), min((i for i in known if i >= n), default=None)
        lo, hi = m[a] if a is not None else -1, m[b] if b is not None else len(order)
        opts = ["".join(key(w) for w in o.split()) for o in x["o"]]
        pick, top = None, 0
        longest = max((len(o.split()) for o in x["o"]), default=1) + 2
        for i in range(lo + 1, hi):                       # the run of docTR's words most like an option
            text = ""
            for j in range(i, min(hi, i + longest)):
                text += key(order[j][0])
                score = max((like(text, o) for o in opts), default=0)
                if score > top + 1e-9:
                    pick, top = (i, j + 1), score
        next_to = a == n - 1 and (b == n or n == len(flat)) or n == 0 and b == 0
        whole = hi - lo > 1 and next_to                   # nothing unplaced on either side: all docTR has between is the open word
        if whole and max((like("".join(key(w[0]) for w in order[lo + 1:hi]), o) for o in opts), default=0) >= .4:
            out[x["q"]] = {"b": hull(no_specks(order[lo + 1:hi]), read["size"], row)}
        elif pick and top >= LOOKS and max(map(len, opts)) > 1:
            out[x["q"]] = {"b": hull(order[pick[0]:pick[1]], read["size"], row)}
        else:
            around = order[max(lo, 0):hi + 1]
            if around and len({row[id(w)] for w in around}) <= max(3, longest // 3 + 2):
                out[x["q"]] = {"b": hull(around, read["size"], row), "r": 1}
    if d.get("check"):
        t = d["check"]["t"].split(" ")
        runs = [(sum(a != b[0] for a, b in zip(t, line[i:])), i) for i in range(len(line) - len(t) + 1)]
        off, i = min(runs, default=(99, 0))
        if off <= 1:                                      # one word may differ: the planted error
            run = [n for w, n in line[i:i + len(t)] if key(w) and w != "[…]"]
            inside = [n for n in run if m[n] is not None]
            if inside:
                before, after = [k for k in known if k < inside[0]], [k for k in known if k > inside[-1]]
                lo = max(m[before[-1]] + 1 if before else 0, m[inside[0]] - (inside[0] - run[0]))
                hi = min(m[after[0]] if after else len(order), m[inside[-1]] + (run[-1] - inside[-1]) + 1)
                # a word cut by a line end is two words to docTR: take both halves of the passage's first and last word
                first, last = flat[run[0]][0], flat[run[-1]][0]
                if lo - 1 > (m[before[-1]] if before else -1) and like(key(order[lo - 1][0]) + key(order[lo][0]), first) > max(.8, like(key(order[lo][0]), first)):
                    lo -= 1
                if 0 < hi < (m[after[0]] if after else len(order)) and like(key(order[hi - 1][0]) + key(order[hi][0]), last) > max(.8, like(key(order[hi - 1][0]), last)):
                    hi += 1
                got = no_specks(order[lo:hi])
                fits = .6 < len(got) / max(1, run[-1] - run[0] + 1) < 1.6 and len(inside) >= .6 * len(run)
                if got:
                    out["check"] = {"b": hull(got, read["size"], row), **({} if fits else {"r": 1})}
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--look", type=Path)
    a = ap.parse_args()
    reads = {r["id"]: r for r in map(json.loads, open(a.dir / "reads" / "doctr.jsonl"))}
    data, marks, tally = json.loads((a.page / "data.json").read_text()), {}, Counter()
    for d in data:
        marks[d["id"]] = got = mark(d, reads.get(d["id"], {}))
        for q in [x["q"] for x in d["text"] if "q" in x] + (["check"] if d["check"] else []):
            tally["check" if q == "check" else "spot", "none" if q not in got else "rough" if got[q].get("r") else "exact"] += 1
    (a.page / "marks.json").write_text(json.dumps(marks, separators=(",", ":")))
    print(*(f"{k} {v}: {n}" for (k, v), n in sorted(tally.items())), sep="\n")
    if a.look:
        from PIL import Image, ImageDraw
        a.look.mkdir(parents=True, exist_ok=True)
        for d in data:
            im = Image.open(a.page / "img" / f"{d['id']}.jpg").convert("RGB"); dr = ImageDraw.Draw(im)
            for q, v in marks[d["id"]].items():
                for b in v["b"]:
                    xy = [b[0] * im.width, b[1] * im.height, b[2] * im.width, b[3] * im.height]
                    dr.rectangle(xy, outline=(0, 90, 255) if q == "check" else (255, 150, 0) if v.get("r") else (220, 0, 40), width=3)
                if q != "check":
                    dr.text((xy[0], xy[1] - 11), q.split("-")[-1], fill=(220, 0, 40))
            im.save(a.look / f"{d['id']}.jpg", quality=80)


if __name__ == "__main__":
    main()
