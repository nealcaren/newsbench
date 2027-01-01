#!/usr/bin/env python3
"""Draw random Chronicling America pages for NewsBench 2.0 and download their scans.

    python3 gold2/draw.py --out <dir> --seed 20270101 [--full]

Each slot below draws one page, every page in the slot's years being equally likely: a year is picked
in proportion to its page count, then a page number within the year (found by halving the year where it
holds more pages than one search may return). One page per title, until a slot has found no new title in
200 draws; repeats are then allowed and marked. --full draws the 300 pages of the full set instead of the
pilot's 20; ids carry on from the pilot's, so copy the pilot's pages.jsonl, counts.json and scans in first. Pages not in English are skipped and logged.

Writes <dir>/counts.json (pages per year), pages.jsonl (drawn), skipped.jsonl, scans/<id>.jpg, and
views/<id>-<n>.jpg: the area around the first random points, with the point marked, for choosing the patch.
Stdlib plus Pillow. Safe to rerun: finished work is kept. Stays under the Library's 20 searches a minute.
"""
import argparse, http.client, json, random, threading, time, urllib.error, urllib.parse, urllib.request
from calendar import monthrange
from concurrent.futures import Future, ThreadPoolExecutor
from pathlib import Path

SLOTS = [(1770, 1799, 1), (1800, 1829, 1), (1830, 1849, 1), (1850, 1859, 1), (1860, 1869, 1), (1870, 1879, 1),
         (1880, 1889, 2), (1890, 1899, 2), (1900, 1909, 2), (1910, 1919, 2), (1920, 1930, 3),
         (1931, 1940, 1), (1941, 1950, 1), (1951, 1963, 1)]
# one more where a page listed as English wasn't (p1850-10, p1880-25, p1890-28, p1900-24, p1920-10, p1941-9)
FULL = [(1770, 1799, 15), (1800, 1829, 15), (1830, 1849, 15), (1850, 1859, 16), (1860, 1869, 15), (1870, 1879, 15),
        (1880, 1889, 34), (1890, 1899, 34), (1900, 1909, 34), (1910, 1919, 33), (1920, 1930, 34),
        (1931, 1940, 15), (1941, 1950, 16), (1951, 1963, 15)]
SITE, PER, LIMIT = "https://www.loc.gov/collections/chronicling-america/", 100, 100_000
AGENT = {"User-Agent": "newsbench-sampler/1.0"}
AHEAD, WORKERS = 8, 4                                     # pages looked up ahead of time, and threads doing it
last, lock, stop, kept, keep = [0.0], threading.Lock(), threading.Event(), {}, threading.Lock()


def once(key, fn):
    """fn()'s answer, asked for once however many threads want it. Failures are not kept."""
    with keep:
        f = kept.get(key)
        mine = f is None
        if mine:
            f = kept[key] = Future()
    if mine:
        try:
            f.set_result(fn())
        except BaseException as e:
            with keep:
                kept.pop(key, None)
            f.set_exception(e)
    return f.result()


def fetch(url):
    def get():
        with urllib.request.urlopen(urllib.request.Request(url, headers=AGENT), timeout=180) as r:
            return r.read()
    return once(url, get)


def search(start, end, page=1, rows=PER):
    return once((start, end, page, rows), lambda: ask(start, end, page, rows))


def ask(start, end, page, rows):
    q = urllib.parse.urlencode({"dl": "page", "dates": f"{start}/{end}", "c": rows, "sp": page, "fo": "json",
                                "at": "pagination,results"})      # start_date and end_date are ignored by the JSON reply
    for attempt in range(4):
        with lock:                                        # one search every 3.5 seconds, whatever the thread
            time.sleep(max(0, last[0] + 3.5 - time.time())); last[0] = time.time()
            if stop.is_set():
                raise SystemExit("stopped")
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(f"{SITE}?{q}", headers=AGENT), timeout=90))
            return int(r["pagination"]["of"]), r["results"]
        except urllib.error.HTTPError as e:
            if e.code == 429:
                print("429 from loc.gov: blocked for an hour", flush=True)
                stop.set()                                # no other thread may ask again
                raise SystemExit("429 from loc.gov: blocked for an hour. Rerun after that; finished work is kept.")
            if e.code == 404 and attempt == 1:            # past the last result, or nothing in these dates
                print("404", start, end, "page", page, flush=True)
                return 0, []
            if attempt == 3:
                raise
        except (OSError, ValueError, KeyError, http.client.HTTPException):
            if attempt == 3:
                raise
        time.sleep(15 * (attempt + 1))


def months(y):
    return [(f"{y}-{m:02d}-01", f"{y}-{m:02d}-{monthrange(y, m)[1]}") for m in range(1, 13)]


def pick(rng, year, total, cache):
    """One page of the year, every page equally likely."""
    k, span, left = rng.randrange(total), (f"{year}-01-01", f"{year}-12-31"), months(year)
    while total > LIMIT:                                  # keep the half of the months that holds page k
        if len(left) == 1:
            raise SystemExit(f"{span}: over {LIMIT} pages in a month; split it by day")
        half = left[:len(left) // 2]
        name = f"{half[0][0]}/{half[-1][1]}"
        if name not in cache:
            cache[name] = search(half[0][0], half[-1][1], rows=1)[0]
        if k < cache[name]:
            left, total = half, cache[name]
        else:
            left, total, k = left[len(half):], total - cache[name], k - cache[name]
        span = (left[0][0], left[-1][1])
    _, rows = search(*span, page=k // PER + 1)
    odd = [r for r in rows if not span[0] <= str(r.get("date"))[:10] <= span[1]]
    if len(odd) > len(rows) // 10:                        # the Library ignored the dates; a few stray records are its own errors
        raise SystemExit(f"{span}: {len(odd)} of {len(rows)} pages in the reply are from other dates")
    row = rows[k % PER] if k % PER < len(rows) else None
    return dict(row, stray=True) if row in odd else row


def first(v):
    return (v[0] if v else "") if isinstance(v, list) else v or ""


def full_size(row):
    """The largest version of the page's image."""
    for u in row.get("image_url") or []:
        if "/image-services/iiif/" in u:
            return u.split("#")[0].split("/full/")[0] + "/full/pct:100/0/default.jpg"


def judge(row, titles, attempt):
    """(why the page can't be used or None, languages, title number, image address)"""
    if row is None:
        return "no such result", [], "", None
    if row.get("stray"):
        return f"its date, {row.get('date')}, is outside the dates searched", [], "", None
    lang = [str(l).lower() for l in (row.get("language") or [])]
    lccn, url, why = first(row.get("number_lccn")), full_size(row), None
    if lang and "english" not in lang:
        why = "not English: " + ", ".join(lang)
    elif lccn in titles and attempt < 200:
        why = "title already drawn"
    elif not url or not lccn:
        why = "no image or title number in the record"
    return why, lang, lccn, url


def look_ahead(seed, sid, years, counts, cache, titles):
    """Fetch what main() will ask for at this id. It makes the same draws and decides nothing."""
    rng = random.Random(f"{seed}-{sid}")
    for attempt in range(300):
        y = rng.choices(years, [counts[str(v)] for v in years])[0]
        why, _, _, url = judge(pick(rng, y, counts[str(y)], cache), titles, attempt)
        if why is None:
            fetch(url)
            return


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", required=True, type=Path)
    ap.add_argument("--seed", type=int, default=20270101)
    ap.add_argument("--full", action="store_true")
    a = ap.parse_args()
    from PIL import Image, ImageDraw
    Image.MAX_IMAGE_PIXELS = None
    slots = FULL if a.full else SLOTS
    for d in ("scans", "views"):
        (a.out / d).mkdir(parents=True, exist_ok=True)
    cf, pf = a.out / "counts.json", a.out / "pages.jsonl"
    counts = json.loads(cf.read_text()) if cf.exists() else {}
    todo = [y for y in range(slots[0][0], slots[-1][1] + 1) if str(y) not in counts]
    with ThreadPoolExecutor(3) as ex:                     # replies are slow; the spacing in search() still holds
        for y, n in zip(todo, ex.map(lambda y: search(f"{y}-01-01", f"{y}-12-31", rows=1)[0], todo)):
            counts[str(y)] = n
            cf.write_text(json.dumps(counts))
    print("pages", sum(counts.values()), flush=True)

    done = {r["id"]: r for r in map(json.loads, open(pf))} if pf.exists() else {}
    titles, cache = {r["lccn"] for r in done.values()}, {}
    xf = a.out / "halves.json"                            # page counts of part-years, kept for a rerun
    if xf.exists():
        cache = json.loads(xf.read_text())
    work = [(f"p{lo}-{i + 1}", lo, list(range(lo, hi + 1))) for lo, hi, n in slots for i in range(n)]
    work = [w for w in work if w[0] not in done]
    ex, ahead = ThreadPoolExecutor(WORKERS), {}
    try:
        for at, (sid, lo, years) in enumerate(work):
            for s, _, ys in work[at:at + AHEAD]:
                if s not in ahead:
                    ahead[s] = ex.submit(look_ahead, a.seed, s, ys, counts, cache, titles)
            ahead.pop(sid).exception()                    # wait for it; a failure is met again, and dealt with, below
            rng = random.Random(f"{a.seed}-{sid}")
            for attempt in range(300):
                y = rng.choices(years, [counts[str(v)] for v in years])[0]
                row = pick(rng, y, counts[str(y)], cache)
                xf.write_text(json.dumps(dict(cache)))
                why, lang, lccn, url = judge(row, titles, attempt)
                row = row or {}
                if why is None:
                    try:
                        (a.out / "scans" / f"{sid}.jpg").write_bytes(fetch(url))
                        kept.pop(url, None)
                        im = Image.open(a.out / "scans" / f"{sid}.jpg").convert("RGB")
                    except (OSError, ValueError, http.client.HTTPException) as e:
                        why = f"image failed: {e}"
                if why is None:
                    break
                with open(a.out / "skipped.jsonl", "a") as fh:
                    fh.write(json.dumps({"id": sid, "year": y, "why": why, "url": row.get("url")}) + "\n")
            else:
                raise SystemExit(f"{sid}: nothing usable in 300 draws")
            pts = [(int(rng.uniform(.03, .97) * im.width), int(rng.uniform(.03, .97) * im.height)) for _ in range(12)]
            for j, (x, yy) in enumerate(pts[:4]):
                w, h = im.width // 6, im.height // 8
                box = (max(0, x - w), max(0, yy - h), min(im.width, x + w), min(im.height, yy + h))
                v = im.crop(box); p = (x - box[0], yy - box[1]); r = max(8, im.width // 300)
                ImageDraw.Draw(v).ellipse((p[0] - r, p[1] - r, p[0] + r, p[1] + r), outline=(255, 0, 0), width=max(3, r // 3))
                v.save(a.out / "views" / f"{sid}-{j + 1}.jpg", quality=88)
            rec = {"id": sid, "date": row.get("date"), "title": first(row.get("partof_title")) or row.get("title"),
                   "lccn": lccn, "language": lang, "url": row.get("url"), "image": url, "year": y,
                   "repeat": lccn in titles,
                   "width": im.width, "height": im.height, "points": pts}
            with open(pf, "a") as fh:
                fh.write(json.dumps(rec) + "\n")
            titles.add(lccn)
            print(sid, rec["date"], rec["title"], im.size, flush=True)
    finally:
        stop.set(); ex.shutdown(wait=False, cancel_futures=True)


if __name__ == "__main__":
    main()
