#!/usr/bin/env python3
"""Find places that only differ in order, such as two columns of names and titles read across or down.

    python3 gold2/order.py --dir <dir> --page <page dir> [--take <first place id>=<reader> ...]

A run of up to five neighbouring places in a box is an order difference when all three readers give the same words
over the run, counting repeats, but not place by place. It is settled as a whole, with one reader's choices, so no word
is doubled or lost: the order two readers share, or glm-ocr's if all differ. Look at each run on the scan, and use
--take where another reader keeps each title with its name:
on the first trial page the shared order broke that in two of four runs. Anything else is left for the checker. Writes
<page>/order.json, {"<place id>": <option number>}. The page doesn't ask about these. tally.py counts words
free of order in each box, and prints how much of the difference was order.
"""
import argparse, json
from collections import Counter
from pathlib import Path

from compare import MAIN, key

words = lambda t: [k for k in map(key, t.split()) if k]


def runs(places, options):
    """Yield the shortest order-only runs, as lists of place ids. options[place][reader] = (number, text)."""
    i = 0
    while i < len(places):
        for n in range(2, 6):
            run = places[i:i + n]
            if len(run) < n or any(len(options[q]) < len(MAIN) for q in run):
                break
            bags = [Counter(w for q in run for w in words(options[q][m][1])) for m in MAIN]
            same = all(len({tuple(words(options[q][m][1])) for m in MAIN}) == 1 for q in run)
            if bags[0] == bags[1] == bags[2] and not same:
                yield run; i += n - 1; break
        i += 1


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--take", nargs="*", default=[])
    a = ap.parse_args()
    keys, take, out = json.loads((a.dir / "key.json").read_text()), dict(t.split("=") for t in a.take), {}
    for d in json.loads((a.page / "data.json").read_text()):
        places = [x["q"] for x in d["text"] if "q" in x]
        options = {q: {m: (n, o["text"]) for n, o in enumerate(keys[d["id"]]["spots"][q]["options"]) for m in o["readers"] if m in MAIN} for q in places}
        for run in runs(places, options):
            pick = {m: tuple(options[q][m][0] for q in run) for m in MAIN}
            best = take.get(run[0]) or max(MAIN, key=lambda m: list(pick.values()).count(pick[m]))
            out.update(zip(run, pick[best]))
            print(run[0], *(f"  {m}{' *' if m == best else ''}: " + " | ".join(options[q][m][1] or "-" for q in run) for m in MAIN), sep="\n")
    (a.page / "order.json").write_text(json.dumps(out, separators=(",", ":")))
    print("places settled as order only:", len(out))


if __name__ == "__main__":
    main()
