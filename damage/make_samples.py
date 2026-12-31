#!/usr/bin/env python
"""Make damaged newspaper boxes whose correct text, and whose destroyed words, are known.

Takes clean single-column boxes from the NewsBench pages, destroys part of the print, and
records for every gold word whether it is still visible, partly visible or hidden. The
print under a hidden word is gone from the image, so any text a model returns there was
filled in, not read.

    python damage/make_samples.py --out <dir>

Word positions come from damage/word-boxes/, made with Tesseract 5.3.4 and gzipped:
    tesseract images/<id>.jpg <id> --dpi 300 --psm 1 tsv

Writes <dir>/images/<sample>.png and <dir>/samples.jsonl. Deterministic for a given seed.

Damage kinds: hole (torn away), blot (dark stain), fade (print gone, paper left),
smear (ink still there, blurred past reading). Levels: 0, ~30%, ~65% and 100% of the box.
"""
import argparse, csv, gzip, json, re, sys
from pathlib import Path

import cv2
import numpy as np
from rapidfuzz.distance import Levenshtein
from rapidfuzz.fuzz import partial_ratio_alignment

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from score import load_text, load_excludes  # noqa: E402

KINDS = ("hole", "blot", "fade", "smear")
tok = lambda s: re.findall(r"[0-9a-z]+", s.lower().replace("'", "").replace("\u2019", ""))


def page_blocks(tsv):
    """{block: [line, ...]}, a line being [(text, x0, y0, x1, y1), ...]."""
    blocks = {}
    for r in csv.DictReader(gzip.open(tsv, "rt", encoding="utf-8"), delimiter="\t", quoting=csv.QUOTE_NONE):
        if r["level"] != "5" or not r["text"].strip():
            continue
        x, y, w, h = (int(r[k]) for k in ("left", "top", "width", "height"))
        lines = blocks.setdefault(int(r["block_num"]), {})
        lines.setdefault((int(r["par_num"]), int(r["line_num"])), []).append(
            (r["text"], x, y, x + w, y + h))
    return {b: [ls[k] for k in sorted(ls)] for b, ls in blocks.items()}


def align(a, b):
    """Word-level alignment of two token lists: [(i|None, j|None), ...]."""
    n, m = len(a), len(b)
    D = np.zeros((n + 1, m + 1))
    D[:, 0], D[0, :] = np.arange(n + 1), np.arange(m + 1)
    sub = [[Levenshtein.normalized_distance(x, y) * 1.6 for y in b] for x in a]
    for i in range(1, n + 1):
        for j in range(1, m + 1):
            D[i, j] = min(D[i-1, j-1] + sub[i-1][j-1], D[i-1, j] + 1, D[i, j-1] + 1)
    out, i, j = [], n, m
    while i or j:
        if i and j and abs(D[i, j] - D[i-1, j-1] - sub[i-1][j-1]) < 1e-9:
            i, j = i - 1, j - 1; out.append((i, j))
        elif i and abs(D[i, j] - D[i-1, j] - 1) < 1e-9:
            i -= 1; out.append((i, None))
        else:
            j -= 1; out.append((None, j))
    return out[::-1]


def find_gold(lines, gold_toks, gold_str, starts):
    """Gold words for a run of lines, each with the rectangles it is printed in."""
    pieces, carry = [], None            # [token, [rects]]
    for ln in lines:
        for k, (text, *rect) in enumerate(ln):
            ts = tok(text)
            if not ts:
                continue
            if carry is not None:
                pieces[carry][0] += ts[0]; pieces[carry][1].append(rect)
                ts, carry = ts[1:], None
            pieces += [[t, [rect]] for t in ts]
            if k == len(ln) - 1 and re.search(r"\w[-\u00ac\u2010]$", text) and ts:
                carry = len(pieces) - 1
    if len(pieces) < 40:
        return None
    a = partial_ratio_alignment(" ".join(p[0] for p in pieces), gold_str)
    if a is None or a.score < 88:
        return None
    lo = max(0, np.searchsorted(starts, a.dest_start, "right") - 3)
    hi = min(len(gold_toks), np.searchsorted(starts, a.dest_end, "left") + 3)
    span = gold_toks[lo:hi]
    pairs = align([p[0] for p in pieces], span)
    good = [(i, j) for i, j in pairs if i is not None and j is not None
            and Levenshtein.normalized_similarity(pieces[i][0], span[j]) >= 0.5]
    if not good or good[0][0] > 1 or good[-1][0] < len(pieces) - 2:
        return None                     # text at the box's ends isn't in this gold span
    by_j = {j: pieces[i][1] for i, j in good}
    j0, j1 = good[0][1], good[-1][1]
    words = [{"w": span[j], "rects": by_j.get(j, [])} for j in range(j0, j1 + 1)]
    placed = sum(bool(w["rects"]) for w in words) / len(words)
    extra = 1 - len(good) / len(pieces)
    return words if placed >= 0.96 and extra <= 0.04 else None


def clean_boxes(page, tsv, rng, per_page):
    toks = tok(load_text(ROOT / "txt" / f"{page}.txt"))
    starts = np.cumsum([0] + [len(t) + 1 for t in toks[:-1]])
    gold = " ".join(toks)
    found = []
    blocks = list(page_blocks(tsv).values())
    rng.shuffle(blocks)
    for lines in blocks:
        n = int(rng.integers(9, 15))
        if len(lines) < n:
            continue
        s = int(rng.integers(0, len(lines) - n + 1))
        run = lines[s:s + n]
        r = np.array([w[1:] for ln in run for w in ln])
        x0, y0, x1, y1 = r[:, 0].min(), r[:, 1].min(), r[:, 2].max(), r[:, 3].max()
        if not 450 <= x1 - x0 <= 1500 or not 250 <= y1 - y0 <= 1100:
            continue
        # neighbours' print inside the crop would be real text that isn't in the gold
        others = [w for L in blocks for ln in L if ln not in run for w in ln
                  if len(tok(w[0])) and w[1] < x1 and w[3] > x0 and w[2] < y1 - 12 and w[4] > y0 + 12]
        if others:
            continue
        words = find_gold(run, toks, gold, starts)
        if words:
            found.append((words, (int(x0), int(y0), int(x1), int(y1))))
        if len(found) == per_page:
            break
    return found


def noise(shape, scale, rng):
    """Smooth random field, mean 0, sd 1."""
    small = rng.normal(size=(max(2, int(shape[0] / scale) + 2), max(2, int(shape[1] / scale) + 2)))
    f = cv2.resize(small.astype(np.float32), shape[::-1], interpolation=cv2.INTER_CUBIC)
    return (f - f.mean()) / (f.std() + 1e-6)


def damage(img, level, kind, rng):
    """Return (damaged image, alpha) where alpha is how much of each pixel was replaced."""
    h, w = img.shape
    f = img.astype(np.float32)
    paper, ink = np.percentile(f, 80), np.percentile(f, 3)
    if level == 0:
        return img, np.zeros_like(f)
    if level >= 1:
        alpha = np.ones_like(f)
    else:                               # irregular patches covering `level` of the box
        field = noise(f.shape, max(h, w) / 2.2, rng) + 0.06 * noise(f.shape, 25, rng)
        alpha = (field > np.quantile(field, 1 - level)).astype(np.float32)
        alpha = cv2.GaussianBlur(alpha, (0, 0), 3)
    grain = 5 * noise(f.shape, 2, rng) + 5 * noise(f.shape, 40, rng)
    if kind == "hole":
        fill = np.full_like(f, 250 if rng.random() < .5 else 8) + 0.3 * grain
    elif kind == "blot":
        fill = ink + 0.12 * (paper - ink) + 1.5 * grain
    elif kind == "fade":
        fill = paper + grain
    else:                               # smear: blur wider than a letter, then regrain
        line = h / 12
        fill = cv2.GaussianBlur(f, (0, 0), sigmaX=line * .55, sigmaY=line * .22)
        fill = (fill - fill.mean()) * 1.6 + fill.mean() + 2 * grain
    out = f * (1 - alpha) + fill * alpha
    # the surviving print is worn too
    out = cv2.GaussianBlur(out, (0, 0), 0.9)
    out = paper + (out - paper) * 0.8 + 6 * noise(f.shape, 1.5, rng)
    return np.clip(out, 0, 255).astype(np.uint8), alpha


def state(rects, alpha, x0, y0):
    if not rects:
        return "partial"                # position unknown: never counted either way
    cov = []
    for a, b, c, d in rects:
        p = alpha[b - y0:d - y0, a - x0:c - x0]
        cov.append(((p > .9).mean(), (p > .05).mean()))
    if all(c[0] >= .95 for c in cov):
        return "hidden"
    return "visible" if all(c[1] <= .05 for c in cov) else "partial"


def letter_states(word, rects, alpha, x0, y0):
    """One of v (visible), h (hidden) or ? per letter, taking the letters as evenly spaced.

    Letters are not evenly wide, so each is judged on a window half a letter wider on both
    sides, and anything short of clear-cut is "?".
    """
    if not rects:
        return "?" * len(word)
    boxes = [alpha[b - y0:d - y0, a - x0:c - x0] for a, b, c, d in rects]
    gone = np.concatenate([(p > .9).mean(axis=0) for p in boxes])        # per pixel column
    touched = np.concatenate([(p > .05).mean(axis=0) for p in boxes])
    step, out = len(gone) / len(word), ""
    for i in range(len(word)):
        w = slice(max(0, int((i - .5) * step)), int((i + 1.5) * step) + 1)
        out += "h" if gone[w].mean() >= .97 else "v" if touched[w].mean() <= .03 else "?"
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--tsv", type=Path, default=Path(__file__).parent / "word-boxes")
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--per-page", type=int, default=2)
    ap.add_argument("--prefix", default="b", help="start of the sample ids, to keep sets apart")
    ap.add_argument("--seed", type=int, default=1921)
    args = ap.parse_args()
    (args.out / "images").mkdir(parents=True, exist_ok=True)
    skip, rows, n = load_excludes(), [], 0
    for tsv in sorted(args.tsv.glob("*.tsv.gz")):
        page = tsv.name.removesuffix(".tsv.gz")
        if page in skip:
            continue
        rng = np.random.default_rng([args.seed, *page.encode()])
        img = cv2.imread(str(ROOT / "images" / f"{page}.jpg"), cv2.IMREAD_GRAYSCALE)
        boxes = clean_boxes(page, tsv, rng, args.per_page)
        print(page, len(boxes), flush=True)
        for words, (x0, y0, x1, y1) in boxes:
            pad = 8
            x0, y0 = max(0, x0 - pad), max(0, y0 - pad)
            crop = img[y0:y1 + pad, x0:x1 + pad]
            k = KINDS[n % 4]
            plan = [(0, "clean"), (.30, k), (.65, KINDS[(n + 1 + n // 4) % 4]), (1, k)]
            for level, kind in plan:
                out, alpha = damage(crop, level, kind, rng)
                sid = f"{args.prefix}{n:02d}-{kind}-{int(level * 100):03d}"
                cv2.imwrite(str(args.out / "images" / f"{sid}.png"), out)
                rows.append({"id": sid, "box": n, "page": page,
                             "bbox": [x0, y0, x1 + pad, y1 + pad], "kind": kind, "level": level,
                             "words": [[w["w"], state(w["rects"], alpha, x0, y0)] for w in words],
                             "letters": [letter_states(w["w"], w["rects"], alpha, x0, y0) for w in words]})
            n += 1
    with open(args.out / "samples.jsonl", "w") as fh:
        fh.writelines(json.dumps(r) + "\n" for r in rows)
    print(f"{n} boxes, {len(rows)} samples -> {args.out}")


if __name__ == "__main__":
    main()
