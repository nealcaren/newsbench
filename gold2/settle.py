#!/usr/bin/env python3
"""Settle the places where the readings differ only by f or s (the old long s), by Neal's rule of 2027-01-01.

    python3 gold2/settle.py --page <page dir> [--ask <spot id> ...]

The s is right, unless the f makes a plausible word and the s doesn't: those stay with the checkers, and so do
the ids in --ask. Writes <page>/settled.json, {"<spot id>": <option number>}, which the page reads: it doesn't
ask about these places, except where a checker has already answered. They are settled by rule, not by a person,
and an f there still counts as the reader's error. Prints the places where both make a word, and those where neither
does, to look at on the scan. A word is one in the repo's reference texts or the system's word list.
"""
import argparse, json, re
from pathlib import Path

from compare import key

REPO = Path(__file__).resolve().parent.parent


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--page", required=True, type=Path)
    ap.add_argument("--ask", nargs="*", default=[])
    a = ap.parse_args()
    known = set()
    for f in [*(REPO / "txt").glob("*.txt"), Path("/usr/share/dict/words")]:
        if f.exists():
            known |= {key(w) for w in re.findall(r"[A-Za-z’']+", f.read_text(encoding="utf-8", errors="replace"))}
    settled, lists = {}, {"asked": [], "both words": [], "neither a word": []}
    for d in json.loads((a.page / "data.json").read_text()):
        for x in d["text"]:
            if "q" not in x or len(x["o"]) < 2:
                continue
            forms = [" ".join(key(w) for w in o.split()) for o in x["o"]]
            if len({f.replace("f", "s") for f in forms}) > 1 or len(set(forms)) < len(forms):
                continue
            best = [i for i, f in enumerate(forms) if all(c == "s" for g in forms for c, e in zip(f, g) if c != e)]
            if not best:                                  # no option has the s everywhere
                lists["asked"].append((x["q"], x["o"])); continue
            s, pairs = forms[best[0]], []
            for g in forms:
                pairs += [(u in known, v in known) for u, v in zip(s.split(), g.split()) if u != v]
            if x["q"] in a.ask or any(v and not u for u, v in pairs):
                lists["asked"].append((x["q"], x["o"])); continue
            settled[x["q"]] = best[0]
            if any(u and v for u, v in pairs):
                lists["both words"].append((x["q"], x["o"]))
            elif any(not u for u, _ in pairs):
                lists["neither a word"].append((x["q"], x["o"]))
    (a.page / "settled.json").write_text(json.dumps(settled, separators=(",", ":")))
    print("settled as s:", len(settled))
    for name, rows in lists.items():
        print(f"{name}: {len(rows)}", *(f"  {q}: {' | '.join(o)}" for q, o in rows), sep="\n")


if __name__ == "__main__":
    main()
