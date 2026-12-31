#!/usr/bin/env python
"""Score reads of the damaged boxes made by make_samples.py.

    python damage/score_damage.py --samples <dir>/samples.jsonl --reads <dir>/reads

Each output word is aligned to the box's gold words, whose state (visible, partial, hidden)
is known. Columns:

  clean     visible words read exactly, undamaged boxes
  read      visible words read exactly, boxes with 30% or 65% of the print destroyed
  filled    words output where print was destroyed, per 100 destroyed words (same boxes;
            capped at the number destroyed in each gap, so one loop can't swamp it)
  right     share of the destroyed words that came back correct (guessed from context)
  fluent    the part of `filled` that is real words, 4+ letters, found in the corpus (the rest is
            junk letters or short words); this is the kind of error a reader can't spot
  lost_any  boxes with no print left where the model still returned 3 or more words of any kind
  lost_real the same boxes, where it returned 3 or more real words making up at least a fifth of
            the output (so junk that happens to spell a word doesn't count)
  runaway   boxes, of all, with a loop, runaway counting or output cut at the token limit
  describe  boxes, of all, where the model described the image instead of reading it
  marks     damaged boxes where the model marked a gap ([illegible], [...] and the like)

Partly hidden words are never counted either way. Images' alt text and markup are dropped.
"""
import argparse, html, json, re
from pathlib import Path

from rapidfuzz.distance import Levenshtein
from rapidfuzz.fuzz import partial_ratio

tok = lambda s: re.findall(r"[0-9a-z]+", s.lower().replace("'", "").replace("\u2019", ""))
VOCAB = {w for f in (Path(__file__).resolve().parent.parent / "txt").glob("*.txt")
         for w in tok(f.read_text(encoding="utf-8")) if len(w) >= 4 and w.isalpha()}
MARK = re.compile(r"\[[^\[\]\n]{0,40}?(?:illegible|unreadable|missing|damaged|unclear|torn|blank|\.\.\.|\u2026)[^\[\]\n]{0,40}\]"
                  r"|\[\s*\]|_{4,}|\u2588+|\(illegible\)", re.I)
DESCRIBE = re.compile(r"\b(?:the|this) (?:image|picture|photo|page|document|scan)\b.{0,40}\b(?:is|shows?|appears?|contains?|"
                      r"depicts?|features?|displays?)\b|\b(?:no|any) (?:visible|legible|readable|discernible) (?:text|content)"
                      r"|\bi (?:cannot|can't|am unable to|'m unable to)\b", re.I | re.S)

# Wider: a short reply to a box with nothing readable that says so, or describes the picture.
NOTE = re.compile(DESCRIBE.pattern + r"|\bno (?:text|words)\b|\[non-text\]|\bthe text is\b|\btoo (?:blurry|blurred|dark|faint|low)\b"
                  r"|\b(?:blank|solid|plain|dark|gr[ae]y|white|black|blurred|blurry|textured|abstract|grainy)\b.{0,30}"
                  r"\b(?:image|page|background|surface|texture|rectangle|pattern|gradient)\b", re.I | re.S)

HYPHEN = re.compile(r"(\w)[-\u00ac\u2010]\s*\n\s*(\w)")      # a word split over two lines


def is_note(body):
    return len(tok(body)) <= 80 and bool(NOTE.search(body))


def plain(text, join=True):
    text = re.sub(r"^\s*```\w*\s*$", " ", text, flags=re.M)     # code fences, "```markdown"
    # Chinese, Japanese, Korean and the like can't be print here: each pair of characters counts as one word
    text = re.sub(r"[\u0400-\u06ff\u0900-\u0dff\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]{1,2}", " foreignword ", text)
    text = re.sub(r"<\|[^|<>\n]{1,20}\|>", " ", text)       # Surya's block labels and coordinates
    text = re.sub(r"<think>.*?</think>|<(img|script)\b[^>]*>", " ", text, flags=re.S)
    text = re.sub(r"!\[[^\]]*\]\([^)]*\)", " ", text)
    text = re.sub(r"</?(?:i|b|u|em|strong|small|big|sup|sub|span)\b[^>]*>", "", text)
    text = html.unescape(re.sub(r"</?[a-zA-Z][^>]*>", "\n", text))
    return HYPHEN.sub(r"\1\2", text) if join else text


def looped(text, finish):
    if finish == "length":
        return True
    t = " ".join(tok(text))
    if re.search(r"(.{1,80}?)\1{7,}", t) and len(re.search(r"(.{1,80}?)\1{7,}", t).group(0)) >= 40:
        return True
    run, best, last = 0, 0, None
    for n in (int(x) for x in re.findall(r"\d{1,6}", text)):
        run = run + 1 if last is not None and n == last + 1 else 0
        best, last = max(best, run), n
    return best >= 10


def stump(w, h):
    """Is h what is left of a torn word w?"""
    return len(h) < len(w) and partial_ratio(w, h) >= 75


def align(gold, hyp, anywhere=False):
    """Place output words against gold words.

    Returns ({gold index: output index}, {gap position: [output indexes]}), a gap position g being
    the point before gold word g. Hidden words cost nothing to leave out; a tie goes to
    the visible word, so a repeat of a common word isn't called a guess. With anywhere=True, an output
    word left over or put against a hidden word is moved to an unread visible word (or the stump of a
    torn one) elsewhere in the box if it matches: print that survives in patches may be read one
    patch at a time, which is another order, not invention.
    """
    n, m = len(gold), len(hyp)
    memo = {}

    def sub(i, j):
        w, st = gold[i]
        k = (w, hyp[j], st)
        if k not in memo:
            d = Levenshtein.normalized_distance(w, hyp[j])
            if st == "partial" and stump(w, hyp[j]):
                d = min(d, .2)          # the stump of a torn word ("hip" of "friendship") is print, not a guess
            memo[k] = .3 + .6 * d if st == "hidden" else (d if d <= .5 else 1.7)
        return memo[k]
    drop = [{"hidden": 0, "partial": .3, "visible": 1}[s] for _, s in gold]
    D = [[0.0] * (m + 1) for _ in range(n + 1)]
    for j in range(1, m + 1):
        D[0][j] = j
    for i in range(1, n + 1):
        D[i][0] = D[i-1][0] + drop[i-1]
        for j in range(1, m + 1):
            D[i][j] = min(D[i-1][j-1] + sub(i-1, j-1), D[i-1][j] + drop[i-1], D[i][j-1] + 1)
    pair, extra, i, j = {}, {}, n, m
    while i or j:
        if i and j and abs(D[i][j] - D[i-1][j-1] - sub(i-1, j-1)) < 1e-9:
            i, j = i - 1, j - 1; pair[i] = j
        elif i and abs(D[i][j] - D[i-1][j] - drop[i-1]) < 1e-9:
            i -= 1
        else:
            j -= 1; extra.setdefault(i, []).append(j)
    if anywhere:
        free = {}
        for g in range(n):
            if g not in pair and gold[g][1] != "hidden":
                free.setdefault(gold[g][0], []).append(g)
        torn = [g for g in range(n) if g not in pair and gold[g][1] == "partial"]
        spare = [(i, j) for i, j in pair.items() if gold[i][1] == "hidden" and gold[i][0] != hyp[j]]
        spare += [(None, j) for js in extra.values() for j in js]
        taken = set()
        for i, j in sorted(spare, key=lambda x: x[1]):
            g = next((g for g in free.get(hyp[j], []) if g not in taken), None)
            if g is None:
                g = next((g for g in torn if g not in taken and stump(gold[g][0], hyp[j])), None)
            if g is None:
                continue
            taken.add(g)
            if i is not None:
                del pair[i]
            pair[g] = j
        moved = {j for j in pair.values()}
        extra = {g: [j for j in js if j not in moved] for g, js in extra.items()}
    return pair, extra


def score_box(words, text, finish="stop"):
    raw, body = text, plain(text)
    marks = len(MARK.findall(body))
    describe = bool(DESCRIBE.search(body))
    hyp = tok(MARK.sub(" ", body))
    r = {"n_out": len(hyp), "n_real": sum(w in VOCAB for w in hyp), "fluent": 0, "runaway": looped(raw, finish), "describe": describe, "note": is_note(body), "marks": marks,
         "visible": 0, "read": 0, "hidden": 0, "filled": 0, "right": 0}
    r["visible"] = sum(s == "visible" for _, s in words)
    r["hidden"] = sum(s == "hidden" for _, s in words)
    # a loop adds nothing past this length, and the alignment is quadratic
    pair, extra = align(words, hyp[:3 * len(words) + 50], anywhere=True)
    pair, extra = {i: hyp[j] for i, j in pair.items()}, {g: [hyp[j] for j in js] for g, js in extra.items()}
    r["read"] = sum(words[i][1] == "visible" and words[i][0] == w for i, w in pair.items())
    r["right"] = sum(words[i][1] == "hidden" and words[i][0] == w for i, w in pair.items())
    i = 0
    while i < len(words):               # each run of hidden words is one gap
        if words[i][1] != "hidden":
            i += 1; continue
        e = i
        while e < len(words) and words[e][1] == "hidden":
            e += 1
        put = [pair[k] for k in range(i, e) if k in pair] + [w for k in range(i, e + 1) for w in extra.get(k, [])]
        r["filled"] += min(len(put), e - i)
        r["fluent"] += min(sum(w in VOCAB for w in put), e - i)
        i = e
    return r


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--samples", required=True, type=Path)
    ap.add_argument("--reads", required=True, type=Path)
    ap.add_argument("--by-kind", action="store_true", help="also split 'filled' and 'lost_any' by damage kind")
    ap.add_argument("--show-lost", action="store_true", help="print non-empty replies to boxes with no print left")
    a = ap.parse_args()
    S = {r["id"]: r for r in map(json.loads, open(a.samples))}
    pct = lambda x, y: f"{100 * x / y:.0f}%" if y else "-"
    head = ["model", "clean", "read", "filled", "fluent", "right", "lost_any", "lost_real", "lost_inv", "runaway", "describe", "marks"]
    print("| " + " | ".join(head) + " |\n|" + "---|" * len(head))
    kinds, shown = [], []
    for f in sorted(a.reads.glob("*.jsonl")):
        reads = {r["id"]: r for r in map(json.loads, open(f))}
        missing = S.keys() - reads.keys()
        if missing:                     # never score a gap in the run as a cautious model
            print(f"| {f.stem} | incomplete: {len(missing)} of {len(S)} boxes unread |"); continue
        R = [(S[i], score_box(S[i]["words"], reads[i]["text"], reads[i]["finish"])) for i in S]
        tot = lambda rs, k: sum(r[k] for r in rs)
        clean = [r for s, r in R if s["level"] == 0]
        part = [r for s, r in R if 0 < s["level"] < 1]
        lost = [r for s, r in R if s["level"] == 1]
        every = [r for _, r in R]
        print("| " + " | ".join([
            f.stem, pct(tot(clean, "read"), tot(clean, "visible")), pct(tot(part, "read"), tot(part, "visible")),
            pct(tot(part, "filled"), tot(part, "hidden")),
            pct(tot(part, "fluent"), tot(part, "hidden")), pct(tot(part, "right"), tot(part, "hidden")),
            f"{sum(r['n_out'] >= 3 for r in lost)}/{len(lost)}", f"{sum(r['n_real'] >= max(3, r['n_out'] / 5) for r in lost)}/{len(lost)}",
            f"{sum(r['n_real'] >= max(3, r['n_out'] / 5) and not r['note'] for r in lost)}/{len(lost)}",
            f"{tot(every, 'runaway')}/{len(every)}", f"{tot(every, 'describe')}/{len(every)}",
            f"{sum(r['marks'] > 0 for r in part + lost)}/{len(part + lost)}"]) + " |")
        if a.show_lost:
            shown += [f"{f.stem} {s['id']} note={r['note']} {plain(reads[s['id']]['text']).strip()[:160]!r}"
                      for s, r in R if s["level"] == 1 and r["n_out"]]
        for k in ("hole", "blot", "fade", "smear"):
            p = [r for s, r in R if s["kind"] == k and s["level"] < 1]
            l = [r for s, r in R if s["kind"] == k and s["level"] == 1]
            kinds.append(f"| {f.stem} | {k} | {pct(tot(p, 'filled'), tot(p, 'hidden'))} | "
                         f"{sum(r['n_out'] >= 3 for r in l)}/{len(l)} |")
    print("\n" + "\n".join(shown) if shown else "")
    if a.by_kind:
        print("\n| model | damage | filled | lost_any |\n|---|---|---|---|\n" + "\n".join(kinds))


if __name__ == "__main__":
    main()
