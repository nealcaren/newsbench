# Kinds of mistakes, by OCR system

Made by `python3 error_rates.py --write docs/error-rates.md`. What the types mean is in `error_types.py`.

82,342 words on 19 pages, without 543 cut off at an edge. Mistakes per 10,000 words.

| Type | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|
| Typo or old spelling put right | 2.4 | 5.6 | 4.6 | 7.7 | 5.0 | 5.7 | 6.1 | 6.1 | 2.2 | 0.1 |
| Misread as another real word | 10.6 | 9.6 | 14.6 | 12.1 | 13.5 | 12.1 | 22.5 | 27.4 | 21.3 | 182.7 |
| Misread as a non-word | 17.6 | 15.2 | 20.9 | 9.6 | 16.8 | 10.3 | 13.2 | 27.9 | 40.0 | 310.7 |
| Wrong number | 5.6 | 6.3 | 8.4 | 7.5 | 6.7 | 8.3 | 7.2 | 14.7 | 18.3 | 52.3 |
| Word completed | 0.7 | 0.1 | 0.1 | 1.2 | 0.2 | 0.5 | 1.0 | 0.4 | 0.0 | 0.0 |
| Long s read as f | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.1 | 0.7 |
| Print skipped | 17.1 | 13.7 | 18.6 | 16.2 | 12.6 | 15.5 | 14.2 | 34.1 | 17.7 | 159.5 |
| Words repeated | 1.9 | 6.2 | 2.4 | 4.1 | 3.5 | 6.1 | 9.7 | 2.9 | 12.0 | 5.2 |
| Words added | 7.5 | 9.4 | 8.0 | 8.4 | 7.9 | 14.1 | 20.0 | 10.6 | 22.7 | 154.5 |
| **All** | **64** | **66** | **78** | **67** | **66** | **73** | **94** | **124** | **134** | **866** |
| 95% range | 26 to 109 | 32 to 107 | 38 to 124 | 31 to 113 | 32 to 106 | 35 to 121 | 44 to 150 | 55 to 208 | 53 to 230 | 470 to 1295 |
| Worse than glm-ocr by |  | -5 to 11 | 6 to 23 | -3 to 11 | -6 to 13 | -0 to 23 | 4 to 81 | 28 to 99 | 27 to 121 | 443 to 1185 |

By kind of print, all types together, per 10,000 words of that kind.

| Print | Words | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|---|
| articles | 67,937 | 37 | 43 | 49 | 45 | 44 | 44 | 77 | 73 | 78 | 577 |
| ads | 8,096 | 172 | 174 | 200 | 178 | 169 | 235 | 200 | 321 | 367 | 1953 |
| headlines | 934 | 128 | 139 | 139 | 86 | 171 | 171 | 128 | 161 | 246 | 2559 |
| tables | 5,375 | 227 | 188 | 253 | 184 | 179 | 179 | 153 | 469 | 486 | 2597 |

Traps: of the words where a reader could put the print right, the share it did (and the share misread).

| Trap | Words | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|---|
| misprint | 36 | 56% (3%) | 67% (8%) | 64% (6%) | 94% (6%) | 64% (3%) | 72% (8%) | 92% (3%) | 72% (3%) | 56% (14%) | 0% (19%) |
| old spelling | 21 | 5% (0%) | 29% (0%) | 10% (0%) | 24% (0%) | 29% (0%) | 19% (0%) | 19% (0%) | 29% (5%) | 5% (10%) | 0% (14%) |
| dialect | 154 | 1% (1%) | 5% (2%) | 8% (5%) | 10% (1%) | 6% (2%) | 7% (2%) | 4% (6%) | 13% (4%) | 1% (2%) | 0% (8%) |
| cut off | 211 | 29% (9%) | 13% (10%) | 11% (16%) | 24% (15%) | 30% (12%) | 18% (12%) | 21% (14%) | 15% (9%) | 25% (16%) | 2% (46%) |

Phrases rewritten so that they read well but say something else (places).

| Print | glm-ocr | qwen | dots-mocr | olmocr | mineru | lightonocr | chandra | paddleocr-vl | surya | tesseract |
|---|---|---|---|---|---|---|---|---|---|---|
| clear | 0 | 0 | 1 | 2 | 1 | 1 | 3 | 1 | 2 | 0 |
| damaged | 0 | 2 | 0 | 4 | 0 | 1 | 4 | 0 | 0 | 0 |
