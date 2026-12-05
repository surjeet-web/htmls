# Translation report — Jyotisha-ganita-sastra, Part One (1897)

## The source is an image-only PDF

```
pages            190
image objects    190   (one per page)
embedded fonts   0
ToUnicode map    none
```

There is no text layer at all, so OCR is the only path to text. This is the opposite of the
1947 English book in this repository, which had a clean text layer and needed structural
parsing rather than recognition.

## What OCR recovered

| Page class | Pages | Meaning |
| --- | --- | --- |
| Prose | 155 | Running text: definitions, rules, explanation |
| Table | 28 | Numeric ephemeris-style tables; digits read cleanly, headers partly |
| Sparse | 7 | Title, ornaments, chapter breaks |
| Unusable | 1 | PDF p.4 — a ruled numeric grid read as "1. 2. 3. … 1000." |

Median text per page is about 95 words, which matches the book's nature: a computational
almanac manual, dense with worked numbers, light on prose.

## What has been translated

| Section | Pages | Status |
| --- | --- | --- |
| Title page, imprint | 3 | Translated, with the compositor line flagged as corrupted |
| Navagraha stotra (verses 1–10) | 5–8 | **Structural summary only** — verse text is too degraded to translate honestly |
| Introduction: the elements of the panchanga | 9–20 | **Translated in full**, page by page |
| Qualifications of an astrologer, colophon | 21–27 | Translated in full |
| **Complete table of contents**, chapters I–XI | 28–34 | Translated in full — the whole book's structure in English |
| Source abbreviations | 35 | Translated, 5 titles marked uncertain |
| Chapter I §1–2: methods of computation, notation, measures, square root | 36–45 | Translated in full |
| Chapter I §3: the seven khandas | 46–48 | Translated in full |
| Chapter II §1–3: creation epoch, kalpa, manvantara, with worked examples | 49–56 | Translated in full, all figures preserved |
| Chapter II §4–14: yugas and every era conversion (Kali, Śaka, Pāṇḍava, Vikrama, Pojarāja, Kollam, Pratāparudra, Rāmadeva, Kṛṣṇarāya, Christian) | 57–66 | Translated in full, all constants preserved |
| Chapter II §15–18: Parsi and Hijri eras, Bṛhaspati-cakra (both methods), saṁvatsara-gaṇa | 67–72 | Translated in full, formulas preserved |

Output files:

- `en/01-front-matter.md` — pages 1–8
- `en/02-introduction-panchanga-elements.md` — pages 9–20: tithi, nakshatra, yoga, karana, the
  three kinds of day, the three kinds of year, ayana and ayanamsa, year-fruits
- `en/03-introduction-end-and-contents.md` — pages 21–32
- `en/04-contents-end-and-chapter-1.md` — pages 33–45
- `en/05-abda-ganita-creation-epoch.md` — pages 46–56
- `en/06-yuga-and-era-conversions.md` — pages 57–66
- `en/07-parsi-hijri-and-jupiter-cycle.md` — pages 67–72

Coverage: **66 of 155 prose pages (43%)**, plus the complete contents, which means the
structure of all eleven chapters is now readable in English even where the body is not yet
translated.

## What is not translated yet, and why

- **89 prose pages** remain (73–190). They are legible and translatable; the constraint is
  throughput, not quality. At the rate of the current hand-reviewed translation this is roughly
  five more passes.
- **28 table pages** should not be translated wholesale. Their value is the numbers, which OCR
  already captures. What they need is header translation and a machine-readable transcription
  (columns for Kaliyugadi, samvatsara, weekday, tithi, nakshatra, etc.), not prose.
- **Verses 1–10** (pdf pp.5–8) are written in old verse Tamil and the scan mangles the
  ligatures. A verse translation from this image would be invention. Re-OCR at 400 dpi from
  the paper original, or a Tamil-specialised model, is required first.

## Seven terms are deliberately left marked `[?]`

`tivācciyam`, `āka`, `piśaka`, `kathā-vākkiyam`, `aḥkam`, `mākāta`, `kaṇṭa-tiṉam`.

The Tamil is legible in each case; the referent is not certain. They are recorded as
`uncertain: true` in `glossary.json` rather than given a confident English gloss, because a
wrong gloss here would propagate into every later translation of the book.

## How to continue

```bash
export LLM_BASE_URL=https://api.deepseek.com/v1
export LLM_API_KEY=...
export LLM_MODEL=deepseek-chat

python3 pipeline/translate.py \
  --transcript knowledge/jyotisha-ganita-1897/ta/ocr_transcript.md \
  --out knowledge/jyotisha-ganita-1897/en \
  --glossary knowledge/jyotisha-ganita-1897/glossary.json \
  --pages 21-190 --batch 5 --llm
```

The runner skips pages already recorded in output headers, so it resumes rather than
re-translates, and writes one Markdown file per batch of five pages with the page numbers in
the filename and in the front matter.

## Quality rules this translation follows

1. No number is ever altered. Where the book uses ditto marks, the translation keeps them
   instead of filling in values the author did not state.
2. Unreadable text is marked `[unclear]`, never guessed.
3. Technical terms are transliterated and glossed at first use, then used consistently
   according to `glossary.json`.
4. Translator insertions are bracketed and italicised; nothing is added silently.
