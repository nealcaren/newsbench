# Kinds of mistakes, by OCR system

Made by `python3 error_rates.py --write docs/error-rates.md`. What the types mean is in `error_types.py`.

82,343 words on 19 pages, without 543 cut off at an edge. Mistakes per 10,000 words.

| Type | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|
| Typo or old spelling put right | 2.1 | 5.2 | 4.3 | 7.3 | 4.6 | 5.3 | 5.7 | 5.7 | 1.9 | 0.1 |
| Misread as another real word | 10.6 | 9.6 | 14.5 | 12.1 | 13.2 | 12.3 | 22.3 | 27.3 | 21.3 | 182.4 |
| Misread as a non-word | 17.5 | 15.2 | 20.6 | 9.6 | 16.5 | 10.3 | 13.2 | 27.8 | 39.8 | 309.9 |
| Wrong number | 5.3 | 6.1 | 8.0 | 7.4 | 6.6 | 8.4 | 7.2 | 14.6 | 18.1 | 52.3 |
| Word completed | 0.7 | 0.1 | 0.1 | 1.2 | 0.2 | 0.5 | 1.0 | 0.4 | 0.0 | 0.0 |
| Long s read as f | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.1 | 0.7 |
| Print skipped | 17.6 | 14.2 | 19.1 | 16.6 | 13.1 | 15.7 | 14.7 | 34.5 | 18.0 | 159.2 |
| Words repeated | 1.9 | 6.2 | 2.6 | 4.1 | 3.5 | 6.1 | 9.7 | 2.9 | 11.9 | 5.2 |
| Words added | 7.8 | 9.6 | 8.4 | 8.6 | 8.4 | 14.1 | 20.3 | 10.6 | 22.7 | 154.7 |
| **All** | **64** | **66** | **77** | **67** | **66** | **73** | **94** | **124** | **134** | **865** |
| 95% range | 26 to 109 | 32 to 107 | 37 to 125 | 30 to 114 | 31 to 107 | 34 to 121 | 44 to 151 | 55 to 208 | 53 to 229 | 471 to 1294 |
| Worse than glm-ocr by |  | -5 to 11 | 6 to 23 | -3 to 11 | -5 to 12 | -0 to 23 | 5 to 81 | 28 to 99 | 27 to 121 | 444 to 1185 |

By kind of print, all types together, per 10,000 words of that kind.

| Print | Words | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|---|
| articles | 67,942 | 37 | 43 | 49 | 45 | 44 | 44 | 77 | 73 | 77 | 576 |
| ads | 8,093 | 173 | 177 | 201 | 182 | 173 | 235 | 204 | 323 | 368 | 1950 |
| headlines | 934 | 128 | 139 | 139 | 86 | 171 | 171 | 128 | 161 | 246 | 2559 |
| tables | 5,374 | 225 | 186 | 253 | 182 | 179 | 179 | 153 | 467 | 484 | 2594 |

Traps: of the words where a reader could put the print right, the share it did (and the share misread).

| Trap | Words | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|---|
| misprint | 33 | 52% (3%) | 64% (9%) | 61% (6%) | 94% (6%) | 61% (3%) | 70% (9%) | 91% (3%) | 70% (3%) | 55% (15%) | 0% (21%) |
| old spelling | 21 | 5% (0%) | 29% (0%) | 10% (0%) | 24% (0%) | 29% (0%) | 19% (0%) | 19% (0%) | 29% (5%) | 5% (10%) | 0% (14%) |
| dialect | 154 | 1% (1%) | 5% (2%) | 8% (5%) | 10% (1%) | 6% (2%) | 7% (2%) | 4% (6%) | 13% (4%) | 1% (2%) | 0% (8%) |
| cut off | 211 | 29% (9%) | 13% (10%) | 11% (16%) | 24% (15%) | 30% (12%) | 18% (12%) | 21% (14%) | 15% (9%) | 25% (16%) | 2% (46%) |

Phrases rewritten so that they read well but say something else (places).

| Print | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|
| clear | 0 | 0 | 1 | 2 | 1 | 1 | 3 | 1 | 2 | 0 |
| damaged | 0 | 2 | 0 | 4 | 0 | 1 | 4 | 0 | 0 | 0 |
