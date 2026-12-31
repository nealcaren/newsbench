#!/usr/bin/env python
"""Read a folder of box images with one model and save its raw output.

    python damage/run_boxes.py tesseract --images <dir>/images --out <dir>/reads
    python damage/run_boxes.py glm-ocr   --images <dir>/images --out <dir>/reads --url http://localhost:8000/v1

VLMs (see models.json) are read through a vLLM server. Decoding is greedy with no
repetition penalty, so each model's own tendency to loop shows.
Writes <out>/<model>.jsonl: {"id", "text", "finish", "seconds"}. Finished ids are skipped
on a rerun; failed requests are reported, not saved as empty reads.
"""
import argparse, base64, json, re, subprocess, sys, time, urllib.request
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MODELS = json.loads((Path(__file__).parent / "models.json").read_text())


def tesseract(png):
    r = subprocess.run(["tesseract", str(png), "-", "--dpi", "300", "--psm", "6"],
                       capture_output=True, text=True, check=True)
    return r.stdout, "stop"


def vlm(cfg, url, max_tokens):
    prompt = cfg["prompt"]

    def read(png):
        b64 = base64.b64encode(png.read_bytes()).decode()
        content = [{"type": "image_url", "image_url": {"url": f"data:image/{'png' if png.suffix.lower() == '.png' else 'jpeg'};base64,{b64}"}}]
        if prompt:
            content.append({"type": "text", "text": prompt})
        body = {"model": cfg["hf"], "temperature": 0, "max_tokens": max_tokens,
                "messages": [{"role": "user", "content": content}], **cfg.get("extra", {})}
        req = urllib.request.Request(url.rstrip("/") + "/chat/completions", json.dumps(body).encode(),
                                     {"Content-Type": "application/json"})
        c = json.load(urllib.request.urlopen(req, timeout=300))["choices"][0]
        return c["message"].get("content") or "", c["finish_reason"]
    return read


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("model", choices=["tesseract", *MODELS])
    ap.add_argument("--images", required=True, type=Path)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--url", default="http://localhost:8000/v1")
    ap.add_argument("--max-tokens", type=int, default=2048)
    ap.add_argument("--workers", type=int, default=4)
    a = ap.parse_args()
    read = tesseract if a.model == "tesseract" else vlm(MODELS[a.model], a.url, a.max_tokens)
    a.out.mkdir(parents=True, exist_ok=True)
    dst = a.out / f"{a.model}.jsonl"
    done = {json.loads(l)["id"] for l in open(dst)} if dst.exists() else set()
    todo = [p for p in sorted(a.images.iterdir()) if p.suffix.lower() in (".png", ".jpg", ".jpeg") and p.stem not in done]

    def one(p):
        t = time.time()
        try:
            text, fin = read(p)
        except Exception as e:
            return p.stem, None, f"{type(e).__name__}: {e}", 0
        return p.stem, text, fin, round(time.time() - t, 2)

    failed, t0 = 0, time.time()
    with ThreadPoolExecutor(a.workers) as ex, open(dst, "a", encoding="utf-8") as fh:
        for sid, text, fin, sec in ex.map(one, todo):
            if text is None:
                failed += 1; print("FAILED", sid, fin, file=sys.stderr, flush=True); continue
            fh.write(json.dumps({"id": sid, "text": text, "finish": fin, "seconds": sec}) + "\n")
            fh.flush()
    print(f"{a.model}: {len(todo) - failed} read, {failed} failed, {time.time() - t0:.0f}s")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()
