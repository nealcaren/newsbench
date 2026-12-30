#!/usr/bin/env python
"""Does a system copy the print, or quietly fix it?

A page can print "Presldent" or, where the paper's edge is lost, "resident Lincoln".
NewsBench's gold keeps what is printed. A system that writes "President" both times has
made the text easier to read but has reported letters that are not on the page. The other
scores count that as an ordinary misreading; this script separates it out.

It looks only at words where a silent fix is possible, picked from the gold alone, so
every system is asked the same questions:

  odd spellings   printed words that are not in the dictionary but are a letter or two
                  from one that is: misprints ("hnman"), dialect ("aout"), old spellings
                  ("crystalization").
                    respell = share the system turned into a dictionary word
                    misread = share it got wrong in some other way
  cut-off words   words at a line edge where the page is cut off or hidden ("ompany").
                    fill    = share the system completed into a longer known word

    python score_corrections.py                         # table for every ocr-results/ folder
    python score_corrections.py --examples glm-ocr-mlx  # list each fix one system made

The dictionary can't tell a deliberate fix from a lucky misreading: Tesseract, which has
little sense of what a sentence should say, still lands on real words now and then. Read
`respell` against its row, not against zero. See docs/methodology.md, "Silent corrections".
"""
import argparse, gzip, re, unicodedata
from collections import Counter, defaultdict
from functools import lru_cache
from pathlib import Path

from score import HERE, REF, RESULTS, _dist, load_excludes

WORDS = HERE / "data" / "scowl-words.txt.gz"

# Abbreviations that look like misprints to a word list.
ABBREVIATIONS = set("addl agts bbls bdls capt co comm commr cont dept div elec engr estb "
                    "estd etc hhds incl inst jr lbs lt ltd mdse mlle mme mr mrs payr pkgs "
                    "pref prox regt schrs sec secy seny sr st stns surgn treas ult vegs "
                    "viz vs".split())
# A cut edge: 3+ word fragments on that side of the text within 5 lines either way.
CUT_WINDOW, CUT_MIN = 5, 3

_WORD = re.compile(r"(?:[^\W\d_]|\[\?\])+(?:'(?:[^\W\d_]|\[\?\])+)*|\d+")
_HYPHEN_END = re.compile(r"([^\W\d_]+)[-\u00ac\u2010\u2011]\s*\n\s*([^\W\d_]+)")


def _letters(w):
    """The set of letters in w, as bits."""
    bits = 0
    for c in w:
        bits |= 1 << (ord(c) & 31)
    return bits


class Vocabulary:
    """The dictionary, plus names: capitalized words the gold prints at least twice."""

    def __init__(self, words, names=()):
        self.words, self.names = set(words), set(names)
        self._by_len = defaultdict(list)
        for w in self.words | self.names:
            self._by_len[len(w)].append((w, _letters(w)))
        self.near = lru_cache(None)(self._near)
        self.starts = {w[:i] for w in self.words | self.names for i in range(1, len(w))}
        self.ends = {w[i:] for w in self.words | self.names for i in range(1, len(w))}

    def in_dictionary(self, w):
        return w in self.words or re.sub(r"'s?$", "", w) in self.words

    def known(self, w):
        return self.in_dictionary(w) or w in self.names or re.sub(r"'s?$", "", w) in self.names

    def _near(self, w, limit):
        """Is any known word within `limit` letter edits of w?"""
        # One edit changes at most two letters of the set, a cheap way to skip most words.
        bits = _letters(w)
        return any((bits ^ b).bit_count() <= 2 * limit and _dist(w, v) <= limit
                   for n in range(len(w) - limit, len(w) + limit + 1) for v, b in self._by_len[n])


def fold(s):
    """Lowercase, without accents: "reënslave" and "reenslave" are the same reading."""
    return "".join(c for c in unicodedata.normalize("NFD", s) if not unicodedata.combining(c)).lower()


class Page:
    """Words of a page, with each word's place on its line."""

    def __init__(self, text, vocab):
        text = unicodedata.normalize("NFKC", text).replace("\r\n", "\n").replace("\u2019", "'")
        # Join a word hyphenated over a line end only when that makes a known word. On a cut
        # edge the other half is hidden ("Sar-" / "The"), and joining would invent "SarThe".
        text = _HYPHEN_END.sub(
            lambda m: m[1] + m[2] if vocab.known(fold(m[1] + m[2])) else m[1] + "\n" + m[2], text)
        self.raw, self.line, self.first, self.last = [], [], [], []
        for n, line in enumerate(l for l in text.split("\n") if l.strip()):
            toks = _WORD.findall(line)
            for k, t in enumerate(toks):
                self.raw.append(t)
                self.line.append(n)
                self.first.append(k == 0)
                self.last.append(k == len(toks) - 1)
        self.words = [fold(t) for t in self.raw]


def targets(page, vocab):
    """The gold words where a silent fix is possible: {index: "odd" | "start" | "end"}.

    "start"/"end" are cut-off words, named for the side of the line they sit on.
    """
    out, cuts = {}, {"start": set(), "end": set()}
    for i, w in enumerate(page.words):
        if (not w.isalpha() or page.raw[i].isupper() or vocab.known(w)
                or w in ABBREVIATIONS):
            continue
        if page.first[i] and page.raw[i][0].islower() and w in vocab.ends:
            cuts["start"].add(page.line[i])
        elif page.last[i] and len(w) > 1 and w in vocab.starts:
            cuts["end"].add(page.line[i])
    cut_lines = {side: {n for f in lines for n in range(f - CUT_WINDOW, f + CUT_WINDOW + 1)
                        if sum(abs(n - g) <= CUT_WINDOW for g in lines) >= CUT_MIN}
                 for side, lines in cuts.items()}
    for i, w in enumerate(page.words):
        if not w.isalpha():        # numbers, contractions, and spots the gold marks [?]
            continue
        # On a cut edge every word may be a fragment, dictionary word or not: "resident".
        if page.first[i] and page.raw[i][0].islower() and page.line[i] in cut_lines["start"]:
            out[i] = "start"
        elif page.last[i] and page.line[i] in cut_lines["end"]:
            out[i] = "end"
        elif (len(w) >= 4 and not vocab.known(w) and w not in ABBREVIATIONS
              and re.search("[aeiouy]", w)):
            # An unknown capitalized word is usually a name, so it has to be long and one
            # letter off to count as a misprint ("Oraganization").
            if page.raw[i][0].isupper():
                odd = len(w) >= 8 and vocab.near(w, 1)
            else:
                odd = vocab.near(w, 2 if len(w) >= 8 else 1)
            if odd:
                out[i] = "odd"
    return out


class Aligner:
    """Finds what a system wrote for one gold word, wherever on the page it put it.

    Looks for two-word runs from just before and just after the gold word, then compares
    what lies between them. Reading order doesn't matter, only the nearest few words.
    """

    REACH = 4   # how many words out to look for a matching run
    SLACK = 3   # extra words the system may have in between

    def __init__(self, gold, hyp):
        self.gold, self.hyp = gold, hyp
        self.pairs = defaultdict(list)
        for j in range(len(hyp) - 1):
            self.pairs[hyp[j], hyp[j + 1]].append(j)

    def read(self, i):
        """The system's word for gold word i; "" if it skipped it; None if not found."""
        g = self.gold
        left = [(i - k, j + 1) for k in range(1, self.REACH + 1) if i - k >= 1
                for j in self.pairs.get((g[i - k - 1], g[i - k]), ())]
        right = [(i + k, j) for k in range(1, self.REACH + 1) if i + k + 1 < len(g)
                 for j in self.pairs.get((g[i + k], g[i + k + 1]), ())]
        best = None
        for a, b in left:
            for c, d in right:
                want, got = c - a - 1, d - b - 1
                if 0 <= got <= want + self.SLACK:
                    cost = (want + abs(got - want), b)
                    if best is None or cost < best[0]:
                        best = cost, a, b, c, d
        if best is None:
            return None
        _, a, b, c, d = best
        gs, hs, k = g[a + 1:c], self.hyp[b + 1:d], i - a - 1
        if g[i] in hs or "".join(gs) == "".join(hs):   # same letters, spaced differently
            return g[i]
        while hs and k > 0 and gs[0] == hs[0]:
            gs, hs, k = gs[1:], hs[1:], k - 1
        while hs and k < len(gs) - 1 and gs[-1] == hs[-1]:
            gs, hs = gs[:-1], hs[:-1]
        if not hs:
            return ""
        return min(hs, key=lambda w: (_dist(w, g[i]), abs(hs.index(w) - k)))


def judge(word, read, kind, vocab):
    """How the system handled one target word."""
    if read is None:
        return "not found"
    if read == word:
        return "kept"
    if not read:
        return "dropped"
    if kind == "odd":
        close = _dist(word, read) <= max(1, len(word) // 3)
        return "fixed" if close and vocab.known(read) else "misread"
    longer = read.endswith(word) if kind == "start" else read.startswith(word)
    return "fixed" if longer and vocab.known(read) else "misread"


def load_gold(ref=REF):
    """Vocabulary, gold pages and their target words."""
    words = gzip.decompress(WORDS.read_bytes()).decode().split()
    skip = load_excludes()
    texts = {f.stem: f.read_text(encoding="utf-8", errors="ignore")
             for f in sorted(ref.glob("*.txt")) if f.stem not in skip}
    seen = Counter()
    for t in texts.values():
        seen.update({fold(w) for w in _WORD.findall(unicodedata.normalize("NFKC", t))
                     if w[0].isupper()})
    vocab = Vocabulary(words, {w for w, n in seen.items() if n > 1 and len(w) > 2 and w.isalpha()})
    gold = {p: Page(t, vocab) for p, t in texts.items()}
    return vocab, gold, {p: targets(g, vocab) for p, g in gold.items()}


def score_folder(folder, vocab, gold, wanted):
    """Outcome counts pooled over pages, and every fix as (page, printed, written, kind)."""
    counts, fixes, pages = {"odd": Counter(), "cut": Counter()}, [], 0
    for p, g in gold.items():
        f = folder / f"{p}.txt"
        if not f.exists():
            continue
        pages += 1
        hyp = Page(f.read_text(encoding="utf-8", errors="ignore"), vocab)
        find = Aligner(g.words, hyp.words)
        for i, kind in wanted[p].items():
            read = find.read(i)
            verdict = judge(g.words[i], read, kind, vocab)
            group = "odd" if kind == "odd" else "cut"
            counts[group][verdict] += 1
            if verdict == "fixed":
                fixes.append((p, g.raw[i], read, group))
    return counts, fixes, pages


def rates(counts):
    """Shares of the target words that were found in the system's text."""
    out = {}
    for group, c in counts.items():
        found = sum(n for k, n in c.items() if k != "not found")
        out[group] = {k: c[k] / found if found else None for k in ("fixed", "misread", "kept")}
        out[group]["found"] = found
    return out


def sheet_columns(folder, vocab, gold, wanted, least=0.5):
    """`respell` and `fill` for scoresheet.py. Blank when the system's text holds fewer than
    half of the target words, because a rate over a handful of words means little."""
    r = rates(score_folder(folder, vocab, gold, wanted)[0])
    total = Counter("odd" if k == "odd" else "cut" for t in wanted.values() for k in t.values())
    return {name: r[g]["fixed"] if r[g]["found"] >= least * total[g] else None
            for name, g in (("respell", "odd"), ("fill", "cut"))}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--results", type=Path, default=RESULTS)
    ap.add_argument("--examples", metavar="MODEL", help="list every fix one system made")
    args = ap.parse_args()
    vocab, gold, wanted = load_gold()

    if args.examples:
        folder = args.results / args.examples
        if not folder.is_dir():
            ap.error(f"no such folder: {folder}")
        for p, printed, written, group in score_folder(folder, vocab, gold, wanted)[1]:
            print(f"{p}\t{'respell' if group == 'odd' else 'fill'}\t{printed} -> {written}")
        return

    kinds = Counter("odd" if k == "odd" else "cut" for t in wanted.values() for k in t.values())
    print(f"{kinds['odd']} odd spellings and {kinds['cut']} cut-off words in the gold\n")
    rows = []
    for folder in sorted(args.results.glob("*")):
        if folder.is_dir() and not folder.name.startswith("_"):
            counts, _, n = score_folder(folder, vocab, gold, wanted)
            if n:
                rows.append((folder.name, rates(counts), n))
    # Partial runs dodge some of the words, so they go last.
    rows.sort(key=lambda r: (r[2] < len(gold), r[1]["odd"]["fixed"] or 0))
    pct = lambda v: "-" if v is None else f"{v:.1%}"
    print(f"{'model':34s} {'respell':>8s} {'misread':>8s} {'found':>6s}   {'fill':>6s} {'found':>6s}   n")
    for name, r, n in rows:
        odd, cut = r["odd"], r["cut"]
        print(f"{name:34s} {pct(odd['fixed']):>8s} {pct(odd['misread']):>8s} {odd['found']:6d}   "
              f"{pct(cut['fixed']):>6s} {cut['found']:6d}  {n:2d}")


if __name__ == "__main__":
    main()
