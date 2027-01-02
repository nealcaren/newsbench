#!/usr/bin/env python3
"""Settle the places where the readings have the same letters and differ only in a space or a line-end hyphen.

    python3 gold2/settle_hyphens.py <page dir>     # needs wordfreq

"num ber" or "num- ber" against "number" is one word split at a line end; "enormoussum" against "enormous sum" is two
words run together. The joined form wins if it is a word, or if the pieces aren't (names). Where both are good ("every body", "everybody";
"Silver smith", "Silversmith") the print could be either, so it is still asked. Long s is folded first ("own- er fhall").
Writes <page>/hyphens.json, {"<place id>": <option number>}. These are formatting: tally.py counts no word error.
"""
import json, re, sys
from pathlib import Path

from wordfreq import zipf_frequency

from compare import key

SHORT = set("a i o an as at be by do he if in is it me my no of on or so to up us we & st dr mr co".split())

ENDS = {"ing", "ings", "ted", "ton", "ter", "des", "der", "ment", "sion", "tion", "ness", "ance", "ent", "ers"}


def pieces(o):
    o = re.sub(r"(\w)[-=\u00ac]\s+(\w)", r"\1 \2", o)            # a hyphen with a space after it is a line end
    return [k for k in map(key, o.split()) if k]


def word(w, common):
    """is it a word by itself? the ends of split words that look like one don't count"""
    if len(w) < 3:
        return w in SHORT or w.isdigit()
    return w not in ENDS and zipf_frequency(w, "en") >= common


def settle(options):
    """the option number, None to ask, or False if the readings differ in something else"""
    parts = [pieces(o) for o in options]
    if len(set(map(len, parts))) == 1 or len({"".join(p).replace("f", "s") for p in parts}) != 1:
        return False
    if any(re.search(r"\d\s+\d", o) for o in options):            # \u00a31 10 or \u00a3110
        return False
    few, many = min(parts, key=len), max(parts, key=len)
    ends = [w for w in few if w not in many]                    # the joined word or words
    apart = [w for w in many if w not in few]
    joined, split = all(word(w, 1.5 if len(w) > 3 else 4.5) for w in ends), all(word(w, 3) for w in apart)
    if joined and split and (all(len(w) > 2 for w in apart) and all(word(w, 4) for w in apart) or apart[0] in ("a", "i")):
        return None
    best = many if split and not joined else few
    return max(range(len(parts)), key=lambda i: (len(parts[i]) == len(best), -options[i].count("-"), -i))


def main():
    page = Path(sys.argv[1]); out, ask = {}, 0
    for d in json.loads((page / "data.json").read_text()):
        for x in d["text"]:
            if "q" in x:
                n = settle(x["o"])
                if n is None:
                    ask += 1; print("ask ", x["q"], x["o"])
                elif n is not False:
                    out[x["q"]] = n; print("    ", x["q"], x["o"], "->", x["o"][n])
    (page / "hyphens.json").write_text(json.dumps(out, separators=(",", ":")))
    print("settled:", len(out), "still asked:", ask)


if __name__ == "__main__":
    main()
