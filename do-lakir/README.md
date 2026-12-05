# Do Lakir knowledge engine — Stage 1

A working implementation of the four-layer architecture, proven end to end on one
complete book: **B. V. Raman, _Three Hundred Important Combinations_ (1947)**.

Book knowledge is extracted, structured and cited. User charts are never mixed in —
they meet the knowledge only at query time. This directory is the knowledge side.

```
do-lakir/
├── schema/schema.sql        PostgreSQL + pgvector schema (11 knowledge tables + personal schema)
├── pipeline/
│   ├── common.py            page/section parser, cluster merge, member recovery
│   ├── ingest.py            PDF or transcript → book.json, chapters.json, chunks.jsonl
│   ├── extract_rules.py     sections → structured rule records (regex + optional LLM)
│   ├── llm.py               provider abstraction (DeepSeek or any OpenAI-compatible endpoint)
│   ├── validate.py          citation integrity, coverage, review queue
│   ├── translate.py         bilingual translation runner (provider-driven, resumable)
│   └── load_postgres.py     idempotent loader for the schema
├── search/query.py          hybrid retrieval over rules and passages, citation-first
├── knowledge/jyotisha-ganita-1897/      Tamil, image-only scan, English translation layer
│   ├── book.json / glossary.json / translation_report.md
│   ├── ta/ocr_transcript.md             190 pages of OCR
│   └── en/                              translated front matter + introduction
└── knowledge/three-hundred-important-combinations/
    ├── book.json            metadata, checksums, extraction mode
    ├── chapters.json        document structure with page ranges
    ├── chunks.jsonl         350 page-level records, each with a citation address
    ├── rules.json           300 structured yoga records
    ├── validation_records.jsonl  per-rule automated checks
    ├── validation_report.md human-readable quality report
    └── stats.json           coverage, confidence and category distributions
```

## What the pipeline actually produced

| Metric | Result |
| --- | --- |
| Pages ingested | 350 / 350 |
| Yoga numbers covered | 300 / 300 |
| Rules with a definition | 299 |
| Rules with machine-parsed conditions | 191 |
| Rules with exceptions captured from remarks | 142 |
| Rules linked to example horoscopes | 143 |
| Citation checks passed | 279 (2 failed, 19 source-gap warnings, 18 flagged for review) |
| Average extraction confidence | 0.79 |

Every rule carries `source.pdf_page`, `source.printed_page`, the verbatim
definition quote and its SHA-256. Nothing is stored without a way back to the page.

## The hard part was structure, not OCR

The source is a digital PDF with a clean text layer, so text extraction was easy.
Turning 350 pages into 300 discrete rules was not. Four source quirks had to be
handled explicitly, and each one is why naive 500-token chunking fails here:

1. **Grouped yogas with one shared definition.** Nabhasa yogas 71–102 appear as bare
   title runs — `71. Yupa Yoga / 72. Ishu Yoga / 73. Sakti Yoga / 74. Danda Yoga` —
   followed by a single *Definition* and one *Results* paragraph that distributes
   effects by name. The parser merges the title run into one section, then splits the
   results by yoga name so each rule gets its own sentence.
2. **Inline numbered clauses.** Some sections define several yogas in one paragraph with
   trailing markers: `... Dhana Yoga is caused—118. ... —119.`. The splitter cuts the
   block on those markers, so each member gets its clause and not the whole paragraph.
3. **Missing headings.** Yoga 85 (Yava) and 102 (Sarpa) lost their headings in the text
   but are named inside the 84 and 101 blocks. A recovery pass reattaches them and
   records the recovery in the validation report instead of silently dropping them.
4. **Sub-headings with no title.** The Raja Yogas block uses headings like `#### 246`.
   These become field segments inside the parent section, so 245–247 keep their own
   definitions while the parent retains the shared lead text.

Yoga 259 has no resolvable clause: its marker is missing from the source paragraph, so
it is emitted with `needs_review: true` and an empty definition rather than a guessed one.
Yogas 247 and 248 fail the verbatim-quote check because their clauses straddle a page
break; both are listed in the validation report rather than quietly passed.

## Run it

```bash
python3 pipeline/ingest.py       --pdf book.pdf --out knowledge/my-book
python3 pipeline/extract_rules.py --transcript extracted.md --out knowledge/my-book
python3 pipeline/validate.py      --knowledge knowledge/my-book
python3 search/query.py           --knowledge knowledge/my-book --query "saturn marriage seventh house"
python3 search/query.py           --knowledge knowledge/my-book --yoga 5
psql "$DATABASE_URL" -f schema/schema.sql
python3 pipeline/load_postgres.py --knowledge knowledge/my-book --dsn "$DATABASE_URL"
```

No third-party Python packages are needed for extraction, validation or search.
`ingest.py --pdf` uses PyMuPDF when present; `load_postgres.py` uses psycopg 3.

### Optional LLM enrichment

`extract_rules.py --llm` routes each section through a provider and merges its output
over the heuristic record. Configure:

```bash
export LLM_BASE_URL=https://api.deepseek.com/v1
export LLM_API_KEY=...
export LLM_MODEL=deepseek-chat
```

The prompt forbids inventing rules, requires JSON, and falls back to the regex record
per section on any failure — so a provider outage degrades quality, never correctness.

## Retrieval contract

`search/query.py` ranks both structured rules and original passages with BM25 and
returns citations with every hit:

```
[5] Kemadruma Yoga  conf=0.8
  definition  When there are no planets on both sides of the Moon, Kemadruma Yoga is formed.
  exceptions  But there is distinct cancellation of the Kemadruma because (a) the kendras from the Moon are occupied...
  source      Three Hundred Important Combinations - B. V. Raman - Kemadruma Yoga, PDF p.32
```

This mirrors `rules.search_vector` and `knowledge_chunks.search_vector` in the schema,
so moving to PostgreSQL + pgvector changes the storage, not the interface.

## Book details (answers to the intake form)

| Question | Answer for this book | What it implies |
| --- | --- | --- |
| Format | Digital PDF, selectable text layer | Text extraction, no Tesseract; keep OCR path for scanned titles |
| Language | English | No transliteration layer needed here; Sanskrit terms retained as-is |
| Tradition | Vedic (jyotisha) | Single-tradition engine is enough for Stage 1 |
| Knowledge-engine scope | Start with Vedic, expand later | Schema is tradition-scoped (`books.tradition`, `rules.tradition`), not Vedic-hardcoded |

For the wider library, the same pipeline needs: a language detector, a
Devanagari/transliteration pair per passage, Tesseract for scanned books, and
duplicate detection by passage checksum across editions.

## Deliberate non-goals at this stage

- **No fine-tuning.** The knowledge lives in structured records with page provenance.
- **No chart calculation.** Deterministic ephemeris work belongs in its own service
  writing to `personal.*`; this pipeline never computes or stores a chart.
- **No cross-book reasoning yet.** `relationships` and `concepts` tables exist and are
  populated only where the book itself cross-references another yoga (captured per rule
  in `cross_references`).

## Second book: an image-only Tamil scan

`knowledge/jyotisha-ganita-1897/` holds a 1897 Tamil panchanga manual — 190 pages, all
scanned images, zero embedded fonts, no text layer. That makes it the opposite of the English
book: recognition is the bottleneck, not structure.

- OCR: 155 prose pages, 28 numeric table pages, 7 sparse, 1 unusable.
- Translated: pages 3–20 (front matter and the introduction that defines tithi, nakshatra,
  yoga, karana, the three kinds of day and year, ayana and ayanamsa).
- Verse pages 5–8 are summarised structurally, not translated: the scan degrades the ligatures
  past the point where a verse translation would be honest.
- `pipeline/translate.py` resumes the remaining 138 prose pages in batches, using
  `glossary.json` so terms stay consistent across the whole book.

## Next milestones

1. Human review of the 18 flagged rules, then set `validated = true`.
2. Second book in a different genre (e.g. a Bhava-focused text) to test that the
   section parser generalises beyond numbered yoga lists.
3. Embeddings for `knowledge_chunks.embedding`, with hybrid rank fusion over
   PostgreSQL FTS + pgvector.
4. Query-time assembly service: profile → chart → matching rules → cited answer,
   with per-tradition comparison.
