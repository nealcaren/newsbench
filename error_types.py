#!/usr/bin/env python3
"""Sort OCR mistakes into types, by rule, so the same count can be rerun on any pages and any readers.

    python3 error_types.py --bench <repo> --readers glm-ocr-samebox,qwen-plain-samebox      # NewsBench pages
    python3 error_types.py --checked <boxes.jsonl>                                          # checked pages of 2.0
    ... --list out.csv        every mistake, with its context
    ... --judged judged.csv   labels by hand, which replace the rule's (columns print,read,type; id if for one page only)
    ... --lines tesseract-samebox,... also how readers do on words split across two lines. The gold mostly joins them, so
                              readers that keep every line break say which they are; only words one of them read right count
    ... --sample 120 --seed 1 a random sample to label by hand, for testing the rules

boxes.jsonl has a line a box: {"id", "page", "gold", "reads": {"<reader>": text}}; gold2/boxes_for_types.py makes it.
Needs rapidfuzz and wordfreq. error_rates.py turns the counts into rates.

Left out: fractions, and places in docs/reference-doubts.csv, where the scan shows the gold is wrong. Kept apart as kind "cut": print that
runs off the scan, or that the boxes cut through (docs/error-areas.csv, which also marks the ads and market reports by line).

Not word errors (reported apart):
  split      the same letters, as one word or two, or split at a line end
  no box     words every reader lacks (with four or more readers): nobody was given that print
  gold lacks      words most readers have and the gold doesn't (with four or more readers)
  order      the words are there, in another place
Word errors, where the reader's words differ from the print:
  typo fixed      the print has a non-word, the reader a real word within two letters: a misprint put right
  respelled       an old or dialect spelling put in its standard form (chesnut, employes, aout)
  long s          f for the old long s, or the reverse
  number          a number with a wrong digit
  filled in       letters given where the checker could read none (?), or a word cut off at the edge and completed (eptember)
  real word       misread as another real word
  non-word        misread as something that isn't a word
  skipped         print the reader left out
  repeated        words given twice, or again from elsewhere on the page
  stuck           the same few words over and over
  picture         a picture or ornament described in the reader's own words
  scraps          bits of words, mostly from a column cut by the edge of the scan or box
  added           other words that are nowhere on the page: text the reader made up, or print the gold lacks
A rule can't see that the print has a misprint when the misprint is itself a word ("ve" for "vs"); --judged settles those.
"""
import argparse, csv, json, random, re, sys, unicodedata
from collections import Counter, defaultdict
from pathlib import Path

from rapidfuzz.distance import OSA
from wordfreq import zipf_frequency

from score import dehyphenate

FORMAT = ["split", "order", "no box", "gold lacks"]
TYPES = ["typo fixed", "respelled", "long s", "number", "filled in", "real word", "non-word", "skipped", "repeated", "stuck", "picture", "scraps", "added"]
KINDS = ["articles", "ads", "headlines", "tables", "cut"]
# old spelling: modern. Patterns follow below.
OLD = dict(chesnut="chestnut", vallies="valleys", ballance="balance", developes="develops", employes="employees", employe="employee",
           cyder="cider", pedlar="peddler", shew="show", shewn="shown", shews="shows", gaol="jail", waggon="wagon", waggons="wagons",
           publick="public", musick="music", encrease="increase", antient="ancient", chuse="choose", compleat="complete",
           connexion="connection", surprize="surprise", controul="control", despatch="dispatch", despatches="dispatches", clew="clue",
           cigaret="cigarette", cigarets="cigarettes", program="programme", thru="through", tho="though", mediaeval="medieval",
           pittsburg="pittsburgh", wilfull="willful", skilful="skillful", fulfil="fulfill", instal="install", grey="gray")
PICTURE = set("image images figure illustration drawing sketch photograph depicts displays diagram logo shows showing shown shapes detailed spiral decorative symbol divider identical".split())
SHAPES = [(r"our(s|ed|ing|able|ite|er|ers)?$", r"or\1"), (r"ys(e|es|ed|ing)$", r"yz\1"), (r"is(e|es|ed|ing|ation)$", r"iz\1"),
          (r"^(def|off|lic|pret)ence(s?)$", r"\1ense\2"), (r"tre(s?)$", r"ter\1"), (r"ll(ed|ing|er|ers|or|ors)$", r"l\1"), (r"ick$", "ic"), (r"logue(s?)$", r"log\1")]
TOK = re.compile(r"[0-9A-Za-z?'’\x01]*[0-9A-Za-z][0-9A-Za-z?'’\x01]*")
FRACTION = re.compile(r"[\u00bc-\u00be\u2150-\u215e]|\\[dt]?frac\{\d+\}\{\d+\}|(?:1[135]|[1-9]) ?[/\u2044] ?(?:16|32|64|[2-8])(?!\d|/)|(?<![\d-])(?:1[135]|[1-9])-(?:16|32)(?=c|d|\b)(?!-)")   # never asked, never scored
BREAK = re.compile(r"(\w)[-\u00ac\u2010]\s*\n\s*(\w)")                 # a word split across two lines


def zipf(w):
    return zipf_frequency(w, "en")


def real(w):
    return zipf(w) >= 2.5 or len(w) <= 2 and w.isalpha() and zipf(w) >= 3.5


def tokens(text):
    """[(compared form, printed form, what stands before it)]; \\x01 marks where a word was split across two lines"""
    text = text.replace("\u00e2\u201a\u00a4", "\u00a3")           # a pound sign saved in the wrong encoding
    text = unicodedata.normalize("NFKC", FRACTION.sub(" \u00a7 ", text))
    text = dehyphenate(BREAK.sub(lambda m: m[1] + "\x01" * m[0].count("\n") + m[2], text))
    text = "".join(c for c in unicodedata.normalize("NFD", text) if not unicodedata.combining(c)).replace("æ", "ae").replace("œ", "oe")
    out, at = [], 0
    for m in TOK.finditer(text):
        gap, at = text[at:m.start()], m.end()
        w = re.sub(r"[^0-9a-z?]", "", m[0].lower())
        if w.endswith("?") and (zipf(w.rstrip("?")) >= 2 or "?" not in w[:-1] and w[:-1].isdigit()):
            w = w.rstrip("?")                                     # a question, not an unreadable letter
        if w.strip("?"):
            out.append((w.lstrip("?") if re.match(r"\?[a-z]{3}", w) and zipf(w[1:]) >= 2 else w, m[0], gap))
    return out


def tile(g, h):
    """where each word of g is in h, in any order: longest shared runs first, then single words beside a matched run"""
    pos, used = [-1] * len(g), [False] * len(h)
    for n in (12, 6, 4, 3):
        idx = defaultdict(list)
        for j in range(len(h) - n + 1):
            if not any(used[j:j + n]):
                idx[tuple(h[j:j + n])].append(j)
        i = 0
        while i <= len(g) - n:
            if all(pos[k] < 0 for k in range(i, i + n)):
                c = [j for j in idx.get(tuple(g[i:i + n]), ()) if not any(used[j:j + n])]
                if c:
                    prev = next((pos[k] for k in range(i - 1, max(-1, i - 40), -1) if pos[k] >= 0), None)
                    j = min(c, key=lambda x: abs(x - prev)) if prev is not None else c[0]
                    k = 0
                    while i + k < len(g) and j + k < len(h) and pos[i + k] < 0 and not used[j + k] and g[i + k] == h[j + k]:
                        pos[i + k] = j + k; used[j + k] = True; k += 1
                    i += k; continue
            i += 1
    for i in range(len(g)):                                       # single words in step with a neighbour
        if pos[i] < 0:
            c = []
            for d in (-1, 1):
                k = i + d
                while 0 <= k < len(g) and abs(k - i) <= 6 and pos[k] < 0:
                    k += d
                if 0 <= k < len(g) and pos[k] >= 0:
                    e = pos[k] + i - k
                    c += [(abs(j - e), j) for j in range(max(0, e - 6), min(len(h), e + 7)) if not used[j] and h[j] == g[i]]
            if c:
                j = min(c)[1]; pos[i] = j; used[j] = True
    return pos, used


def pair(G, Q):
    """least-cost pairing of two short runs: [(words of G, words of Q)], either side may be empty"""
    INF = 1e9
    cost = [[INF] * (len(Q) + 1) for _ in range(len(G) + 1)]; back = {}
    cost[0][0] = 0
    for i in range(len(G) + 1):
        for j in range(len(Q) + 1):
            c = cost[i][j]
            if c == INF:
                continue
            steps = []
            if i < len(G): steps.append((1, 0, .5))
            if j < len(Q): steps.append((0, 1, .5))
            if i < len(G) and j < len(Q):
                d = OSA.normalized_distance(G[i], Q[j])
                steps.append((1, 1, d if d <= .67 else 1.0001))
                for a, b in ((1, 2), (2, 1), (1, 3), (3, 1)):
                    if i + a <= len(G) and j + b <= len(Q) and "".join(G[i:i + a]) == "".join(Q[j:j + b]):
                        steps.append((a, b, .05))
            for a, b, x in steps:
                if c + x < cost[i + a][j + b] - 1e-9:
                    cost[i + a][j + b] = c + x; back[i + a, j + b] = (i, j)
    out, at = [], (len(G), len(Q))
    while at != (0, 0):
        i, j = back[at]; out.append(((i, at[0]), (j, at[1]))); at = (i, j)
    return out[::-1]


def modern(w, v):
    return OLD.get(w) == v or OLD.get(v) == w or any(re.sub(a, b, w) == v != w or re.sub(a, b, v) == w != v for a, b in SHAPES) and zipf(w) > 0 < zipf(v)


def name(w, v, cut=False):
    """the type of one misread word: w is the print, v the reading"""
    if "?" in w:
        fits = re.fullmatch(w.replace("?", "[a-z0-9]"), v)
        return "filled in" if fits else "real word" if real(v) else "non-word"
    if cut and len(v) > len(w) and (v.startswith(w) or v.endswith(w)) and real(v):
        return "filled in"
    if w.replace("f", "s") == v.replace("f", "s"):
        return "long s"
    if re.search(r"\d", w):
        return "number"
    if modern(w, v):
        return "respelled"
    if len(w) > 2 and zipf(w) < min(3.3, zipf(v) - 1) and v.isalpha() and 0 < len(v) - len(w) <= 4 and v != w + "s" and (v.startswith(w) or v.endswith(w)):
        return "filled in"
    if v.isalpha() and real(v):
        near = OSA.distance(w, v) <= (2 if len(w) > 4 else 1) and not w.startswith(v) and not w.endswith(v)   # judgeth, judge
        return "typo fixed" if near and len(w) > 3 and w not in OLD and zipf(w) < 2 and zipf(v) >= zipf(w) + 1 else "real word"
    return "non-word"


def kinds(toks, areas=()):
    """articles; ads; headlines (capitals outside ads); tables (market reports, or a third or more of the words around it hold a digit);
    cut: print cut off by the edge of the scan, a tear or the edge of the box. areas: [(first line, last line, kind, edge)], from docs/error-areas.csv;
    with an edge (left or right) only the first or last word of each line is cut"""
    dig = [bool(re.search(r"\d", w)) for w, _, _ in toks]
    cap = [f.isupper() and sum(c.isalpha() for c in f) > 1 for _, f, _ in toks]
    at, lines = 1, []
    for _, f, gap in toks:
        at += gap.count("\n"); first = at; at += f.count("\x01"); lines.append((first, at))
    out = []
    for i in range(len(toks)):
        a, b = max(0, i - 7), i + 8
        named = [k for lo, hi, k, edge in areas if lo <= lines[i][0] <= hi and not edge]
        cut = "cut" in named or any(lo <= lines[i][0] <= hi and edge and (
            edge == "left" and (not i or lines[i - 1][1] < lines[i][0]) or edge == "right" and (i + 1 == len(toks) or lines[i + 1][0] > lines[i][0])) for lo, hi, k, edge in areas)
        big = cap[i] and any(cap[max(0, i - 1):i] + cap[i + 1:i + 2]) or cap[i] and len(toks) < 4
        out.append("cut" if cut else named[0] if named else "tables" if sum(dig[a:b]) / len(dig[a:b]) >= .33 else "headlines" if big else "articles")
    return out


def sort_errors(gold, read, areas=()):
    """[{type, print, read, before, kind, run}] for one box or page. run numbers the places; a skip of ten words is one run."""
    gt, ht = tokens(gold), tokens(read)
    g, h = [w for w, _, _ in gt], [w for w, _, _ in ht]
    pos, used = tile(g, h); kind = kinds(gt, areas)
    subs, miss, taken = [], [], set()
    i = 0
    while i < len(g):
        if pos[i] >= 0:
            i += 1; continue
        e = i
        while e < len(g) and pos[e] < 0:
            e += 1
        lo = pos[i - 1] + 1 if i else None; hi = pos[e] if e < len(g) else None
        if lo is None and hi is None:
            lo, hi = 0, len(h)
        elif lo is None or hi is None or not 0 <= hi - lo <= 3 * (e - i) + 12:
            # the neighbours are far apart in the reading: take the free words beside either one
            A = []
            if lo is not None:
                while lo + len(A) < len(h) and not used[lo + len(A)] and len(A) < e - i + 3: A.append(lo + len(A))
            B = []
            if not A and hi is not None:
                while hi - 1 - len(B) >= 0 and not used[hi - 1 - len(B)] and len(B) < e - i + 3: B.append(hi - 1 - len(B))
            span = A or B[::-1]; lo, hi = (span[0], span[-1] + 1) if span else (0, 0)
        js = [j for j in range(lo, hi) if not used[j] and j not in taken]
        if (e - i) * max(1, len(js)) > 250000:
            js = []
        for (a, b), (c, d) in pair(g[i:e], [h[j] for j in js]):
            G, Q = list(range(i + a, i + b)), js[c:d]
            if G and Q:
                subs.append((G, Q)); taken |= set(Q)
            else:
                miss += G
        i = e
    extra = [j for j in range(len(h)) if not used[j] and j not in taken]
    runs = lambda L: [] if not L else [list(L[a:b]) for a, b in zip(*(lambda c: ([0] + c, c + [len(L)]))([n for n in range(1, len(L)) if L[n] != L[n - 1] + 1]))]
    out = []; before = lambda i: " ".join(f.replace("\x01", "") for _, f, _ in gt[max(0, i - 4):i]); n = 0

    def add(t, i, w, v, r):
        k = kind[min(i, len(kind) - 1)] if i is not None else "articles"
        out.append(dict(type=t, print=w, read=v, before=before(i) if i is not None else "", kind=k, run=r, at=i, across=i is not None and i < len(gt) and v != "+" and "\x01" in gt[i][1]))
    for G, Q in subs:
        n += 1; w, v = [g[x] for x in G], [h[x] for x in Q]
        add("split" if "".join(w) == "".join(v) else name(w[0], v[0], kind[G[0]] == "cut"), G[0], " ".join(w), " ".join(v), n)
        out[-1]["across"] = any("\x01" in gt[x][1] for x in G)
        out[-1]["how"] = "hyphen kept" if any("-" in ht[x][2] for x in Q[1:]) else "halves apart" if len(Q) > len(G) else "run together" if len(Q) < len(G) else ""
    left = Counter(h[j] for j in extra); moved = Counter()
    for R in runs(miss):
        n += 1
        for i in R:
            w = g[i]
            if left[w] > 0 and (len(g) < 800 or len(w) > 4 or len(R) > 1):
                left[w] -= 1; moved[w] += 1; add("order", i, w, w, n)
            else:
                add("skipped", i, w, "", n)
    have = set(zip(g, g[1:])); one = Counter(g); back = {p: i for i, p in reversed(list(enumerate(pos))) if p >= 0}
    for R in runs(extra):
        n += 1
        prev = next((back[j] + 1 for j in range(R[0] - 1, max(-1, R[0] - 60), -1) if j in back), None)
        again = lambda j: one[h[j]] and (len(R) < 2 and h[j] in h[max(0, j - 30):j] + h[j + 1:j + 31] or len(R) > 1 and ( j + 1 <= R[-1] and (h[j], h[j + 1]) in have or j > R[0] and (h[j - 1], h[j]) in have))
        W = [h[j] for j in R]; whole = None
        if len(W) >= 8 and len(set(W)) <= max(3, len(W) / 5):
            whole = "stuck"
        elif len(W) >= 4 and sum(w in PICTURE for w in W) >= 2:
            whole = "picture"
        elif sum(map(len, W)) / len(W) < 3 and not any(w.isdigit() for w in W) and sum(not real(w) for w in W) >= len(W) / 4:
            whole = "scraps"
        for j in R:
            if moved[h[j]] > 0:
                moved[h[j]] -= 1; continue
            add(whole or ("repeated" if again(j) else "added"), prev, "", h[j], n)
    return out, Counter(kind)


def hyphens(got, names):
    """how often each reader goes wrong on words split across two lines, against other words of six letters or more"""
    wide = max(map(len, names)) + 1
    print("\nwords split across two lines, against other words of 6+ letters")
    R = {}
    for m in names:
        c = Counter()
        for L, errs, drop in got[m]:
            bad = {}
            for e in errs:
                if e["print"] and e["type"] != "order":
                    parts = e["print"].split(" ")
                    for x in range(len(parts)): bad.setdefault(e["at"] + x, e)
            for i, (w, cut) in L.items():
                if i in drop or not cut and len(w) < 6: continue
                g = "split" if cut else "other"
                c[g] += 1; e = bad.get(i)
                if not e: continue
                v = e["read"]
                how = ("hyphen kept" if e["how"] == "hyphen kept" else "not joined" if e["how"] == "halves apart" else "run together") if e["type"] == "split" else \
                    "left out" if e["type"] == "skipped" else "half dropped" if len(w) - len(v) > 1 and (w.startswith(v) or w.endswith(v)) else "letters wrong"
                c[g, how] += 1
        R[m] = c
    print("".ljust(20), *(m.rjust(wide) for m in names))
    for g in ("split", "other"):
        print((g + " words").ljust(20), *(str(R[m][g]).rjust(wide) for m in names))
        for how in ("hyphen kept", "not joined", "run together", "half dropped", "letters wrong", "left out"):
            print(("  " + how + " %").ljust(20), *(f"{100 * R[m][g, how] / max(1, R[m][g]):.2f}".rjust(wide) for m in names))


def rewrites(gold, read):
    """[(print, reading, what stands before, place)]: phrases put in other words. Candidates only: whether a phrase reads well is judged by eye.
    Two words or more on one side, real words throughout in the reading, and letters too far apart for a misreading."""
    gt, ht = tokens(gold), tokens(read)
    g, h = [w for w, _, _ in gt], [w for w, _, _ in ht]
    pos, used = tile(g, h); out = []; i = 0
    while i < len(g):
        if pos[i] >= 0:
            i += 1; continue
        e = i
        while e < len(g) and pos[e] < 0:
            e += 1
        if i and e < len(g) and 0 < pos[e] - pos[i - 1] - 1 <= 12 and e - i <= 12:
            # words kept inside a changed phrase stay part of it
            G, H = g[i:e], h[pos[i - 1] + 1:pos[e]]
            letters = OSA.normalized_distance("".join(G), "".join(H))
            if max(len(G), len(H)) >= 2 and letters >= .35 and all(w.isalpha() and real(w) for w in H) and max(map(len, H)) > 2 and all(w.isalpha() for w in G):
                out.append((" ".join(G), " ".join(H), " ".join(f for _, f, _ in gt[max(0, i - 5):i]), i))
        i = e
    return out


def boxes(a):
    """(id, gold, {reader: text}, areas)"""
    if a.checked:
        for l in a.checked.read_text().splitlines():
            r = json.loads(l); yield r["id"], r["gold"], r["reads"], [(1, 10 ** 9, r["kind"], "")] if r.get("kind") else []
    else:
        where = defaultdict(list)
        for r in csv.DictReader((Path(__file__).parent / "docs" / "error-areas.csv").open()):
            where[r["page"]].append((int(r["first"]), int(r["last"]), r["kind"], r["edge"]))
        for t in sorted((a.bench / "txt").glob("*.txt")):
            reads = {m: a.bench / "ocr-results" / m / t.name for m in a.readers.split(",")}
            yield t.stem, t.read_text(encoding="utf-8", errors="ignore"), {m: p.read_text(encoding="utf-8", errors="ignore") for m, p in reads.items() if p.exists()}, where[t.stem]


def collect(a):
    """read every page with every reader: (a row for each word gone wrong, words by kind, readers, words seen by reader, errors by page, split words)"""
    judged = {(r.get("id") or "", r["print"], r["read"]): r["type"] for r in csv.DictReader(a.judged.open())} if a.judged else {}
    rows, size, names, seen, got, lines = [], Counter(), [], Counter(), defaultdict(list), {}; a.sizes = defaultdict(Counter)   # words by kind, by page
    for i, gold, reads, areas in boxes(a):
        if a.lines:
            gt = tokens(gold); lines[i] = {}
            for m in a.lines.split(","):
                lt = tokens((a.bench / "ocr-results" / m / f"{i}.txt").read_text(encoding="utf-8", errors="ignore"))
                pos, _ = tile([w for w, _, _ in gt], [w for w, _, _ in lt])
                for n, j in enumerate(pos):
                    if j >= 0 and gt[n][0].isalpha():
                        lines[i][n] = (gt[n][0], "\x01" in lt[j][1] or lines[i].get(n, (0, False))[1])
        for m, t in reads.items():
            if m not in names: names.append(m)
            errs, k = sort_errors(gold, t, areas)
            if m == list(reads)[0]: size += k; a.sizes[i if not a.checked else i.split("-b")[0]] += k
            seen[m] += sum(k.values())
            got[m].append((errs, i))
            for e in errs:
                e.update(id=i, reader=m, rule=e["type"])
                if e["print"] and e["read"] and e["type"] not in FORMAT:
                    e["type"] = judged.get((i, e["print"], e["read"])) or judged.get(("", e["print"], e["read"])) or e["type"]
                rows.append(e)
    rows = [e for e in rows if e["type"] != "leave out"]
    if not a.checked:                                             # places where the scan shows the gold itself is wrong
        doubts = {(r["page"], r["before"], r["reference"]) for r in csv.DictReader((Path(__file__).parent / "docs" / "reference-doubts.csv").open())}
        bad = {(e["id"], e["at"]) for e in rows if (e["id"], e["before"], e["print"]) in doubts}
        rows = [e for e in rows if (e["id"], e["at"]) not in bad or not e["print"]]
    if len(names) >= 4:
        lacks = defaultdict(set)
        for e in rows:
            if e["type"] == "skipped": lacks[e["id"], e["at"]].add(e["reader"])
        for e in rows:
            if e["type"] == "skipped" and len(lacks[e["id"], e["at"]]) == len(names): e["type"] = "no box"
        has = defaultdict(set)
        for e in rows:
            if not e["print"]: has[e["id"], e["read"]].add(e["reader"])
        runs = defaultdict(list)
        for e in rows:
            if not e["print"]: runs[e["id"], e["reader"], e["run"]].append(e)
        for L in runs.values():
            if len(L) > 2 and sum(len(has[e["id"], e["read"]]) > .6 * len(names) for e in L) > .7 * len(L) and L[0]["type"] not in ("stuck", "scraps"):
                for e in L: e["type"] = "gold lacks"
    return rows, size, names, seen, got, lines


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--bench", type=Path); ap.add_argument("--readers", default="")
    ap.add_argument("--checked", type=Path); ap.add_argument("--judged", type=Path)
    ap.add_argument("--list", type=Path); ap.add_argument("--lines"); ap.add_argument("--sample", type=int); ap.add_argument("--seed", type=int, default=1)
    a = ap.parse_args()
    rows, size, names, seen, got, lines = collect(a)
    cols = ["id", "reader", "type", "rule", "kind", "run", "at", "before", "print", "read", "across", "how"]
    if a.list:
        with a.list.open("w", newline="") as f:
            w = csv.DictWriter(f, cols, extrasaction="ignore"); w.writeheader(); w.writerows(rows)
    if a.sample:
        pool = [e for e in rows if e["type"] not in FORMAT]
        for e in random.Random(a.seed).sample(pool, min(a.sample, len(pool))):
            print(e["id"][-12:], e["reader"][:6], f"…{e['before']} [{e['print']}] -> [{e['read']}]", "|", e["type"])
        return
    print(f"{sum(size.values()):,} words;", ", ".join(f"{k} {size[k]:,}" for k in KINDS))
    wide = max(map(len, names)) + 1
    print("type".ljust(12), *(m.rjust(wide) for m in names))
    C = Counter((t, m) for t, m, _, _ in {(e["type"], e["reader"], e["id"], e["run"]) for e in rows})     # places, not words
    lost = Counter(e["reader"] for e in rows if e["type"] == "skipped")
    for t in TYPES:
        print(t.ljust(12), *(str(C[t, m]).rjust(wide) for m in names))
    err = {m: sum(C[t, m] for t in TYPES) for m in names}
    print("all places".ljust(12), *(str(err[m]).rjust(wide) for m in names))
    print("per 1,000".ljust(12), *(f"{1000 * err[m] / seen[m]:.1f}".rjust(wide) for m in names))
    print("skipped wds".ljust(12), *(str(lost[m]).rjust(wide) for m in names))
    for t in FORMAT:
        print(("(" + t + ")").ljust(12), *(str(C[t, m]).rjust(wide) for m in names))
    print("\nword errors (words) per 1,000 words, by kind of print")
    for k in KINDS:
        print(k.ljust(12), *(f"{1000 * sum(e['kind'] == k and e['reader'] == m and e['type'] in TYPES for e in rows) / max(1, size[k]):.1f}".rjust(wide) for m in names))
    if a.lines:
        void = defaultdict(set)
        for e in rows:
            if e["type"] == "no box": void[e["id"]].add(e["at"])
        hyphens({m: [(lines[i], e, void[i]) for e, i in L] for m, L in got.items()}, names)


if __name__ == "__main__":
    main()
