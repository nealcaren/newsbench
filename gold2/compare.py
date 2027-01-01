#!/usr/bin/env python3
"""Find the places where the readers differ and build the data for the checking page.

    python3 gold2/compare.py --dir <dir> --page <page dir> [--seed 20270101] [--full --pilot <pilot dir>] [--keep] [--boxes]

Reads <dir>/reads/{glm-ocr,qwen-plain,paddleocr-vl,doctr}.jsonl and <dir>/images/<id>.png.
Writes <page dir>/data.json and img/<id>.jpg for the page, and <dir>/key.json, which says which reader gave
which option. The key stays out of the page, so the checker can't see it.

Words are compared in lower case without punctuation, line-end hyphens joined, as score.py does. Where all
three main readers agree on the word, its capitals and punctuation come from the majority. docTR only adds
a spot where it found no print under three or more agreed words, or found three or more words nobody else has.
Not spots: the same letters with other spacing at a hyphen, after a stop or in spaced-out letters ("Hand- some",
"said.“That", "J U S T"), the number or length of leader dots, ¢ for c,
29 1/2 or typeset maths for 29½, a space after @ or in an ad's date code ("mh26 1m"),
and a block one reader only put in another place, such as a table read by column. Two readers decide both.

--full, for the 300 patches: a spot-check passage in every second patch, about 10% of the agreed text, and one
planted error in a third of those passages (key.json has the word that was changed), so that the share
caught says how far to trust the check. The patches in --pilot go last, in the page's "pilot" set.

--keep adds a later batch: patches already in the page's data.json stay exactly as they are and keep their
place, so saved answers still fit, and the new ones follow. A patch without all four readings is left out.

--boxes, for full pages cut into boxes: no spot checks, and the boxes stay in the order of pages.jsonl.
"""
import argparse, json, random, re, unicodedata
from collections import Counter
from pathlib import Path

from rapidfuzz.distance import Levenshtein

MAIN, ALARM, RUN, PASSAGE = ["glm-ocr", "qwen-plain", "paddleocr-vl"], "doctr", 3, 30
NOTE = re.compile(r"<[^>]{1,80}>|^```\w*$|!\[.*?\]\(.*?\)", re.M)


TIGHT = "\u2060"                                             # marks a dash with no space after it


def join(words):
    return " ".join(words).replace(TIGHT + " ", "").replace(TIGHT, "")


def key(w):
    w = unicodedata.normalize("NFKC", w).lower().replace("æ", "ae").replace("œ", "oe").replace("ſ", "s").replace("¢", "c")
    return re.sub(r"[^0-9a-z]+", "", unicodedata.normalize("NFD", w))


FRACS = {"1/2": "½", "1/4": "¼", "3/4": "¾", "1/8": "⅛", "3/8": "⅜", "5/8": "⅝", "7/8": "⅞"}
FRAC = "(" + "|".join(FRACS) + r")(?![\d/])"


def plain(text):
    """One way of typing a price: $29\\frac{1}{2}c$, 29 1/2c and 291/2c are 29½c, and $2@ 3 is $2@3."""
    def math(m):
        t = re.sub(r"\\frac\s*\{\s*(\d+)\s*\}\s*\{\s*(\d+)\s*\}", r" \1/\2 ", m[1])
        t = re.sub(r"\^\s*\{?\s*(\d/\d)\s*\}?", r" \1 ", t)
        return t.replace("\\", "")
    text = text.replace("\\$", "\x01")                          # a printed dollar sign inside typeset maths
    text = re.sub(r"\$([^$]*[\\^\x01][^$]*)\$", math, text)
    if "\\frac" in text:                                     # maths that was opened and never closed
        text = math(re.match(r"(.*)", re.sub(r"\$(?=\s)", " ", text), re.S))
    text = re.sub(r"\x01\s*", "$", text)
    text = re.sub(r"(?<![\d/])(\d*?)" + FRAC, lambda m: m[1] + FRACS[m[2]], text)
    text = re.sub(r"(?<=\d)[ \t]+(?=[½¼¾⅛⅜⅝⅞])|(?<=[½¼¾⅛⅜⅝⅞])[ \t]+(?=[cd]\b|[@;,]|\.(?!\.))", "", text)
    text = re.sub(r"(?<=[\d½¼¾⅛⅜⅝⅞])\s*@\s*(?=[\d$.½¼¾⅛⅜⅝⅞])", "@", text)
    return re.sub(r"(?:\s\.{2,}(?=\s|$)){6,}", " ...", text)                            # a reader stuck on leader dots


def tokens(read):
    """[(compared form, printed form)]. A reply that loops is cut where it starts repeating."""
    text = plain(NOTE.sub(" ", read.get("text", "")))
    text = re.sub(r"(\w)[-\u00ad\u2010\u00ac]\s*\n\s*(\w)", r"\1\2", text)
    text = re.sub(r"([\u2012-\u2015])(?=\S)", r"\1" + TIGHT + " ", text)          # words on both sides of a dash are two words
    text = re.sub(r"(?<=\w)(\.{2,})(?=[^\s.])", r"\1 ", text)                           # so are words on both sides of leader dots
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
            segs.append(("spot", gaps))
        if i < len(base):
            forms = Counter(r[q][1] for r, q in zip(reads, at))
            top = max(forms.values())
            word = next(r[q] for r, q in zip(reads, at) if forms[r[q][1]] == top)
            if segs and segs[-1][0] == "agreed":
                segs[-1][1].append(word)
            else:
                segs.append(("agreed", [word]))
        prev = at
    return tidy(segs)


def tidy(segs):
    """Settle the spots where two readers agree and the third differs in spacing or place only."""
    ks = lambda g: [k for k, _ in g]
    spots = [s for kind, s in segs if kind == "spot"]

    def pair(s):
        """(what two readers agree on, the third reader's number)"""
        for r in range(3):
            a, b = (s[x] for x in range(3) if x != r)
            if ks(a) == ks(b) != ks(s[r]):
                return a, r
        return None, None

    moved = []
    for s in spots:
        two, r = pair(s)
        if not two or s[r] or sum(map(len, ks(two))) < 4:
            continue
        for o in spots:                                         # the missing words, inside a longer block of the same reader
            g, rest = o[r], max(len(o[x]) for x in range(3) if x != r)
            at = next((i for i in range(len(g) - len(two) + 1) if ks(g)[i:i + len(two)] == ks(two)), None)
            if o is not s and at is not None and len(g) - rest >= RUN or (o, r) in moved and at is not None:
                o[r] = g[:at] + g[at + len(two):]
                s[r] = two; moved.append((o, r))
                break
    out = []
    for kind, s in segs:
        if kind == "spot":
            same = len({tuple(ks(g)) for g in s}) == 1
            two, _ = pair(s)
            loose = any("-" in w.strip("-") or w.endswith("-") or re.search(r"[.,;:][\"“”'‘’]*([A-Za-z]{2}|\d)", w) or re.search(r"\d[a-z]|[a-z]\d", k) or (len(k) == 1 and k.isalpha() and k not in "aio") for g in s for k, w in g)
            if same or two and loose and len({"".join(ks(g)) for g in s}) == 1:
                kind, s = "agreed", list(two or s[0])
                if not s:
                    continue
        if kind == "agreed" and out and out[-1][0] == "agreed":
            out[-1][1].extend(s)
        else:
            out.append((kind, s))
    return [(kind, [[w for _, w in g] for g in s] if kind == "spot" else s) for kind, s in out]


def alarms(segs, doc):
    """Split agreed text where docTR saw no print, and add print only docTR saw."""
    flat = [w for k, s in segs if k == "agreed" for w in s]
    m, out, n = match(flat, doc), [], 0
    used = {j for j in m if j is not None}
    spare = {k for j, (k, _) in enumerate(doc) if j not in used}                # docTR's words without a place, and the
    lost = {k for x, (k, _) in enumerate(flat) if m[x] is None}                 # readers' words docTR has no place for:
    lost |= {key(w) for kind, s in segs if kind == "spot" for g in s for w in g}        # found in both, they only moved
    for kind, s in segs:
        if kind == "spot":
            out.append((kind, s)); continue
        run = []
        def flush():
            nonlocal run
            lo = max((m[x] for x in range(run[0]) if m[x] is not None), default=-1) if run else 0
            hi = min((m[x] for x in range(run[-1] + 1, len(flat)) if m[x] is not None), default=len(doc)) if run else 0
            seen = sum(len(k) for k, _ in doc[lo + 1:hi]) if run else 0
            seen = max(seen, sum(len(flat[x][0]) for x in run if flat[x][0] in spare))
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
            if nxt is not None and sum(k not in lost for k, _ in doc[m[x] + 1:nxt]) >= RUN:          # neighbours agreed, docTR has words between
                out.append(("extra", [w for _, w in doc[m[x] + 1:nxt]]))
        flush()
        n += len(s)
    return out


def place(out, check, read):
    """Put the band at the height where docTR saw the neighbouring words, if it saved word boxes; large type
    makes the count of words a poor guide. check is the spot check's (first, last) agreed word."""
    boxes = [(key(w[0]), (w[2] + w[4]) / 2) for w in read.get("words", []) if key(w[0])]
    if not boxes or not read.get("size"):
        return None
    flat, spots = [], []
    for x in out:
        if "t" in x:
            flat += [(key(w), w) for w in x["t"].split() if key(w)]
        else:
            spots.append((x, len(flat)))
    m = match(flat, boxes)
    known = [i for i, j in enumerate(m) if j is not None]
    height = lambda ids: round(sorted(boxes[m[i]][1] for i in ids)[len(ids) // 2] / read["size"][1], 3)
    if len(known) < 3:
        return None
    for x, n in spots:
        x["y"] = height(sorted(known, key=lambda i: abs(i - n + .5))[:3])
    inside = [i for i in known if check and check[0] <= i < check[1]]
    return height(inside) if inside else None


SWAPS = [("e", "c"), ("c", "e"), ("h", "b"), ("n", "u"), ("u", "n"), ("a", "o"), ("o", "a"), ("i", "l"), ("t", "l"), ("r", "t")]


def plant(text, rng):
    """(text with one letter of one word changed the way print is misread, the word, what it became)"""
    words = text.split(" ")
    can = [(i, j, b) for i, w in enumerate(words) if re.fullmatch(r"[A-Za-z]?[a-z]{4,}[.,;:]?", w)
           for j in range(1, len(w)) for a, b in SWAPS if w[j] == a]
    if not can:
        return text, None, None
    i = rng.choice(sorted({c[0] for c in can}))
    _, j, b = rng.choice([c for c in can if c[0] == i])
    old = words[i]; words[i] = old[:j] + b + old[j + 1:]
    return " ".join(words), old, words[i]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=20270101)
    ap.add_argument("--full", action="store_true")
    ap.add_argument("--pilot", type=Path)
    ap.add_argument("--keep", action="store_true")
    ap.add_argument("--boxes", action="store_true")
    a = ap.parse_args()
    pilot = {json.loads(l)["id"] for l in open(a.pilot / "pages.jsonl")} if a.pilot else set()
    from PIL import Image
    (a.page / "img").mkdir(parents=True, exist_ok=True)
    reads = {m: {r["id"]: r for r in map(json.loads, open(a.dir / "reads" / f"{m}.jsonl"))} for m in MAIN + [ALARM]}
    pages = {r["id"]: r for r in map(json.loads, open(a.dir / "pages.jsonl"))}
    data, keys, old = [], {}, []
    if a.keep:
        old = json.loads((a.page / "data.json").read_text())
        before = json.loads((a.dir / "key.json").read_text())
        keys = {d["id"]: before[d["id"]] for d in old}
    for sid in pages:
        if sid in keys:
            continue
        if not (a.dir / "images" / f"{sid}.png").exists():
            print("no patch", sid); continue
        if any(sid not in reads[m] for m in reads):
            print("not read yet", sid); continue
        rng = random.Random(f"{a.seed}-{sid}-check")
        cut = {m: tokens(reads[m].get(sid, {})) for m in reads}
        segs = alarms(split([cut[m][0] for m in MAIN]), cut[ALARM][0])
        out, k = [], {}
        total = sum(len(s) if kind in ("agreed", "alarm") else max(map(len, s)) if kind == "spot" else 0 for kind, s in segs)
        at = 0
        for kind, s in segs:
            if kind == "agreed":
                out.append({"t": join(w for _, w in s), "n": len(s)}); at += len(s); continue
            opts = {}
            if kind == "spot":
                for m, words in zip(MAIN, s):
                    opts.setdefault(" ".join(key(w) for w in words), (join(words), []))[1].append(m)
                size = max(map(len, s))
            else:
                opts = {"x": (join(s), MAIN if kind == "alarm" else [ALARM]), "": ("", [ALARM] if kind == "alarm" else MAIN)}
                size = len(s) if kind == "alarm" else 0
            o = list(opts.values()); rng.shuffle(o)
            q = f"{sid}-s{len(k) + 1}"
            k[q] = {"kind": kind, "options": [{"text": t, "readers": r} for t, r in o]}
            out.append({"q": q, "o": [t for t, _ in o], "y": round((at + size / 2) / max(total, 1), 3)})
            at += size
        # spot check: PASSAGE words in a row from a random start, disagreements shown as gaps
        line = [w for x in out for w in (x["t"].split(" ") if "t" in x else ["[…]"])]
        check, planted = None, None
        more = random.Random(f"{a.seed}-{sid}-full")            # its own draws, so the spots' order of options stays as it was
        wanted = not a.boxes and (not a.full or sid in pilot or more.random() < .5)
        if wanted and sum(w != "[…]" for w in line) >= 5:
            need = min(PASSAGE, sum(w != "[…]" for w in line))
            starts = [i for i, w in enumerate(line) if w != "[…]" and sum(v != "[…]" for v in line[i:]) >= need]
            i = j = rng.choice(starts); got = 0
            while got < need:
                got += line[j] != "[…]"; j += 1
            check = {"t": " ".join(line[i:j]), "y": round((i + j) / 2 / len(line), 3), "n": got}
            n = sum(bool(key(w)) for w in line[:i])
            check["y"] = place(out, (n, n + sum(bool(key(w)) for w in line[i:j])), reads[ALARM].get(sid, {})) or check["y"]
            if a.full and sid not in pilot and more.random() < 1 / 3:
                check["t"], was, new = plant(check["t"], more)
                planted = was and {"was": was, "shown": new}
        im = Image.open(a.dir / "images" / f"{sid}.png").convert("L")
        if im.width > 1400:
            im = im.resize((1400, round(im.height * 1400 / im.width)), Image.LANCZOS)
        im.save(a.page / "img" / f"{sid}.jpg", quality=85)
        data.append({"id": sid, "date": pages[sid]["date"], "title": pages[sid]["title"], "w": im.width, "h": im.height,
                     "text": out, "check": check, **({"pilot": True} if sid in pilot else {})})
        keys[sid] = {"spots": k, "planted": planted, "looped": [m for m in cut if cut[m][1]], "words": {m: len(cut[m][0]) for m in cut}}
        print(sid, keys[sid]["words"], "spots", len(k), dict(Counter(v["kind"] for v in k.values())), "looped", keys[sid]["looped"])
    if not a.boxes:
        random.Random(a.seed).shuffle(data)                     # not in date order, so tiredness doesn't land on one period
    data = old + data
    data.sort(key=lambda d: d.get("pilot", False))
    (a.page / "data.json").write_text(json.dumps(data, ensure_ascii=False, indent=0))
    (a.dir / "key.json").write_text(json.dumps(keys, ensure_ascii=False, indent=1))
    print("passages", sum(bool(d["check"]) for d in data), "words", sum(d["check"]["n"] for d in data if d["check"]),
          "planted", sum(bool(v["planted"]) for v in keys.values()))
    print("spots", sum(len(v["spots"]) for v in keys.values()))


if __name__ == "__main__":
    main()
