#!/usr/bin/env python
"""Remake ocr-results/chandra2-wholepage from the saved markdown of a whole-page Chandra OCR 2 run.

    python slurm/clean_chandra_wholepage.py <folder of page .md files> ocr-results/chandra2-wholepage

Leaves out picture descriptions, which Chandra writes in its own words, then turns the markdown into plain text.
The run: chandra-ocr 0.3.0, prompt ocr_layout, up to 28,000 output tokens a page, vLLM 0.17.0.
"""
import re, sys
from pathlib import Path


def to_plain(md: str) -> str:
    """Markdown/HTML -> plain text, keeping line structure."""
    s = re.sub(r"<img[^>]*>", " ", md)
    s = re.sub(r"(?i)<br\s*/?>|</(p|div|tr|li|h\d)>", "\n", s)
    s = re.sub(r"(?i)</t[dh]>", " ", s)
    s = re.sub(r"<[^>]+>", " ", s)
    s = re.sub(r"`{3}.*?`{3}", " ", s, flags=re.S)
    s = re.sub(r"(?m)^\s*\|?[\s:|-]*-{3,}[\s:|-]*$", " ", s)   # table rules
    s = re.sub(r"[#*_>|`$\\]+", " ", s)
    s = s.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">").replace("&nbsp;", " ")
    s = re.sub(r"[ \t]+", " ", s)
    s = re.sub(r"\n\s*\n+", "\n\n", s)
    return s.strip()


if __name__ == "__main__":
    src, out = map(Path, sys.argv[1:3])
    out.mkdir(parents=True, exist_ok=True)
    for f in sorted(src.glob("*.md")):
        (out / (f.stem + ".txt")).write_text(to_plain(re.sub(r"!\[[^\]]*\](\([^)]*\))?", "", f.read_text())))
