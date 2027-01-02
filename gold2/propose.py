#!/usr/bin/env python3
"""Propose a patch for each drawn page: about 150 words of the column, or the ad, that holds the random point.

    python3 gold2/propose.py --dir <dir> --layout-model newsprint-layout-yolov8m.onnx [--workers 3]

A layout model finds the column or ad, docTR's detector the words and so the lines; whole lines are then taken
from the point outwards, above and below in turn. Point 1 is used unless no print is near it or it is on a picture;
then 2, 3 and so on. That is only a guess at what to skip: a model misses print too, so every patch and every
skipped point is looked at, and settled by hand in <dir>/hand.json:

    {"<id>": {"point": 2, "box": [x0, y0, x1, y1], "note": "why point 1 was skipped"}}

An entry with "point" alone is proposed again at that point; "column": [x0, x1] and "limits": [y0, y1] replace
what the layout model said, and "words" the 150. Ids already in <dir>/patches.json when the script first runs are kept as they are.

Writes <dir>/found/<id>.json (boxes and words, kept for reruns), <dir>/proposals.json (what each patch rests on and
what looks doubtful), <dir>/patches.json for cut.py, and <dir>/around/<n>.jpg: each patch drawn on the page around it.
Runs on CPU. Needs newspaper-ocr, python-doctr and Pillow.
"""
import argparse, json, os
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

WORDS, WIDE, TILE, LAP = 150, 4000, 1000, 120
PICTURE = {"photograph"}
state = {}


def find(job):
    """Layout boxes of the page and the words around one point, both in scan pixels."""
    root, sid, n, point, model = job
    f = Path(root) / "found" / f"{sid}-{n}.json"
    if f.exists():
        return
    import numpy as np, torch
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if not state:
        from doctr.models import detection_predictor
        from newspaper_ocr.detectors.as_yolo import AsYoloDetector, WeakBoxes
        torch.set_num_threads(3)
        state["layout"] = AsYoloDetector(layout_model=model, skip_lines=True, region_images=False,
                                         weak_boxes=WeakBoxes(article=.52, cartoon_or_advertisement=.40, headline=.10, other=.32))
        state["words"] = detection_predictor("fast_base", pretrained=True, assume_straight_pages=True, batch_size=4)
    im = Image.open(Path(root) / "scans" / f"{sid}.jpg").convert("RGB")
    lf = Path(root) / "found" / f"{sid}.json"
    if not lf.exists():
        regions = [[r.label, r.bbox.x0, r.bbox.y0, r.bbox.x1, r.bbox.y1] for r in state["layout"].detect(im).regions]
        lf.write_text(json.dumps(regions))
    s = min(1, WIDE / im.width)
    w, h = .34 * im.width, .2 * im.height
    win = [int(max(0, point[0] - w)), int(max(0, point[1] - h)), int(min(im.width, point[0] + w)), int(min(im.height, point[1] + h))]
    a = im.crop(win)
    a = np.array(a.resize((round(a.width * s), round(a.height * s)), Image.LANCZOS) if s < 1 else a)
    steps = lambda n: [0] if n <= TILE else sorted({*range(0, n - TILE, TILE - LAP), n - TILE})
    at = [(x, y) for y in steps(a.shape[0]) for x in steps(a.shape[1])]
    tiles = []
    for x, y in at:
        t = np.full((TILE, TILE, 3), 255, np.uint8); c = a[y:y + TILE, x:x + TILE]
        t[:c.shape[0], :c.shape[1]] = c; tiles.append(t)
    boxes = []
    for (x, y), found in zip(at, state["words"](tiles)):
        found = found["words"] if isinstance(found, dict) else found
        for b in found:
            x0, y0, x1, y1 = (float(v) * TILE for v in b[:4])
            boxes.append([(x + x0) / s + win[0], (y + y0) / s + win[1], (x + x1) / s + win[0], (y + y1) / s + win[1]])
    keep = []
    for b in sorted(boxes, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1])):        # the same word in two tiles
        area = (b[2] - b[0]) * (b[3] - b[1])
        if area > 0 and not any(inter(b, k) > .6 * area for k in keep):
            keep.append(b)
    f.write_text(json.dumps({"window": win, "words": [[round(v) for v in b] for b in keep]}))


def inter(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def median(v):
    return sorted(v)[len(v) // 2]


def rows(words):
    """Words as lines, top to bottom: [[top, bottom, [words]]]."""
    out = []
    for w in sorted(words, key=lambda w: w[1] + w[3]):
        c, h = (w[1] + w[3]) / 2, w[3] - w[1]
        for l in out[-3:]:
            if abs(c - median([(q[1] + q[3]) / 2 for q in l])) < .45 * min(h, median([q[3] - q[1] for q in l])) + .1 * h:
                l.append(w); break
        else:
            out.append([w])
    return sorted(([median([w[1] for w in l]), median([w[3] for w in l]), l] for l in out), key=lambda l: l[0] + l[1])


def gutters(words, py, high, reach=16):
    """The white strips between columns near the height py: [(x0, x1)], from the words of the lines within
    reach line heights. A leaning scan hides a narrow gutter unless the reach is short."""
    near = [w for w in words if abs((w[1] + w[3]) / 2 - py) < reach * high]
    near = [w for w in near if w[3] - w[1] < 2 * high]
    lines = rows(near)
    if len(lines) < 4:
        return []
    step = max(2, int(high / 8)); a = min(w[0] for w in near); n = int((max(w[2] for w in near) - a) / step) + 1
    cover = [set() for _ in range(n)]
    for i, l in enumerate(lines):
        for w in l[2]:
            for k in range(int((w[0] - a) / step), min(n, int((w[2] - a) / step) + 1)):
                cover[k].add(i)
    out, run = [(a - 10 * high, a)], None
    for k in range(n + 1):
        empty = k < n and len(cover[k]) <= max(1, .07 * len(lines))
        if empty and run is None:
            run = k
        if not empty and run is not None:
            if (k - run) * step >= .3 * high:
                out.append((a + run * step, a + k * step))
            run = None
    return out + [(a + n * step, a + n * step + 10 * high)]


def propose(page, n, regions, found, ink, hand):
    """{"box", "words", "label", "flags"} for the page's point n, or {"skip": why}."""
    px, py = page["points"][n - 1]
    words, flags = found["words"], []
    if not words:
        return {"skip": "no print found near it"}
    high = median([w[3] - w[1] for w in sorted(words, key=lambda w: abs(w[0] + w[2] - 2 * px) + abs(w[1] + w[3] - 2 * py))[:60]])
    far = min(max(w[0] - px, px - w[2], 0) + max(w[1] - py, py - w[3], 0) for w in words)
    here = sorted((r for r in regions if r[1] - high < px < r[3] + high and r[2] - high < py < r[4] + high),
                  key=lambda r: (not (r[1] <= px <= r[3] and r[2] <= py <= r[4]), (r[3] - r[1]) * (r[4] - r[2])))
    if not hand.get("point"):
        if here and here[0][0] in PICTURE and far > high:
            return {"skip": "on a picture"}
        if far > 2.5 * high and not here:
            return {"skip": "blank"}
        if far > 2.5 * high:
            flags.append("no word near the point")
    box = here[0] if here else None
    ad = next((r for r in here if r[0] == "cartoon_or_advertisement"), None)
    if ad:
        box = ad
    if box is None:
        flags.append("no layout box")
        near = [w for w in words if abs((w[1] + w[3]) / 2 - py) < 12 * high and w[0] - 3 * high < px < w[2] + 3 * high]
        near = near or [min(words, key=lambda w: abs(w[0] + w[2] - 2 * px) + abs(w[1] + w[3] - 2 * py))]
        box = ["none", min(w[0] for w in near), 0, max(w[2] for w in near), page["height"]]
    x0, x1 = hand.get("column") or (box[1], box[3])
    if not hand.get("column"):                            # the sides go to the nearest gutter
        near = [l[2] for l in rows([w for w in words if abs((w[1] + w[3]) / 2 - py) < 12 * high])]
        crossed = lambda x: sum(any(w[0] + .2 * (w[2] - w[0]) < x < w[2] - .2 * (w[2] - w[0]) for w in l) for l in near) > .2 * len(near)
        g, slack = gutters(words, py, high), 1.5 * high if ad else .12 * (x1 - x0)
        if box[0] == "none" and g:
            x0 = max((b for a, b in g if b <= px + high), default=x0)
            x1 = min((a for a, b in g if a >= max(px - high, x0 + 2 * high)), default=x1)
        elif g and crossed(x0):
            x0 = min((b for a, b in g if b < x0 + slack and b > x0 - (slack if ad else 1.2 * (x1 - x0))), key=lambda b: abs(b - x0), default=x0)
        if box[0] != "none" and g and crossed(x1):
            x1 = min((a for a, b in g if a > x1 - slack and a < x1 + (slack if ad else 1.2 * (x1 - x0))), key=lambda a: abs(a - x1), default=x1)
        if box[0] == "article" or ad and page["year"] < 1870:  # one box over two columns: the one with the point
            for a, b in g + gutters(words, py, high, 7):
                if b - a >= .4 * high and x0 + .3 * (x1 - x0) < (a + b) / 2 < x1 - .3 * (x1 - x0):
                    x0, x1 = (x0, a) if px < (a + b) / 2 else (b, x1)
    top, bottom = 0, page["height"]
    if ad:
        top, bottom = ad[2] - .3 * high, ad[4] + .3 * high
    else:                                                 # the column goes on until an ad, a picture or wider print
        for r in regions:
            if r is box or min(r[3], x1) - max(r[1], x0) < .3 * min(x1 - x0, r[3] - r[1]):
                continue
            if r[0] in ("cartoon_or_advertisement", "photograph") or r[3] - r[1] > 1.35 * (x1 - x0):
                if r[4] <= py + high:
                    top = max(top, r[4] - .3 * high)
                elif r[2] >= py - high:
                    bottom = min(bottom, r[2] + .3 * high)
    top, bottom = hand.get("limits") or (top, bottom)
    mid = [w for w in words if top < (w[1] + w[3]) / 2 < bottom]
    mine = [w for w in mid if min(w[2], x1) - max(w[0], x0) > .5 * (w[2] - w[0])]
    if not mine:
        return {"skip": "no print in the column"}
    lines = rows(mine)
    at = min(range(len(lines)), key=lambda i: max(lines[i][0] - py, py - lines[i][1], 0) + .001 * abs(lines[i][0] + lines[i][1] - 2 * py))
    lo = hi = at; count = len(lines[at][2]); up = True
    want = hand.get("words", WORDS)
    while count < want and (lo > 0 or hi < len(lines) - 1):
        if (up and lo > 0) or hi == len(lines) - 1:
            lo -= 1; count += len(lines[lo][2])
        else:
            hi += 1; count += len(lines[hi][2])
        up = not up
    m = max(8, round(.35 * high))

    def frame(lo, hi):
        """The patch for lines lo..hi, and how much ink its top and bottom edges cross."""
        got = [w for l in lines[lo:hi + 1] for w in l[2]]
        left, right = min(w[0] for w in got), max(w[2] for w in got)
        ids = {id(w) for w in got}                        # a small margin at the sides, but never into the neighbour's print
        others = [w for w in mid if id(w) not in ids and w[3] > lines[lo][0] and w[1] < lines[hi][1]]
        l_edge = max([w[2] for w in others if w[2] <= left + m and w[2] < (left + right) / 2], default=0)
        r_edge = min([w[0] for w in others if w[0] >= right - m and w[0] > (left + right) / 2], default=page["width"])
        bx0 = max(left - m, min((l_edge + left) / 2, left)); bx1 = min(right + m, max((r_edge + right) / 2, right))
        cut = []
        for i, j, sign in ((lo, lo - 1, -1), (hi, hi + 1, 1)):
            k = 1 if sign < 0 else 3                      # the line's own words stay whole, also where the scan leans
            own = sorted((w[k] for w in lines[i][2]), reverse=sign < 0)
            near = own[min(len(own) - 1, int(.9 * len(own)))]
            reach = near + sign * m
            if 0 <= j < len(lines):
                reach = sign * min(sign * reach, max(sign * near + .12 * high, sign * lines[j][1 if sign < 0 else 0] + .1 * high))
            y0, y1 = sorted((near + sign * .04 * high, reach))
            cut.append(ink(round(bx0), round(y0), round(bx1), round(y1) + 1, (y0 + y1) / 2))
        return bx0, bx1, cut, others

    best = None
    for dlo in range(-2, 3):                              # the cleanest cut within two lines, not right under a heading
        for dhi in range(-2, 3):
            l, h = lo + dlo, hi + dhi
            if not (0 <= l <= at <= h < len(lines)) or (ad or lo == 0) and dlo > 0 or (ad or hi == len(lines) - 1) and dhi < 0:
                continue
            n_words = sum(len(x[2]) for x in lines[l:h + 1])
            if (dlo or dhi) and not .8 * count <= n_words <= 1.2 * count:
                continue
            fr = frame(l, h)
            loose = h > at and any(r[0] == "headline" and r[2] < (lines[h][0] + lines[h][1]) / 2 < r[4] and r[1] < x1 and r[3] > x0 and not r[2] <= py <= r[4] for r in regions)
            cost = .05 * (loose and not ad) + sum(max(0, c[1] - .02) for c in fr[2]) + .006 * (abs(dlo) + abs(dhi))
            if best is None or cost < best[0]:
                best = cost, l, h, fr, n_words
    _, lo, hi, (bx0, bx1, cut, others), count = best
    flags += [f"{name} edge crosses ink" for name, c in zip(("top", "bottom"), cut) if c[1] > .08]
    bx = [max(0, int(bx0)), max(0, cut[0][0]), min(page["width"], int(bx1) + 1), min(page["height"], cut[1][0])]
    off = max(bx[0] - px, px - bx[2], bx[1] - py, py - bx[3], 0)
    if off:
        side = px < bx[0] or px > bx[2]
        past = [w for w in words if abs((w[1] + w[3]) / 2 - py) < 4 * high and (w[0] > px if px > bx[2] else w[2] < px)] if side else \
               [w for w in words if bx[0] < (w[0] + w[2]) / 2 < bx[2] and (w[1] > py if py > bx[3] else w[3] < py)]
        if not hand.get("point") and (not past or off > 1.5 * high):
            return {"skip": "margin or blank"}
        flags.append("point between columns or lines, box stretched")
        bx = [min(bx[0], px), min(bx[1], py), max(bx[2], px + 1), max(bx[3], py + 1)]
    if sum(w[0] + .25 * (w[2] - w[0]) < e < w[2] - .25 * (w[2] - w[0]) for w in others for e in (bx[0], bx[2])) > 1:
        flags.append("words cross the side")
    if count < 60:
        flags.append("few words")
    if count > 220:
        flags.append("many words")
    wide = median([l[2] and max(w[2] for w in l[2]) - min(w[0] for w in l[2]) for l in lines[lo:hi + 1]])
    return {"point": n, "box": bx, "words": count, "label": box[0], "line": high, "flags": flags, "fill": round(wide / (bx[2] - bx[0]), 2)}


def one(job):
    root, page, hand = job
    import numpy as np
    from PIL import Image, ImageDraw
    Image.MAX_IMAGE_PIXELS = None
    root, sid = Path(root), page["id"]
    im = Image.open(root / "scans" / f"{sid}.jpg").convert("L")
    regions = json.loads((root / "found" / f"{sid}.json").read_text())

    def ink(x0, y0, x1, y1, like):
        """(the row in y0..y1 with the least ink, nearest to like; its share of dark pixels)"""
        a = np.asarray(im.crop((x0, max(0, y0), max(x1, x0 + 1), max(y1, y0 + 1))), dtype=float)
        b = np.asarray(im.crop((x0, max(0, y0 - 150), max(x1, x0 + 1), y1 + 150)), dtype=float)
        lo, hi = np.percentile(b, 3), np.percentile(b, 85)
        dark = (a < lo + .45 * (hi - lo)).mean(axis=1)
        best = dark.min()
        row = min((i for i in range(len(dark)) if dark[i] <= best + .004), key=lambda i: abs(i + max(0, y0) - like))
        return row + max(0, y0), float(best)

    skipped, res = [], None
    for n in [hand["point"]] if hand.get("point") else range(1, 13):
        f = root / "found" / f"{sid}-{n}.json"
        if not f.exists():
            return sid, {"need": n, "skipped": skipped}, None
        res = propose(page, n, regions, json.loads(f.read_text()), ink, hand)
        if "skip" not in res:
            break
        skipped.append([n, res["skip"]])
    if hand.get("box"):
        res.pop("skip", None)                             # a box set by hand stands, whatever the program found
        res = {**res, "point": hand.get("point", res.get("point", 1)), "box": hand["box"], "flags": ["by hand"]}
    if "skip" in res:
        return sid, {"skipped": skipped, "flags": ["nothing found"]}, None
    res["skipped"] = skipped
    x0, y0, x1, y1 = res["box"]; px, py = page["points"][res["point"] - 1]
    mx, my = max(150, (x1 - x0) * .35), max(120, (y1 - y0) * .15)
    v = [int(max(0, x0 - mx)), int(max(0, y0 - my)), int(min(im.width, x1 + mx)), int(min(im.height, y1 + my))]
    t = im.crop(v).convert("RGB"); k = min(480 / t.width, 700 / t.height)
    t = t.resize((round(t.width * k), round(t.height * k)), Image.LANCZOS); d = ImageDraw.Draw(t)
    d.rectangle([(x0 - v[0]) * k, (y0 - v[1]) * k, (x1 - v[0]) * k, (y1 - v[1]) * k], outline=(255, 0, 0), width=2)
    q = ((px - v[0]) * k, (py - v[1]) * k); d.ellipse((q[0] - 6, q[1] - 6, q[0] + 6, q[1] + 6), outline=(0, 90, 255), width=3)
    return sid, res, t


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--layout-model", required=True)
    ap.add_argument("--workers", type=int, default=3)
    ap.add_argument("--only", nargs="*", help="draw the 'around' sheets for these ids only")
    a = ap.parse_args()
    for d in ("found", "around"):
        (a.dir / d).mkdir(exist_ok=True)
    pages = [json.loads(l) for l in open(a.dir / "pages.jsonl")]
    pf, kf = a.dir / "patches.json", a.dir / "kept.json"
    if not kf.exists():
        kf.write_text(pf.read_text() if pf.exists() else "{}")
    kept = json.loads(kf.read_text())
    hf = a.dir / "hand.json"
    hand = json.loads(hf.read_text()) if hf.exists() else {}
    pages = [p for p in pages if p["id"] not in kept]
    need = [(p, hand.get(p["id"], {}).get("point", 1)) for p in pages]
    with ProcessPoolExecutor(a.workers) as ex:
        while need:
            jobs = [(str(a.dir), p["id"], n, p["points"][n - 1], a.layout_model) for p, n in need]
            list(ex.map(find, jobs))
            res = list(ex.map(one, [(str(a.dir), p, hand.get(p["id"], {})) for p in pages]))
            by = {p["id"]: p for p in pages}
            need = [(by[s], r["need"]) for s, r, _ in res if "need" in r]
            print("looked at", len(jobs), "points; to look at next", len(need), flush=True)
    patches = dict(kept)
    for s, r, _ in res:
        if "box" in r:
            note = hand.get(s, {}).get("note") or "; ".join(f"point {n}: {w}" for n, w in r["skipped"])
            patches[s] = {"point": r["point"], "box": r["box"], **({"note": note} if note else {})}
    pf.write_text(json.dumps(patches, indent=1))
    (a.dir / "proposals.json").write_text(json.dumps({s: r for s, r, _ in res}, indent=0))
    from PIL import Image, ImageDraw
    show = [(s, r, t) for s, r, t in res if t and (not a.only or s in a.only)]
    for f in (a.dir / "around").glob("*.jpg"):
        f.unlink()
    for n in range(0, len(show), 8):
        sheet = Image.new("RGB", (4 * 490, 2 * 730), "white"); d = ImageDraw.Draw(sheet)
        for i, (s, r, t) in enumerate(show[n:n + 8]):
            x, y = i % 4 * 490, i // 4 * 730
            d.text((x + 2, y + 2), f"{s} pt{r['point']} {r.get('words')}w {r.get('label')} {'; '.join(r['flags'])}", fill=(200, 0, 0), font_size=14)
            sheet.paste(t, (x, y + 22))
        sheet.save(a.dir / "around" / f"{n // 8 + 1:02d}.jpg", quality=85)
    print(len(patches), "patches;", sum(bool(r["flags"]) for _, r, _ in res), "flagged; nothing found:", [s for s, r, _ in res if "box" not in r])


if __name__ == "__main__":
    main()
