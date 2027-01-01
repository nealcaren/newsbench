#!/usr/bin/env python3
"""Find the places where the readers differ and build the data for the checking page.

    python3 gold2/compare.py --dir <dir> --page <page dir> [--seed 20270101]

Reads <dir>/reads/{glm-ocr,qwen-plain,paddleocr-vl,doctr}.jsonl and <dir>/images/<id>.png.
Writes <page dir>/data.json and img/<id>.jpg for the page, and <dir>/key.json, which says which reader gave
which option. The key stays out of the page, so the checker can't see it.

Words are compared in lower case without punctuation, line-end hyphens joined, as score.py does. Where all
three main readers agree on the word, its capitals and punctuation come from the majority. docTR only adds
a spot where it found no print under three or more agreed words, or found three or more words nobody else has.
"""
import argparse, json, random, re, unicodedata
from collections import Counter
from pathlib import Path

from rapidfuzz.distance import Levenshtein

MAIN, ALARM, RUN, PASSAGE = ["glm-ocr", "qwen-plain", "paddleocr-vl"], "doctr", 3, 30
NOTE = re.compile(r"<[^>]{1,80}>|^```\w*$|!\[.*?\]\(.*?\)", re.M)


def key(w):
    w = unicodedata.normalize("NFKC", w).lower().replace("æ", "ae").replace("œ", "oe").replace("ſ", "s")
    return re.sub(r"[^0-9a-z]+", "", unicodedata.normalize("NFD", w))


def tokens(read):
    """[(compared form, printed form)]. A reply that loops is cut where it starts repeating."""
    text = NOTE.sub(" ", read.get("text", ""))
    text = re.sub(r"(\w)[-\u00ad\u2010\u00ac]\s*\n\s*(\w)", r"\1\2", text)
    out = []
    for w in text.split():
        if key(w):
            out.append((key(w), w))
        elif out:
            out[-1] = (out[-1][0], out[-1][1] + " " + w)
    if read.get("finish") == "length":
        ks = [k for k, _ in out]
        for size in range(1, 60):
            tail = ks[-size:]
            reps = 1
            while ks[-size * (reps + 1):-size * reps or None] == tail:
                reps += 1
            if reps >= 4:
                return out[:len(out) - size * (reps - 1)], True
        return out, True
    return out, False


def match(a, b):
    m = [None] * len(a)
    for t, i1, i2, j1, _ in Levenshtein.opcodes([k for k, _ in a], [k for k, _ in b]):
        if t == "equal":
            for d in range(i2 - i1):
                m[i1 + d] = j1 + d
    return m


def split(reads):
    """[("agreed", [words]) | ("spot", {reader: [words]})] in order."""
    base, others = reads[0], reads[1:]
    maps = [match(base, o) for o in others]
    segs, prev = [], [-1] * len(reads)
    for i in range(len(base) + 1):
        if i < len(base) and any(m[i] is None for m in maps):
            continue
        at = [i] + [m[i] if i < len(base) else len(o) for m, o in zip(maps, others)]
        gaps = [r[p + 1:q] for r, p, q in zip(reads, prev, at)]
        if any(gaps):
            segs.append(("spot", [[w for _, w in g] for g in gaps]))
        if i < len(base):
            forms = Counter(r[q][1] for r, q in zip(reads, at))
            top = max(forms.values())
            word = next(r[q] for r, q in zip(reads, at) if forms[r[q][1]] == top)
            if segs and segs[-1][0] == "agreed":
                segs[-1][1].append(word)
            else:
                segs.append(("agreed", [word]))
        prev = at
    return segs


def alarms(segs, doc):
    """Split agreed text where docTR saw no print, and add print only docTR saw."""
    flat = [w for k, s in segs if k == "agreed" for w in s]
    m, out, n = match(flat, doc), [], 0
    used = [j for j in m if j is not None]
    for kind, s in segs:
        if kind == "spot":
            out.append((kind, s)); continue
        run = []
        def flush():
            nonlocal run
            lo = max((m[x] for x in range(run[0]) if m[x] is not None), default=-1) if run else 0
            hi = min((m[x] for x in range(run[-1] + 1, len(flat)) if m[x] is not None), default=len(doc)) if run else 0
            seen = sum(len(k) for k, _ in doc[lo + 1:hi]) if run else 0
            if len(run) >= RUN and seen < .3 * sum(len(flat[x][0]) for x in run):
                out.append(("alarm", [flat[x][1] for x in run]))
            else:
                for x in run:
                    add(flat[x])
            run = []
        def add(w):
            if out and out[-1][0] == "agreed":
                out[-1][1].append(w)
            else:
                out.append(("agreed", [w]))
        for x in range(n, n + len(s)):
            if m[x] is None:
                run.append(x); continue
            flush()
            add(flat[x])
            nxt = m[x + 1] if x + 1 < n + len(s) else None
            if nxt is not None and nxt - m[x] - 1 >= RUN:          # neighbours agreed, docTR has words between
                out.append(("extra", [w for _, w in doc[m[x] + 1:nxt]]))
        flush()
        n += len(s)
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=20270101)
    a = ap.parse_args()
    from PIL import Image
    (a.page / "img").mkdir(parents=True, exist_ok=True)
    reads = {m: {r["id"]: r for r in map(json.loads, open(a.dir / "reads" / f"{m}.jsonl"))} for m in MAIN + [ALARM]}
    pages = {r["id"]: r for r in map(json.loads, open(a.dir / "pages.jsonl"))}
    data, keys = [], {}
    for sid in pages:
        if not (a.dir / "images" / f"{sid}.png").exists():
            print("no patch", sid); continue
        rng = random.Random(f"{a.seed}-{sid}-check")
        cut = {m: tokens(reads[m].get(sid, {})) for m in reads}
        segs = alarms(split([cut[m][0] for m in MAIN]), cut[ALARM][0])
        out, k = [], {}
        total = sum(len(s) if kind in ("agreed", "alarm") else max(map(len, s)) if kind == "spot" else 0 for kind, s in segs)
        at = 0
        for kind, s in segs:
            if kind == "agreed":
                out.append({"t": " ".join(w for _, w in s), "n": len(s)}); at += len(s); continue
            opts = {}
            if kind == "spot":
                for m, words in zip(MAIN, s):
                    opts.setdefault(" ".join(key(w) for w in words), (" ".join(words), []))[1].append(m)
                size = max(map(len, s))
            else:
                opts = {"x": (" ".join(s), MAIN if kind == "alarm" else [ALARM]), "": ("", [ALARM] if kind == "alarm" else MAIN)}
                size = len(s) if kind == "alarm" else 0
            o = list(opts.values()); rng.shuffle(o)
            q = f"{sid}-s{len(k) + 1}"
            k[q] = {"kind": kind, "options": [{"text": t, "readers": r} for t, r in o]}
            out.append({"q": q, "o": [t for t, _ in o], "y": round((at + size / 2) / max(total, 1), 3)})
            at += size
        # spot check: PASSAGE words in a row from a random start, disagreements shown as gaps
        line = [w for x in out for w in (x["t"].split(" ") if "t" in x else ["[…]"])]
        check = None
        if sum(w != "[…]" for w in line) >= 5:
            need = min(PASSAGE, sum(w != "[…]" for w in line))
            starts = [i for i, w in enumerate(line) if w != "[…]" and sum(v != "[…]" for v in line[i:]) >= need]
            i = j = rng.choice(starts); got = 0
            while got < need:
                got += line[j] != "[…]"; j += 1
            check = {"t": " ".join(line[i:j]), "y": round((i + j) / 2 / len(line), 3), "n": got}
        im = Image.open(a.dir / "images" / f"{sid}.png").convert("L")
        if im.width > 1400:
            im = im.resize((1400, round(im.height * 1400 / im.width)), Image.LANCZOS)
        im.save(a.page / "img" / f"{sid}.jpg", quality=85)
        data.append({"id": sid, "date": pages[sid]["date"], "title": pages[sid]["title"], "w": im.width, "h": im.height,
                     "text": out, "check": check})
        keys[sid] = {"spots": k, "looped": [m for m in cut if cut[m][1]], "words": {m: len(cut[m][0]) for m in cut}}
        print(sid, keys[sid]["words"], "spots", len(k), dict(Counter(v["kind"] for v in k.values())), "looped", keys[sid]["looped"])
    random.Random(a.seed).shuffle(data)                     # not in date order, so tiredness doesn't land on one period
    (a.page / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=0))
    (a.dir / "key.json").write_text(json.dumps(keys, ensure_ascii=False, indent=1))
    print("spots", sum(len(v["spots"]) for v in keys.values()))


if __name__ == "__main__":
    main()
