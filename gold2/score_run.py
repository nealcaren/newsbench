#!/usr/bin/env python3
"""NewsBench 2.0: a whole-page run (layout and reading) against the checked pages.

    python3 gold2/score_run.py --page <page dir> --answers <answers.jsonl> <run folder with <page id>.txt> ... [--by-page] [--show PAGE]

score_pages.py scores readers on the hand-drawn boxes the text was checked in. A whole-page run has its own boxes, so
here each run of words is looked for anywhere on the page, longest first. Lower is better, in % of the words in print:
  misread    a word read as another (or several) at its place
  missed     print that is nowhere in the run
  repeated   text in the run that is on the page but was already found once
  added      other text in the run that isn't on the page
  errors     the four together
  jumps      breaks in order inside a hand-drawn box, per 1,000 words (the order of the boxes isn't judged)
Only pages with every question answered count. Print marked as can't be read, and fractions, are left out. A "?" letter
takes any reading or none. A word split or joined differently is no error.

--txt <folder> scores runs on NewsBench 1.0 the same way, in place of --page and --answers: each <id>.txt there is a page's
reference. Ignore "jumps" then, since the whole page is one box.
"""
import argparse, json, re, sys
from collections import Counter, defaultdict
from difflib import SequenceMatcher
from pathlib import Path

sys.path.insert(1, str(Path(__file__).resolve().parent.parent))
from compare import tokens
from fourth import put
from score import fill_unread, load_text
from score_pages import LETTER, letters

SKIP = None
ks = lambda text: [k for k, _ in tokens({"text": text})[0]]


def gold(page, answers, fixes=None):
    """{page: [(box id, [text or {"skip": options}])]} for the finished pages, and the pages with questions left"""
    load = lambda f: json.loads((page / f).read_text()) if (page / f).exists() else {}
    rule = load("settled.json") | load("order.json") | load("hyphens.json"); frac = load("fractions.json")
    fixes, got = fixes or {}, {}
    for l in answers.read_text().splitlines():
        if "{" in l:
            r = json.loads(l[l.index("{"):])
            if "id" in r: got[r["id"]] = r.get("data", r).get("spots") or {}
    out, left = defaultdict(list), Counter()
    for d in put(load("data.json"), load("fourth.json")):
        p = d["id"].rsplit("-b", 1)[0]; spots, parts = got.get(d["id"], {}), []
        for x in d["text"]:
            if "t" in x: parts.append(x["t"]); continue
            q, s = x["q"], spots.get(x["q"])
            if q in frac: parts.append({"skip": x["o"]})
            elif s and s.get("unreadable"): parts.append({"skip": x["o"]})
            elif s: parts.append(letters(fixes.get(q, s["text"]), x["o"]))
            elif rule.get(q) is not None: parts.append(x["o"][rule[q]])
            else: left[p] += 1
        out[p].append((d["id"], parts))
    return {p: b for p, b in out.items() if not left[p]}, left


def tiles(g, h, least=3):
    """[(i, j, n)]: runs of the same words, longest first, each word used once. SKIP in g matches nothing."""
    usedg, usedh, out = bytearray(len(g)), bytearray(len(h)), []
    for size in (40, 20, 10, 6, 4, least):
        at = defaultdict(list)
        for j in range(len(h) - size + 1):
            if not any(usedh[j:j + size]): at[tuple(h[j:j + size])].append(j)
        found = []
        for i in range(len(g) - size + 1):
            if usedg[i] or SKIP in g[i:i + size]: continue
            for j in at.get(tuple(g[i:i + size]), ())[:50]:
                if i and j and g[i - 1] == h[j - 1] and not usedg[i - 1] and not usedh[j - 1]: continue
                n = size
                while i + n < len(g) and j + n < len(h) and g[i + n] == h[j + n] and not usedg[i + n] and not usedh[j + n]: n += 1
                found.append((-n, i, j))
        for n, i, j in sorted(found):
            n = -n
            while n and (usedg[i] or usedh[j]): i, j, n = i + 1, j + 1, n - 1       # what a longer run left of it
            m = 0
            while m < n and not usedg[i + m] and not usedh[j + m]: m += 1
            if m >= least:
                usedg[i:i + m] = usedh[j:j + m] = b"\1" * m; out.append((i, j, m))
    return sorted(out), usedg, usedh


def compare(boxes, text):
    """the counts for one page"""
    g, box, skips = [], [], Counter()
    for n, (_, parts) in enumerate(boxes):
        for x in parts:
            if isinstance(x, dict):
                for o in x["skip"]: skips |= Counter(ks(o))
                g.append(SKIP); box.append(n)
                continue
            if LETTER in x: x = fill_unread(f"{' '.join(w or '' for w in g[-3:])} {x}", text).split(" ", len(g[-3:]))[-1]
            k = ks(x); g += k; box += [n] * len(k)
    if a_reference := next((x for _, q in boxes for x in q if isinstance(x, str) and "?" in x and len(boxes) == 1), None):
        g = ks(fill_unread(a_reference, text)); box = [0] * len(g)           # NewsBench 1.0 types an unreadable letter as ?
    h = ks(text)
    size = sum(w is not SKIP for w in g)
    T, ug, uh = tiles(g, h)
    where = {}
    for i, j, n in T:
        for z in range(n): where[i + z] = j + z
    wrong, notes = Counter(), []
    spots = [(-1, -1, 1)] + T + [(len(g), len(h), 1)]
    by_h = sorted(T, key=lambda t: t[1])
    nexth = {t: u for t, u in zip(by_h, by_h[1:])}
    for (i, j, n), (i2, j2, n2) in zip(spots, spots[1:]):     # what stands between two runs in the same order on both sides
        gs, hs = list(range(i + n, i2)), None
        follow = nexth.get((i, j, n)); before = j + n
        if follow == (i2, j2, n2): hs = list(range(j + n, j2))
        elif gs or follow:                                       # the order breaks here: look beside each run
            a = before; b = a
            while b < len(h) and not uh[b] and b - a < len(gs) + 1: b += 1
            hs = list(range(a, b))
        if not gs or not hs: continue
        if "".join(g[x] or "" for x in gs) == "".join(h[x] for x in hs):
            for x in gs: ug[x] = 1
            for x in hs: uh[x] = 1
            continue
        for op, a, b, c, d in SequenceMatcher(None, [g[x] or "\0" for x in gs], [h[x] for x in hs], autojunk=False).get_opcodes():
            G, H = [x for x in gs[a:b] if g[x] is not SKIP], hs[c:d]
            if op == "equal": pass
            elif op == "replace":
                if "".join(g[x] for x in G) != "".join(h[x] for x in H):
                    if len(G) != b - a: pass                     # beside print that isn't scored
                    elif max(len(G), len(H)) > 4 * min(len(G), len(H)) + 2: continue
                    else:
                        wrong["misread"] += max(len(G), len(H)) if min(len(G), len(H)) else 0
                        notes.append(("misread", " ".join(g[x] for x in G), " ".join(h[x] for x in H)))
            else: continue
            for x in G: ug[x] = 1
            for x in H: uh[x] = 1
    # single words and pairs left over: the same word anywhere else on the page
    rest = defaultdict(list)
    for x in range(len(h)):
        if not uh[x]: rest[h[x]].append(x)
    for x in range(len(g)):
        if not ug[x] and g[x] is not SKIP and rest.get(g[x]): uh[rest[g[x]].pop(0)] = 1; ug[x] = 1
    grams = {tuple(g[i:i + 3]) for i in range(len(g) - 2)}
    lost = [x for x in range(len(g)) if not ug[x] and g[x] is not SKIP]
    more = []
    for x in range(len(h)):
        if uh[x]: continue
        if skips[h[x]] > 0: skips[h[x]] -= 1
        else: more.append(x)
    twice = {x for x in more if any(tuple(h[y:y + 3]) in grams for y in range(max(0, x - 2), x + 1))}
    wrong["missed"], wrong["repeated"], wrong["added"] = len(lost), len(twice), len(more) - len(twice)
    for name, xs, t in (("missed", lost, g), ("repeated", sorted(twice), h), ("added", sorted(set(more) - twice), h)):
        run = []
        for x in xs + [10 ** 9]:
            if run and x != run[-1] + 1: notes.append((name, " ".join(t[y] for y in run), boxes[box[run[0]]][0] if name == "missed" else "")); run = []
            run.append(x)
    last = None
    for i in sorted(where):
        if last is not None and box[last] == box[i] and not 0 < where[i] - where[last] <= 30 + i - last: wrong["jumps"] += 1
        last = i
    return size, wrong, notes


def mended(text):
    """mss83434402-9.txt was saved as UTF-8 twice, so its "\u00a3" and dashes read as "\u00c2\u00a3" and "\u00e2\u20ac\u201d" """
    def once(m):
        try: return m[0].encode("cp1252").decode("utf-8")
        except UnicodeError: return m[0]
    return re.sub(r"[\u00c2\u00c3\u00e2][^\x00-\x7f]{1,2}", once, text)


KINDS = ("misread", "missed", "repeated", "added")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--page", type=Path); ap.add_argument("--answers", type=Path); ap.add_argument("--txt", type=Path)
    ap.add_argument("--fixes", type=Path); ap.add_argument("--by-page", action="store_true"); ap.add_argument("--show")
    ap.add_argument("runs", nargs="+", type=Path); a = ap.parse_args()
    if not a.txt and not (a.page and a.answers): ap.error("give --page and --answers, or --txt")
    pages, left = ({f.stem: [(f.stem, [mended(load_text(f))])] for f in sorted(a.txt.glob("*.txt"))}, {}) if a.txt else gold(a.page, a.answers, json.loads(a.fixes.read_text()) if a.fixes else None)
    have = [p for p in pages if all((r / f"{p}.txt").exists() for r in a.runs)]
    print(len(have), "pages scored;", len(pages) - len(have), "finished pages missing from a run;", sum(v > 0 for v in left.values()), "pages with questions left\n")
    print("run".ljust(26), "  words", *(k.rjust(9) for k in ("errors",) + KINDS), "jumps/1000")
    for r in a.runs:
        size, tot = 0, Counter()
        for p in have:
            n, w, notes = compare(pages[p], (r / f"{p}.txt").read_text(encoding="utf-8"))
            size += n; tot += w
            line = lambda name, n, w: print(name.ljust(26), f"{n:7,}", *(f"{100 * v / n:9.2f}" for v in [sum(w[k] for k in KINDS)] + [w[k] for k in KINDS]), f"{1000 * w['jumps'] / n:10.2f}")
            if a.by_page: line("  " + p, n, w)
            if a.show == p:
                for z in sorted(notes, key=lambda z: -len(z[1]))[:60]: print("   ", *z, sep=" | ")
        if size: line(r.name, size, tot)


if __name__ == "__main__":
    main()
