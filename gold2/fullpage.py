#!/usr/bin/env python3
"""What a checker needs to judge a whole page: its numbered boxes, print in no box, and text that is in two boxes.

    python3 gold2/fullpage.py --dir <dir> --page <page dir>

Run it after compare.py --boxes. Reads <dir>/boxes.json ({"<page id>": [[x0, y0, x1, y1], ...]} in scan pixels, in
reading order), <dir>/page-doctr.jsonl (docTR on the whole page) and the page's data.json, where box n of a page has
the id <page id>-b<nn>. Writes <page>/pages.json and a picture of each page:
  gaps     places where docTR sees print outside every box
  repeats  runs of 8 or more words that stand in two boxes: printed twice, or read twice (not
           the set phrases of legal notices, which stand in three or more)
docTR is not one of the three readers and saw the whole page, so it can find what the boxes left out.
"""
import argparse, json
from pathlib import Path

from compare import key

RUN, WIDE = 8, 2400


def gaps(words, boxes):
    """Groups of neighbouring words whose middle is in no box, as boxes."""
    out = []
    left = [w for w in words if key(w[0]) and not any(b[0] <= (w[1] + w[3]) / 2 <= b[2] and b[1] <= (w[2] + w[4]) / 2 <= b[3] for b in boxes)]
    while left:
        group, todo = [], [left.pop()]
        while todo:
            a = todo.pop(); group.append(a); h = a[4] - a[2]
            near = [w for w in left if w[1] < a[3] + 1.5 * h and w[3] > a[1] - 1.5 * h and w[2] < a[4] + h and w[4] > a[2] - h]
            left = [w for w in left if w not in near]; todo += near
        if sum(len(key(w[0])) for w in group) >= 4:       # fewer is mostly specks and rules
            out.append([min(w[1] for w in group), min(w[2] for w in group), max(w[3] for w in group), max(w[4] for w in group)])
    return sorted(out, key=lambda b: (b[1], b[0]))


def repeats(texts):
    """[(box a, box b, text)] for the longest run of words two boxes share, if it is RUN words or more.
    A pair with a run that three or more boxes hold is a printed formula, as in legal notices, and is left out."""
    where, best, formula = {}, {}, set()
    for i, t in enumerate(texts):
        for j in range(len(t) - RUN + 1):
            where.setdefault(tuple(k for k, _ in t[j:j + RUN]), []).append((i, j))
    for spots in where.values():
        for x, (i, j) in enumerate(spots):
            for u, v in spots[x + 1:]:
                if i == u:
                    continue
                if len({b for b, _ in spots}) > 2:
                    formula.add((i, u))
                n = RUN
                while j + n < len(texts[i]) and v + n < len(texts[u]) and texts[i][j + n][0] == texts[u][v + n][0]:
                    n += 1
                if n > best.get((i, u), (0,))[0]:
                    best[i, u] = n, " ".join(w for _, w in texts[i][j:j + n])
    return [(i, u, t) for (i, u), (_, t) in sorted(best.items()) if (i, u) not in formula]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--page", required=True, type=Path)
    a = ap.parse_args()
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    boxes = json.loads((a.dir / "boxes.json").read_text())
    data = {d["id"]: d for d in json.loads((a.page / "data.json").read_text())}
    seen = {r["id"]: r for r in map(json.loads, open(a.dir / "page-doctr.jsonl"))}
    rows = [json.loads(l) for l in open(a.dir / "pages.jsonl")]
    out = []
    for pid, bs in boxes.items():
        mine = [r for r in rows if r["page"] == pid]
        ids = [r["id"] for r in mine]
        assert len(ids) == len(bs) and ids == sorted(ids, key=lambda i: int(i.rsplit("-b", 1)[1])), pid
        assert all(i in data for i in ids), [i for i in ids if i not in data]
        im = Image.open(a.dir / "scans" / f"{pid}.jpg").convert("L"); W, H = im.size
        w, h = seen[pid]["size"]
        words = [[t, x0 * W / w, y0 * H / h, x1 * W / w, y1 * H / h] for t, x0, y0, x1, y1, *_ in seen[pid]["words"]]
        share = lambda b: [round(b[0] / W, 4), round(b[1] / H, 4), round(b[2] / W, 4), round(b[3] / H, 4)]
        texts = [[(key(t), t) for x in data[i]["text"] for t in (x["t"] if "t" in x else max(x["o"], key=len)).split() if key(t)] for i in ids]
        over = [(i, j) for i in range(len(bs)) for j in range(i) if min(bs[i][2], bs[j][2]) - max(bs[i][0], bs[j][0]) > 10 and min(bs[i][3], bs[j][3]) - max(bs[i][1], bs[j][1]) > 10]
        if im.width > WIDE:
            im = im.resize((WIDE, round(H * WIDE / W)), Image.LANCZOS)
        im.save(a.page / "img" / f"{pid}.jpg", quality=72)
        page = {"id": pid, "date": mine[0]["date"], "title": mine[0]["title"], "w": im.width, "h": im.height, "ids": ids,
                "boxes": [share(b) for b in bs], "gaps": [share(b) for b in gaps(words, bs)],
                "repeats": [{"a": i, "b": j, "t": t} for i, j, t in repeats(texts)]}
        out.append(page)
        print(pid, "boxes", len(bs), "words", sum(map(len, texts)), "places", sum("q" in x for i in ids for x in data[i]["text"]),
              "gaps", len(page["gaps"]), "repeats", len(page["repeats"]), "overlapping boxes", over)
    (a.page / "pages.json").write_text(json.dumps(out, ensure_ascii=False, separators=(",", ":")))


if __name__ == "__main__":
    main()
