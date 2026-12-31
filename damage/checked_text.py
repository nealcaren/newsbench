#!/usr/bin/env python
"""Read with one model, keep only the words a checker also saw, and keep the print's own look.

    python damage/checked_text.py --reads <dir> --out <dir2> [--reader qwen-plain]
                                  [--checkers lightonocr doctr] [--gap ""]

The reader's text keeps its capitals, punctuation and line breaks. A word stays if any one checker
has a close word at the same place, the rule scored in README.md. The two rules that did best:
  --reader qwen-plain --checkers lightonocr doctr     reads more of the real damaged print (default)
  --reader glm-ocr    --checkers qwen-plain doctr     fills in less on the made samples
Reads are <dir>/<model>.jsonl, one {"id", "text", "finish"} per box, as run_boxes.py writes them.

Replies that describe the picture are emptied, and a loop is cut where it starts repeating. Each run of
dropped words, and a cut loop, leaves one "[...]", which the word scores ignore: a sentence that closes up
over a hole can look complete. A box where no word is backed comes out empty.
Two differences from the scored rule, both on the safe side: a number such as 1,500 goes whole if any
part of it isn't backed, and text in a script that can't be print here is always dropped.

From Python: checked(reader_reply, [checker_reply, ...]), replies being dicts with "text" and "finish".
"""
import argparse, json, re
from pathlib import Path

import numpy as np
from combine import agrees
from score_damage import HYPHEN, MARK, plain
from score_marked import before_loop

DASHES = "-\u00ac\u2010"


def placed_words(text):
    """[(word, first index, last index + 1)] in text: the words the scorers see, and where they stand."""
    chars = [(c, i) for i, c in enumerate(text)]

    def swap(rx, new):
        """Replace each match by the characters new(match) picks from it."""
        nonlocal chars
        s, out, at = "".join(c for c, _ in chars), [], 0
        for m in rx.finditer(s):
            out += chars[at:m.start()] + new(m); at = m.end()
        chars = out + chars[at:]
    swap(HYPHEN, lambda m: [chars[m.start(1)], chars[m.start(2)]])
    swap(MARK, lambda m: [(" ", -1)])
    chars = [(low, i) for c, i in chars for low in c.lower() if c not in "'\u2019"]
    s = "".join(c for c, _ in chars)
    return [(m.group(0), chars[m.start()][1], chars[m.end() - 1][1] + 1) for m in re.finditer(r"[0-9a-z]+", s)]


def keep_whole_numbers(text, words, ok):
    """1,500 or 4.50 with one part unbacked would read as another number, so drop all of it."""
    k = 0
    while k < len(words):
        e = k + 1
        while (e < len(words) and words[e - 1][0].isdigit() and words[e][0].isdigit()
               and re.fullmatch(r"[.,:/]", text[words[e - 1][2]:words[e][1]])):
            e += 1
        ok[k:e] = ok[k:e].all()
        k = e


def rebuild(text, words, ok, gap=""):
    """The text without the words that aren't ok. Lines left with nothing are taken out."""
    owner = np.full(len(text), -1)
    for k, (_, a, b) in enumerate(words):
        owner[a:b] = k
    lines, dropping, at = [], False, 0          # dropping: something was left out since the last kept piece
    kept = []                                   # (line, place in it) of each kept piece

    def close_gap():
        """Where a hole ends: no hyphen may reach across it and join two words, then the mark."""
        nonlocal dropping
        for line, k in reversed(kept if dropping else []):
            line[k] = line[k].rstrip(DASHES)
            if line[k]:
                break
        if dropping and gap:
            (kept[-1][0] if kept else lines[-1]).append(gap)
        dropping = False
    seen = -1                                   # last word passed so far
    for raw in text.split("\n"):
        line = []; lines.append(line)
        chunks = [(at + m.start(), at + m.end()) for m in re.finditer(r"\S+", raw)]
        here = [sorted(set(owner[a:b][owner[a:b] >= 0].tolist())) for a, b in chunks]
        for n, (a, b) in enumerate(chunks):
            if here[n]:
                seen = here[n][-1]
                bad = [k for k in here[n] if not ok[k]]
                piece, pos = "", a
                for k in bad:
                    piece += text[pos:max(a, words[k][1])]; pos = min(b, words[k][2])
                    if k > here[n][0] and ok[k - 1] and any(ok[k:here[n][-1] + 1]):
                        piece += gap            # a hole inside a hyphenated word
                piece += text[pos:b]
                if len(bad) == len(here[n]):
                    dropping = True; continue
                if bad and bad[0] == here[n][0]:
                    dropping = True; piece = piece.lstrip(DASHES)
                close_gap()
                line.append(piece); kept.append((line, len(line) - 1))
                if bad and bad[-1] == here[n][-1]:
                    line[-1] = piece.rstrip(DASHES); dropping = True
                continue
            near = next((h[0] for h in here[n + 1:] if h), None)        # punctuation goes with its line
            if near is None:
                near = next((h[-1] for h in reversed(here[:n]) if h), None)
            sides = [near] if near is not None else [k for k in (seen, seen + 1) if 0 <= k < len(words)]
            if sides and all(ok[k] for k in sides):
                close_gap()
                line.append(text[a:b]); kept.append((line, len(line) - 1))
        if chunks and not line:
            lines.pop()
        at += len(raw) + 1
    if dropping and gap and not kept:
        lines.append([])
    close_gap()
    out, bare = [], 0                           # a loop of asterisks has no words for the trimming to see
    for l in (" ".join(p for p in l if p) for l in lines):
        bare = 0 if re.search(r"\w", l) or gap and gap in l else bare + bool(l)
        if bare <= 3:
            out.append(re.sub(r"([^\w\s])(?:\s*\1){99,}", lambda m: m.group(1) * 20, l))
    return re.sub(r"\n{3,}", "\n\n", "\n".join(out)).strip()


def checked(reader, checkers, gap="[...]"):
    """(text, words the reader wrote before any loop, words kept)"""
    text = plain(reader["text"], join=False)
    words = placed_words(text)
    before = before_loop(reader)                # always the first words of the reply, or none
    plain_words = [w for w, _, _ in words]
    assert before == plain_words[:len(before)], "the scorers see other words"
    ok = np.zeros(len(words), bool)
    for c in checkers:
        ok[:len(before)] |= agrees(before, before_loop(c))
    ok &= np.array([w != "foreignword" for w in plain_words], bool)
    keep_whole_numbers(text, words, ok)
    if not ok.any():
        return "", len(before), 0
    return rebuild(text, words, ok, gap), len(before), int(ok.sum())


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--reads", type=Path, nargs="+", required=True, help="folders; the same model's files are joined")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--reader", default="qwen-plain")
    ap.add_argument("--checkers", nargs="+", default=["lightonocr", "doctr"])
    ap.add_argument("--gap", default="[...]", help='what stands where words were dropped; "" for nothing')
    a = ap.parse_args()

    def load(m):
        files = [d / f"{m}.jsonl" for d in a.reads if (d / f"{m}.jsonl").exists()]
        if not files:
            ap.error(f"no {m}.jsonl in {', '.join(map(str, a.reads))}")
        return {r["id"]: r for f in files for r in map(json.loads, open(f))}
    reader, checkers = load(a.reader), [load(c) for c in a.checkers]
    ids = [i for i in reader if all(i in c for c in checkers)]
    a.out.mkdir(parents=True, exist_ok=True)
    name = f"{a.reader}+{'+'.join(a.checkers)}"
    total = left = 0
    with open(a.out / f"{name}.jsonl", "w") as fh:
        for i in ids:
            text, n, k = checked(reader[i], [c[i] for c in checkers], a.gap)
            total += n; left += k
            fh.write(json.dumps({"id": i, "finish": "stop", "text": text}, ensure_ascii=False) + "\n")
    print(f"{name}: {len(ids)} boxes ({len(reader) - len(ids)} left out: no checker reply), {left} of {total} words kept")


if __name__ == "__main__":
    main()
