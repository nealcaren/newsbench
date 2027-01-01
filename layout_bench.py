#!/usr/bin/env python
"""Compare layout models on the NewsBench pages through newspaper-ocr's `run` command (v0.15.0+).

    newspaper-ocr run images/*.jpg --layout-only --crops-out W/yolov8m.parquet --layout-model M.onnx --weak-boxes ...
    python layout_bench.py tesseract W/yolov8m.parquet --name run-yolov8m-tess       # CPU: a first look, no GPU
    newspaper-ocr run --from-crops W/yolov8m.parquet --outdir W/yolov8m --no-words ...  # GPU: GLM-OCR
    python layout_bench.py join W/yolov8m --name run-yolov8m-glm

Both write ocr-results/<name>/<page>.txt for score.py, regions in the order the library put them.
`tesseract` also prints how many boxes and how much crop area each layout has. Needs pyarrow, pillow and tesseract.
"""
import argparse, io, json, subprocess
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def write(name, page, texts):
    out = ROOT / "ocr-results" / name
    out.mkdir(parents=True, exist_ok=True)
    (out / f"{page}.txt").write_text("\n\n".join(t.strip() for t in texts if t.strip()) + "\n", encoding="utf-8")


def read(jpeg):
    r = subprocess.run(["tesseract", "-", "-", "--dpi", "300", "--psm", "6"], input=jpeg, capture_output=True,
                       check=True, env={**__import__("os").environ, "OMP_THREAD_LIMIT": "1"})
    return r.stdout.decode("utf-8", "replace")


def tesseract(a):
    import pyarrow.parquet as pq
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    labels, area, n = Counter(), 0.0, 0
    with ThreadPoolExecutor(a.workers) as ex:
        for row in pq.read_table(a.source).to_pylist():
            if row["error"]:
                raise SystemExit(f"{row['source']}: {row['error']}")
            page = Path(row["source"]).stem
            crops = sorted(row["crops"], key=lambda c: (c["article"], c["box"]))
            write(a.name, page, ex.map(read, [c["jpeg"] for c in crops]))
            labels.update(b[0] for art in json.loads(row["regions"]) for b in art)
            sizes = [Image.open(io.BytesIO(c["jpeg"])).size for c in crops]
            share = sum(w * h for w, h in sizes) / (row["width"] * row["height"])
            area, n = area + share, n + 1
            print(f"{page}: {len(crops)} crops, {share:.2f} of the page's area", flush=True)
    print(f"{a.name}: {n} pages, {sum(labels.values())} boxes {dict(labels)}, mean crop area {area / n:.2f}")


def join(a):
    pages = [f for f in sorted(Path(a.source).rglob("*.json")) if not f.name.endswith(".words.json")]
    status = Counter()
    for f in pages:
        regions = json.loads(f.read_text(encoding="utf-8"))["regions"]
        status.update(r["status"] for r in regions)
        write(a.name, f.stem, [r["text"] for r in regions])
    print(f"{a.name}: {len(pages)} pages, {dict(status)}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["tesseract", "join"])
    ap.add_argument("source")
    ap.add_argument("--name", required=True)
    ap.add_argument("--workers", type=int, default=6)
    a = ap.parse_args()
    {"tesseract": tesseract, "join": join}[a.cmd](a)
