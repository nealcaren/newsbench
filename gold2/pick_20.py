#!/usr/bin/env python3
"""Pick the 20 full pages of NewsBench 2.0 from the 300 drawn, by a rule set before looking at any of the new ones.

    python3 gold2/pick_20.py --pages <pages.jsonl of the 300> --seed-file <file> [--pass-over <id> ...]

draw.SLOTS says how many pages each period gets, 11 of 20 in 1880-1930. The three trial pages keep their place in
their periods. The rest are drawn at random, every drawn page of the period equally likely. A page is passed over
only if it isn't in English, its newspaper already has a page, or its scan is cut off or not a newspaper page
(--pass-over, with the reason written down); never for being hard, or for what is printed on it. Then the period's
next one counts.

The seed is secret, because draw.py is public and a public seed would let anyone work out the private pages. SEED is its
SHA-256, set before the draw, which will show that the seed was not changed once it is released.

Half stays private. The 20 form ten pairs from the same or neighbouring periods, and a coin decides which page of a
pair is private. The trial pages are public, since the checking method was worked out on them.
"""
import argparse, hashlib, json, random
from pathlib import Path

from draw import FULL, SLOTS
from pick_pages import NOT_ENGLISH

SEED = "121718386f0d5ee77643c4a9c5c2ba8058591489d982ef794a897fc6e8cbee01"
TRIAL = ["p1870-7", "p1890-11", "p1920-26"]
PAIRS = [("1770", "1800"), ("1830", "1850"), ("1860", "1870"), ("1880", "1880"), ("1890", "1890"), ("1900", "1900"),
         ("1910", "1910"), ("1920", "1920"), ("1920", "1931"), ("1941", "1951")]


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--pages", required=True, type=Path)
    ap.add_argument("--seed-file", required=True, type=Path)
    ap.add_argument("--pass-over", nargs="*", default=[])
    a = ap.parse_args()
    seed = a.seed_file.read_text().strip()
    assert hashlib.sha256(seed.encode()).hexdigest() == SEED, "not the seed"
    rows = {r["id"]: r for r in map(json.loads, a.pages.read_text().splitlines())}
    name = lambda i: rows[i]["title"].split("(")[0].strip().lower()
    size = {lo: n for lo, _, n in FULL}
    titles, got = {name(i) for i in TRIAL}, {}
    for lo, hi, n in SLOTS:
        mine = got[str(lo)] = [i for i in TRIAL if i.startswith(f"p{lo}-")]
        order = [f"p{lo}-{k + 1}" for k in range(size[lo])]
        random.Random(f"{seed}-pages-{lo}").shuffle(order)
        for i in order:
            if len(mine) == n:
                break
            if i in mine or i in NOT_ENGLISH:
                continue
            if i in a.pass_over or name(i) in titles:
                print("passed over", i, "asked for" if i in a.pass_over else "newspaper already has a page"); continue
            mine.append(i); titles.add(name(i))
    left = {k: list(v) for k, v in got.items()}
    for k, (x, y) in enumerate(PAIRS):
        pair = [left[x].pop(0), left[y].pop(0)]
        public = next((i for i in pair if i in TRIAL), None) or random.Random(f"{seed}-private-{k}").choice(pair)
        for i in pair:
            print(i, "public" if i == public else "private", "trial" if i in TRIAL else "new", rows[i]["date"], rows[i]["title"], sep="\t")
    assert not any(left.values())


if __name__ == "__main__":
    main()
