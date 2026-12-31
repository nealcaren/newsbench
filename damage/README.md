# Damaged boxes: does the model read, or fill in?

GLM-OCR invents text on badly damaged print (runaway counting, descriptions of the image).
This test measures how much text a model makes up where the print is gone, and how much
surviving print it still reads.

`make_samples.py` takes 29 clean boxes from the NewsBench pages and destroys 0%, about 30%, about
65% or all of each one (torn away, stained, faded or smeared): 116 images. The gold text and the
damage are both known, so every gold word is marked visible, partly visible or hidden.

```bash
pip install rapidfuzz numpy opencv-python-headless
python damage/make_samples.py --out /tmp/damage
python damage/run_boxes.py tesseract --images /tmp/damage/images --out /tmp/damage/reads
python damage/score_damage.py --samples /tmp/damage/samples.jsonl --reads /tmp/damage/reads --by-kind
```

`longleaf.sbatch` runs the VLMs in `models.json` through vLLM, one after another on one GPU.
`score_damage.py --help` and its docstring explain the columns.

Limits: the boxes had to be readable by Tesseract to locate their words, so `clean` favours
Tesseract; the damage is simulated; and the source pages are public, so a model may have seen them.

`score_rough.py` scores reads of real damaged boxes against references typed from the scans.

`score_marked.py` scores the 280 Negro World boxes, whose transcriptions mark doubtful words.

`combine.py` asks whether two or three models together invent less than one, from saved reads only.
`agree.py` writes the agreed text as a read file, `confident.py` keeps only the words one model was sure of.
`combine_letters.py` does it letter by letter: "wight" and "bight" give "·ight".

## The same models on whole NewsBench pages

`page_boxes.py cut` finds and orders PP-DocLayout boxes on all 19 pages, `run_boxes.py` or
`longleaf.sbatch` reads them, and `page_boxes.py join` writes one `ocr-results/<model>-samebox/`
folder per model for `score.py`. Every model reads identical boxes, so differences come from the
model and not from the layout.
