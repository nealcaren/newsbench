#!/usr/bin/env python3
"""Pick the full pages for the trial from the pages draw.py --full drew, by a rule set before looking at any of them.

    python3 gold2/pick_pages.py

Three groups of years, 1770-1879, 1880-1919 and 1920-1963, one page from each, every drawn page in a group equally
likely. Pages not in English are out. A page is only passed over if its scan is not a newspaper page or is cut off,
never for being hard; then the group's next one in the list counts.
"""
import random
from draw import FULL

NOT_ENGLISH = {"p1850-10", "p1880-25", "p1890-28", "p1900-24", "p1920-10", "p1941-9"}

if __name__ == "__main__":
  for lo, hi in ((1770, 1879), (1880, 1919), (1920, 1963)):
    ids = [f"p{a}-{i + 1}" for a, b, n in FULL if lo <= a and b <= hi for i in range(n)]
    ids = [i for i in ids if i not in NOT_ENGLISH]
    print(f"{lo}-{hi}", len(ids), random.Random(f"20270101-full-pages-{lo}").sample(ids, 4))
