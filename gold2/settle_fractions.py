#!/usr/bin/env python3
"""Settle the places where a reading has a fraction, without asking (Neal, 2027-01-01).

    python3 gold2/settle_fractions.py --page <page dir>

Where the readings with a fraction all agree and the others have none, that reading goes in the text. Where they
give different fractions, the place stays unsettled. Writes <page>/fractions.json, {"<place id>": <option number>
or null}. The checking page doesn't ask about these places, except where a checker has already answered, and
tally.py leaves them all out of the scores. Checked on the scan for 36 places in three Indianapolis market boxes:
a fraction was printed in all 36, and the reading was exactly right in 34.
"""
import argparse, json, re
from pathlib import Path

from compare import key

FRACTION = re.compile("[½¼¾⅛⅜⅝⅞⅓⅔]")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--page", required=True, type=Path)
    page = ap.parse_args().page
    out = {}
    for d in json.loads((page / "data.json").read_text()):
        for x in d["text"]:
            have = [i for i, o in enumerate(x.get("o", [])) if FRACTION.search(o)]
            if have:
                same = len({"".join(map(key, x["o"][i].split())) for i in have}) == 1
                out[x["q"]] = have[0] if same else None
    (page / "fractions.json").write_text(json.dumps(out, separators=(",", ":")))
    print("settled by the fraction:", sum(v is not None for v in out.values()), "left unsettled:", sum(v is None for v in out.values()))


if __name__ == "__main__":
    main()
