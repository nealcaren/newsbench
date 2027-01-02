# NewsBench

A small, focused benchmark for **transcribing dense, multi-column historical
newspaper pages** — masthead, several columns, mixed article/advertisement layout,
small degraded type. It measures not just character recognition but **layout
understanding and reading order**, the part that generic OCR benchmarks miss.

> How well can an OCR system or vision LLM read a full newspaper page — every column,
> in the right order — not just the one article a reader cares about?

Fully self-contained: the corpus, the gold transcriptions, and the scoring tools
all live here. Bring your own OCR output and score it.

## The corpus

Nineteen **complete, long, original newspaper pages** from Library of Congress
[By the People](https://crowd.loc.gov/) crowd transcriptions, each shipping with a
volunteer gold-standard transcription.

| Property | Value |
|:---|:---|
| Pages | 19, all scored |
| Publications | ~13 distinct papers (The Liberator, Boston Daily Advertiser, Hartford Daily Courant, Des Moines Register & Leader, and others) |
| Eras | 1850s abolitionist broadsheets through 1919 |
| Words per page | 1,892 – 8,966 (median ≈ 3,300) |
| Total gold words | ~82,000 |
| Every page | a complete edge-to-edge printed page, not a clipping or excerpt |

Pages were verified by eye to be true full newspaper sheets and required to carry a
long gold transcription (≥ ~1,900 words). Two pages whose volunteer gold covered only
part of the page were completed from the scans, so all 19 are scored. 534 errors in three rounds (typos, modernized spellings,
skipped lines, duplicated passages, words guessed where the scan shows nothing) were corrected against the scans to a diplomatic
standard; each is listed in [docs/gold-errata.csv](docs/gold-errata.csv), the latest 46 with
[pictures from the scans](docs/gold-errata-images.md). See
**[docs/methodology.md](docs/methodology.md)** for corpus selection, sourcing caveats,
the restored pages, the corrections, and provenance.

## Files

```
images/            page scans (<id>.jpg), original LoC filenames
txt/               matching gold transcriptions (<id>.txt), volunteer text with corrections
newsbench.csv      manifest: image_name, collection, words, tier, exclude, newspaper_note
ocr-results/       one folder per system: <model-name>/<id>.txt
```

## Scoring tools

```bash
pip install -r requirements.txt   # rapidfuzz (fast); scipy for score.py --aligned
```

| Script | What it does |
|:---|:---|
| `score.py` | Per-model quality table: `overall` (1 − CER), `cased`, `chrF`, `bowF1`, and the reading-order `gap`. `--aligned` adds block-aligned CER. |
| `scoresheet.py` | Combined sheet — quality + cost + speed, one row per `ocr-results/` folder. `--csv` writes `scoresheet.md` / `scoresheet.csv`. |
| `txt-2026-12/` | The reference as it was before the January 2027 corrections. `--gold txt-2026-12` on `score.py` or `scoresheet.py` reproduces older published scores. |
| `score_order.py` | Word-level recall/precision + ordering-gap breakdown. |
| `error_types.py` | Sorts every mistake into a type by rule (typo put right, misread, skipped, added, ...) and lists them. |
| `error_rates.py` | Rates of each type per 10,000 words, by kind of print, and how often a system "corrects" what is printed. Results: [`docs/error-rates.md`](docs/error-rates.md). |
| `run_newspaper_ocr.py` | Runner that drives the [`newspaper-ocr`](https://github.com/nealcaren/newspaper-ocr) pipeline over `images/`. |

Metrics are designed to separate **recognition** from **reading order**: plain CER
punishes a correctly-read-but-mis-ordered page almost as hard as a misread one, so
`chrF` (local n-grams) and `bowF1` (order-free) stay high when only the order is
wrong, and `gap = bowF1 − overall` isolates the segmentation/ordering penalty.
Line-break hyphens (`mus-` / `tered`) are joined in both gold and output before
scoring, so engines that keep printed hyphenation aren't charged for it. Full details
in [docs/methodology.md](docs/methodology.md).

## Score your own system

Write one plain-text file per page to `ocr-results/<your-model-name>/<id>.txt`
(matching the image stem in `images/`), then:

```bash
python score.py        # auto-discovers every folder under ocr-results/
python scoresheet.py   # combined quality/cost/speed sheet
```

Folders starting with `_` (smoke tests, scratch runs) are ignored. The
`human-volunteer-v1` row is the original volunteer transcription scored against the
corrected gold, a reference ceiling rather than a system.

## License

Code: [MIT](LICENSE). Page scans and gold transcriptions are U.S. Library of Congress
*By the People* public-domain / CC0 materials — please credit
[crowd.loc.gov](https://crowd.loc.gov/). Details in
[docs/methodology.md](docs/methodology.md).
