#!/usr/bin/env python
"""Read the NewsBench pages with Chandra OCR 2 on a vLLM server: whole pages, or a layout model's boxes.

    python chandra_bench.py pages images/*.jpg --out W/chandra-page --url http://localhost:8000      # layout prompt
    python chandra_bench.py boxes W/as-plain.parquet --out W/chandra-as --url http://localhost:8000  # box prompt
    python chandra_bench.py text W/chandra-page --name chandra2-wholepage      # -> ocr-results/<name>/<page>.txt

Requests go through Datalab's own chandra-ocr package: its prompts, image sizes and sampling, and up to 6 retries at a
higher temperature when a reply ends in a loop. Whole pages get 28,000 output tokens, not the package's 12,384, so that
a dense page isn't cut off; `pages --max-tokens 12384 --only-longer-than W/chandra-page` reads the pages that went over
the package's limit again with it. Raw replies are kept in <out>/raw.jsonl; finished ids are skipped on a rerun.
`text` keeps page headers and footers, and leaves out Image, Figure and Diagram blocks, where Chandra describes a
picture in its own words (--pictures keeps them). The boxes file is a crop shard of `newspaper-ocr run --layout-only`.
"""
import argparse, io, json, sys, time
from concurrent.futures import ThreadPoolExecutor, as_completed
from html.parser import HTMLParser
from pathlib import Path

ROOT = Path(__file__).resolve().parent
PICTURES = {"image", "figure", "diagram"}
BREAK = {"p", "div", "br", "tr", "li", "table", "ul", "ol", "hr", "h1", "h2", "h3", "h4", "h5", "h6", "caption"}
VOID = {"br", "hr", "img", "input"}


class Text(HTMLParser):
    """Chandra's HTML to plain text."""
    def __init__(self, pictures=False):
        super().__init__(convert_charrefs=True)
        self.pictures, self.out, self.depth, self.skip = pictures, [], 0, None

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag == "div":
            self.depth += 1
            if self.skip is None and not self.pictures and (a.get("data-label") or "").lower() in PICTURES:
                self.skip = self.depth
        if self.skip is None:
            if tag in BREAK:
                self.out.append("\n")
            elif tag in ("td", "th"):
                self.out.append(" ")
            if tag == "img" and self.pictures:
                self.out.append(f" {a.get('alt') or ''} ")

    def handle_endtag(self, tag):
        if self.skip is None and tag in BREAK - VOID:
            self.out.append("\n")
        if tag == "div":
            if self.skip == self.depth:
                self.skip = None
            self.depth = max(0, self.depth - 1)

    def handle_data(self, data):
        if self.skip is None:
            self.out.append(data)


def plain(html, pictures=False):
    p = Text(pictures)
    p.feed(html)
    p.close()
    lines = (" ".join(ln.split()) for ln in "".join(p.out).split("\n"))
    return "\n".join(ln for ln in lines if ln)


def rows(path):
    f = Path(path) / "raw.jsonl"
    return [json.loads(ln) for ln in f.open(encoding="utf-8")] if f.exists() else []


def items(a):
    """(id, function giving the image) for each page or box."""
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    if a.cmd == "pages":
        longer = {r["id"] for r in rows(a.only_longer_than) if r["tokens"] > a.max_tokens} if a.only_longer_than else None
        for f in sorted(map(Path, a.source)):
            if longer is None or f.stem in longer:
                yield f.stem, lambda f=f: Image.open(f).convert("RGB")
    else:
        import pyarrow.parquet as pq
        for row in pq.read_table(a.source[0]).to_pylist():
            if row["error"]:
                raise SystemExit(f"{row['source']}: {row['error']}")
            for c in row["crops"]:
                yield (f"{Path(row['source']).stem}/{c['article']:04d}/{c['box']:03d}",
                       lambda j=c["jpeg"]: Image.open(io.BytesIO(j)).convert("RGB"))


def read(a):
    from chandra.model.schema import BatchInputItem
    from chandra.model.util import detect_repeat_token
    import functools, chandra.model.vllm as cv    # the OpenAI client gives up on a request after 10 minutes
    cv.OpenAI = functools.partial(cv.OpenAI, timeout=3600)
    generate_vllm = cv.generate_vllm
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    done = {r["id"] for r in rows(out)}
    todo = [x for x in items(a) if x[0] not in done]
    prompt = "ocr_layout" if a.cmd == "pages" else "ocr"

    def one(item):
        t = time.time()
        r = generate_vllm([BatchInputItem(image=item[1](), prompt_type=prompt)], max_output_tokens=a.max_tokens,
                          vllm_api_base=a.url, vllm_model_name=a.served_name)[0]
        return dict(id=item[0], html=r.raw, tokens=r.token_count, cut=r.token_count >= a.max_tokens,
                    loop=detect_repeat_token(r.raw), error=r.error, seconds=round(time.time() - t, 1))

    failed, t0 = 0, time.time()
    with ThreadPoolExecutor(a.workers) as ex, (out / "raw.jsonl").open("a", encoding="utf-8") as fh:
        for fut in as_completed([ex.submit(one, x) for x in todo]):
            r = fut.result()
            if r["error"]:
                failed += 1
                print("FAILED", r["id"], file=sys.stderr, flush=True)
                continue
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
            fh.flush()
            if a.cmd == "pages" or r["cut"] or r["loop"]:
                print({k: v for k, v in r.items() if k != "html"}, flush=True)
    print(f"{out}: {len(todo) - failed} read, {failed} failed, {time.time() - t0:.0f}s", flush=True)
    sys.exit(bool(failed))


def text(a):
    pages = {}
    for folder in a.source:                        # a later folder's pages replace an earlier one's
        new = {}
        for r in sorted(rows(folder), key=lambda r: r["id"]):
            new.setdefault(r["id"].split("/")[0], []).append(r)
        pages |= new
    out = ROOT / "ocr-results" / a.name
    out.mkdir(parents=True, exist_ok=True)
    for page, rs in pages.items():
        (out / f"{page}.txt").write_text("\n\n".join(t for r in rs if (t := plain(r["html"], a.pictures))) + "\n",
                                         encoding="utf-8")
    every = [r for rs in pages.values() for r in rs]
    print(f"{a.name}: {len(pages)} pages, {len(every)} replies, {sum(r['tokens'] for r in every)} tokens, "
          f"{sum(r['cut'] for r in every)} cut off, {sum(r['loop'] for r in every)} ending in a loop")


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("cmd", choices=["pages", "boxes", "text"])
    ap.add_argument("source", nargs="+")
    ap.add_argument("--out")
    ap.add_argument("--name")
    ap.add_argument("--url", default="http://localhost:8000")
    ap.add_argument("--served-name", default="chandra")
    ap.add_argument("--workers", type=int, default=16)
    ap.add_argument("--max-tokens", type=int, default=0, help="default: 28,000 for pages, 12,384 for boxes")
    ap.add_argument("--only-longer-than", help="pages: only those whose reply in this folder is over --max-tokens")
    ap.add_argument("--pictures", action="store_true", help="text: keep the descriptions of pictures")
    a = ap.parse_args()
    a.max_tokens = a.max_tokens or (28000 if a.cmd == "pages" else 12384)
    if not (a.name if a.cmd == "text" else a.out):
        ap.error("text needs --name; pages and boxes need --out")
    text(a) if a.cmd == "text" else read(a)
