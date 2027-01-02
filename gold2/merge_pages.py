#!/usr/bin/env python3
"""Join finished checking folders of full pages into one, so that every page is under one link.

    python3 gold2/merge_pages.py --out <new dir> <page dir> [<page dir> ...]

The first folder's pages keep their order and come first, so a checker who is halfway stays where they were. The others
follow, those with the fewest places left first. Data is copied as it is, so saved answers still fit. Only pictures
the checker can open are copied: whole pages, and boxes with something left to settle.
"""
import argparse, json, shutil
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("dirs", nargs="+", type=Path)
    a = ap.parse_args()
    load = lambda p, empty: json.loads(p.read_text()) if p.exists() else empty
    data, pages, maps = [], [], {k: {} for k in ("marks", "settled", "fractions", "order", "hyphens")}
    (a.out / "img").mkdir(parents=True)                         # a new folder, never over an old one
    for n, d in enumerate(a.dirs):
        mine = {k: load(d / f"{k}.json", {}) for k in maps}
        rule = mine["settled"] | mine["fractions"] | mine["order"] | mine["hyphens"]
        rows = load(d / "data.json", [])
        left = {r["id"]: sum("q" in x and x["q"] not in rule for x in r["text"]) for r in rows}
        ps = load(d / "pages.json", [])
        ps.sort(key=lambda p: len(p["ids"]) if n == 0 else sum(left[i] for i in p["ids"]))
        assert not {r["id"] for r in rows} & {r["id"] for r in data}, d
        data += rows; pages += ps
        for k in maps:
            maps[k].update(mine[k])
        for i in [p["id"] for p in ps] + [i for i in left if left[i]]:
            shutil.copy(d / "img" / f"{i}.jpg", a.out / "img")
        for p in ps:
            print(p["id"], "boxes", len(p["ids"]), "to open", sum(left[i] > 0 for i in p["ids"]), "places left", sum(left[i] for i in p["ids"]))
    for k, v in {"data": data, "pages": pages, **maps}.items():
        (a.out / f"{k}.json").write_text(json.dumps(v, ensure_ascii=False, separators=(",", ":")))
    html = (Path(__file__).parent / "page" / "index.html").read_text()
    (a.out / "index.html").write_text(html.replace("<title>Newspaper patch checker", f"<title>Newspaper page checker, {len(pages)} pages"))
    print(len(pages), "pages,", len(list((a.out / 'img').iterdir())), "pictures")


if __name__ == "__main__":
    main()
