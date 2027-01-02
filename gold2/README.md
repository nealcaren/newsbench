# NewsBench 2.0: how pages are checked and scored

20 full Chronicling America pages. GLM-OCR, Qwen3.5-9B and PaddleOCR-VL read every box, and a person
settles the places where they differ. Some differences are settled by rule: the long s, words split at a
line end, and the same words in another order.

## The score

`score_pages.py` gives one number for each reader: the percentage of words it got wrong. In each box that
is the words it lacks or the words it has too many, whichever is more, over the words in print. Lower is
better.

**Print in bad shape.** The person checking goes by the ink, not by what the sentence needs.

| On the scan | In the text | In the score |
|---|---|---|
| Smudged but readable | the word | Like any other print |
| Partly readable | a `?` for each letter that can't be read, as in `?ut` | The readable letters count. Any letter passes for the `?`, and so does leaving it out |
| Not readable at all | "Can't be read" | Left out, for and against every reader[^1] |

The `?` rule is `fill_unread` in `score.py`, the same one NewsBench 1.0 uses.

Not scored as errors: a word split or joined at a line end, and words in another order. Fractions are
left out altogether.

**What the score can't see.** Where all three readers agree, their text is taken as right, so a mistake
they share is missed. `fourth.py` adds questions for some likely misprints they all put right.

[^1]: Leaving this print out hides a reader that makes words up where nothing can be read.
    `score_pages.py --filled` counts that separately: how many of the unreadable places each reader wrote
    words in, and how many `?` letters it gave. It is off by default and never part of the score. It counts
    only places a person looked at. Boxes with nothing to settle were never opened, and they are reported as
    not looked at. The counts are a minimum, since nobody is asked where all three readers write the same words.
