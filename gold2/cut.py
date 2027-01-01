#!/usr/bin/env python3
"""Cut the chosen patches out of the scans.

    python3 gold2/cut.py --dir <dir>

Reads <dir>/patches.json: {"<id>": {"point": <n, from 1>, "box": [x0, y0, x1, y1]}}, box in scan pixels.
Writes <dir>/images/<id>.png, the picture every reader gets, and <dir>/sheet.jpg to look them over.
"""
import argparse, json
from pathlib import Path


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--dir", required=True, type=Path)
    a = ap.parse_args()
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    pages = {r["id"]: r for r in map(json.loads, open(a.dir / "pages.jsonl"))}
    patches = json.loads((a.dir / "patches.json").read_text())
    (a.dir / "images").mkdir(exist_ok=True)
    thumbs = []
    for sid, p in patches.items():
        x0, y0, x1, y1 = p["box"]
        px, py = pages[sid]["points"][p["point"] - 1]
        assert 0 <= x0 < x1 <= pages[sid]["width"] and 0 <= y0 < y1 <= pages[sid]["height"], f"{sid}: box off the page"
        assert x0 <= px <= x1 and y0 <= py <= y1, f"{sid}: the random point is not in the box"
        im = Image.open(a.dir / "scans" / f"{sid}.jpg").convert("L").crop((x0, y0, x1, y1))
        im.save(a.dir / "images" / f"{sid}.png")
        im.thumbnail((380, 560)); thumbs.append(im)
    sheet = Image.new("L", (5 * 390, -(-len(thumbs) // 5) * 570), 255)
    for i, t in enumerate(thumbs):
        sheet.paste(t, (i % 5 * 390, i // 5 * 570))
    sheet.save(a.dir / "sheet.jpg")
    print(len(thumbs), "patches; missing:", sorted(set(pages) - set(patches)))


if __name__ == "__main__":
    main()
