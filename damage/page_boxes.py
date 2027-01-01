#!/usr/bin/env python
"""Give every model the same boxes on the NewsBench pages, then put its reads back together.

    python damage/page_boxes.py cut  --out <dir>                          # needs newspaper-ocr[paddlex]
    python damage/run_boxes.py glm-ocr --images <dir>/images --out <dir>/reads --max-tokens 4096
    python damage/page_boxes.py join --boxes <dir>/boxes.jsonl --reads <dir>/reads --suffix=-samebox

`cut` finds boxes with PP-DocLayout and orders them with newspaper-ocr's layout processor, as in
the *-paddlex rows of the score sheet. `join` writes ocr-results/<model><suffix>/<page>.txt. Text is
only stripped of markup: loops and invented text are left in, so the score shows them.
"""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
PICTURES = {"image", "image_block", "chart"}


def cut(a):
    from PIL import Image
    from newspaper_ocr.detectors import DETECTORS
    from newspaper_ocr.layout_processor import LayoutProcessor
    from score import load_excludes
    detector = DETECTORS.get(a.detector)()
    (a.out / "images").mkdir(parents=True, exist_ok=True)
    skip = load_excludes()
    with open(a.out / "boxes.jsonl", "w") as fh:
        for f in sorted((ROOT / "images").glob("*.jpg")):
            if f.stem in skip:
                continue
            page = LayoutProcessor().process(detector.detect(Image.open(f).convert("RGB")))
            regions = [r for r in page.regions if r.label not in PICTURES]
            for i, r in enumerate(regions):
                sid = f"{f.stem}__{i:03d}"
                page.image.crop(r.bbox.to_tuple()).save(a.out / "images" / f"{sid}.png")
                fh.write(json.dumps({"id": sid, "page": f.stem, "label": r.label,
                                     "bbox": r.bbox.to_tuple()}) + "\n")
            print(f.stem, len(regions), "boxes", flush=True)


def join(a):
    from newspaper_ocr.markup import to_plain
    boxes = [json.loads(l) for l in open(a.boxes)]
    for f in sorted(a.reads.glob("*.jsonl")):
        reads = {r["id"]: r for r in map(json.loads, open(f))}
        missing = [b["id"] for b in boxes if b["id"] not in reads]
        if missing:
            print(f"{f.stem}: NOT written, {len(missing)} of {len(boxes)} boxes unread"); continue
        pages = {}
        for b in boxes:
            pages.setdefault(b["page"], []).append(
                to_plain(re.sub(r"<\|[^|<>\n]{1,20}\|>", " ", reads[b["id"]]["text"])))   # Surya block markers
        out = ROOT / "ocr-results" / (f.stem + a.suffix)
        out.mkdir(parents=True, exist_ok=True)
        for page, texts in pages.items():
            (out / f"{page}.txt").write_text("\n\n".join(t for t in texts if t), encoding="utf-8")
        cut_off = sum(reads[b["id"]]["finish"] == "length" for b in boxes)
        print(f"{f.stem}: {len(pages)} pages, {len(boxes)} boxes, {cut_off} stopped at the token limit")


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("cut"); c.set_defaults(fn=cut)
    c.add_argument("--out", type=Path, required=True)
    c.add_argument("--detector", default="paddlex")
    j = sub.add_parser("join"); j.set_defaults(fn=join)
    j.add_argument("--boxes", type=Path, required=True)
    j.add_argument("--reads", type=Path, required=True)
    j.add_argument("--suffix", default="-samebox")
    a = ap.parse_args(); a.fn(a)


if __name__ == "__main__":
    main()
