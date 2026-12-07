# Do Lakir knowledge engine — Stage 1

A working implementation of the four-layer architecture, proven end to end on one
complete book: **B. V. Raman, _Three Hundred Important Combinations_ (1947)**.

Book knowledge is extracted, structured and cited. User charts are never mixed in — they
meet the knowledge only at query time. All four layers of the architecture are now built:
ingestion and extraction, the structured knowledge engine, the book library, and the
calculation + personalization layer that joins a computed chart to cited rules.

```
do-lakir/
├── schema/
│   ├── schema.sql           PostgreSQL + pgvector schema (11 knowledge tables + personal schema)
│   └── personal_sqlite.sql  file-backed mirror of `personal` so layer four runs with no server
├── pipeline/
│   ├── common.py            page/section parser, cluster merge, member recovery
│   ├── ingest.py            PDF or transcript → book.json, chapters.json, chunks.jsonl
│   ├── extract_rules.py     sections → structured rule records (regex + optional LLM)
│   ├── llm.py               provider abstraction (DeepSeek or any OpenAI-compatible endpoint)
│   ├── validate.py          citation integrity, coverage, review queue
│   ├── translate.py         bilingual translation runner (provider-driven, resumable)
│   └── load_postgres.py     idempotent loader for the schema
├── search/query.py          hybrid retrieval over rules and passages, citation-first
├── calc/
│   ├── units.py             pākai/kalai/vikalai and nāḻikai/vināṭi arithmetic
│   ├── astro.py             deterministic positions, no third-party libraries
│   ├── chart.py             sidereal chart, whole-sign houses, pañcāṅga, Vimśottarī dasha
│   └── selfcheck.py         14 checks, including the 1897 book's own arithmetic chains
├── personal/
│   ├── store.py             profiles, charts, periods (SQLite mirror of `personal` schema)
│   ├── bind.py              chart facts ⇄ rule conditions, with refusals
│   ├── distribution.py      whole-chart shapes: the Nābhasa yogas and their relatives
│   ├── context.py           query-time join: chart + cited evidence + optional answer
│   ├── cli.py               profile-add / chart / ask / coverage / selfcheck
│   ├── api.py               JSON-in/JSON-out seam for the Go service
│   └── load_postgres.py     SQLite store → `personal` schema, with a runnable --dry-run
├── tests/                   168 unit tests (python3 -m unittest discover -s tests)
├── knowledge/jyotisha-ganita-1897/      Tamil, image-only scan, English translation layer
│   ├── book.json / glossary.json / translation_report.md
│   ├── ta/ocr_transcript.md             190 pages of OCR
│   └── en/                              19 parts, 190 pages, Tamil → English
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

### What the deterministic auditor found, with no model at all

`pipeline/council_feed.py` turns a corpus into claims, and the council's `shape` auditor
checks them mechanically. Run over this book's 435 claims it reports **seven results cut
mid-phrase**, each of which is a real truncation rather than a false alarm:

| Rule | Page | End of the stored result |
| --- | --- | --- |
| `y042` | p.75 | `...skilful and lovely women; and` |
| `y073` | p.113 | `...ul, devoid of riches, and generally disliked by people and` |
| `y075` | p.115 | `...es one occasionally happy, famous and miserly; one born in` |
| `y077` | p.115 | `...Chhatra Yoga produces a happy individual while one born in` |
| `y082` | p.117 | `...ers one poor and unhappy in domestic life; and one born in` |
| `y105#1` | p.139 | `...g, wealthy, famous and afraid of sinful deeds. One born in` |
| `y105#2` | p.139 | `...g, wealthy, famous and afraid of sinful deeds. One born in` |

The same run is why this corpus yields 435 claims from 299 rules rather than 300. **Nineteen
of the 300 rules carry a definition and no result at all** — 114–116 and 248–263 — so the
feed refuses to emit a claim for them and names each one. Nothing in the pipeline invented a
result to fill the gap.

That makes "300/300 yogas covered" a count of headings found, not of complete records. It is
left in place because it is the honest count of *that* number, but it should not be read as
300 finished rules: 19 of them stop at the definition, and 7 more have a result that was
truncated.


## Run it

```bash
python3 pipeline/intake.py        --pdf book.pdf --transcript extracted.md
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

## Layer four: calculation and personalization

Two separate systems that meet for the length of one answer.

**Calculation** (`calc/`) turns a birth record into a chart deterministically: sidereal
positions for the nine grahas, whole-sign houses from the lagna, nakshatra and pada, tithi,
yoga, karana, vāra, sunrise-anchored day, and Vimśottarī mahādaśā and antardaśā. No
third-party packages, no network, no stored state.

**Personalization** (`personal/` + `schema/personal_sqlite.sql`) stores profiles and their
computed charts in a schema of its own, binds the chart against the rule conditions, and
assembles cited evidence at query time. Nothing is written back into the knowledge base.

### Conventions are stated, not assumed

| Choice | Value | Why |
| --- | --- | --- |
| Zodiac | sidereal, Lahiri ayanāṁśa | the corpus is sidereal |
| Houses | whole-sign rāśis from the lagna | the corpus counts houses by rāśi |
| Day | sunrise to sunrise | so the vāra is the weekday of the opening sunrise |
| Dasha | Vimśottarī, 365.25-day year | from the Moon's nakshatra |
| Nodes | mean node, not true node | stated because the difference is degrees |
| Navāṁśa | D9, nine 3°20´ parts per rāśi | the standard start rule: movable from itself, fixed from the ninth, common from the fifth |
| Friendship | natural (naisargika maitrī) | the corpus names friendly/neutral/inimical dispositions but never gives the table |
| Strength | not computed | the corpus defers shadbala and saptavargaja bala to another work (p.18) |

Anything the corpus does not define is flagged in `chart["conventions"]` rather than
presented as the book's own rule: combustion orbs are an outside convention, and the
exaltation signs of Rāhu and Ketu are reported as `not_stated` instead of invented.

Two more outside conventions matter for rule evaluation, and both are stated where they are
used. **Benefic and malefic are not defined anywhere in the corpus**, so the usual
classification is applied and recorded — Jupiter, Venus and Mercury benefic; Sun, Mars,
Saturn and the nodes malefic; the Moon takes its pakṣa's class. A statement about benefics
that arrives without that classification is returned `unknown`, never `false`. **Aspects are
whole-sign only**: the 7th from a rāśi, with no orbs, because the book gives no orbs. And
the nodes are counted as house occupants although the corpus never says whether a yoga
counts them — the answer discloses that rather than quietly choosing.

### The model publishes its own error bar

Mean elements plus dominant periodic terms — about a 19th-century almanac, which is what
these books are:

| Body | σ | 3σ | ≈ birth-time equivalent |
| --- | --- | --- | --- |
| Sun | 1′ | 3′ | about 1.2 hours of birth time |
| Moon | 2′ | 6′ | about 11 minutes |
| planets | 3′ | 9′ | 3–7 hours, depending on the planet's speed |

Anything inside **3σ** of a rāśi, nakshatra or pada boundary is flagged in
`chart.accuracy.warnings` and must not be read as a settled assignment. The last column is
there so the reader can see why: for the outer planets, a birth time recorded to the nearest
hour is not enough to settle which side of a boundary they fall on.

This is not a precision ephemeris and is not sold as one. `calc/selfcheck.py` runs 14 checks
and states what each proves: the JD epoch is definitional, the orbital periods and the
ascendant are physical (the ascendant is re-substituted into the altitude equation it was
solved from), and the last four are **the 1897 book's own arithmetic chains** — the p.176
solar-sphuṭa correction, the p.189 and p.190 nakshatra divisions, and the cast-out — which
this project translated and verified page by page in `en/18` and `en/19`. As an
independent bound, the model's solar daily motion comes out at 57.20′–61.16′ against the
56.9′–61.4′ the Tamil manual prints.

### The binder refuses to over-claim

Rule conditions are evaluated to **true / false / unknown**, and a rule is reported as
`conditions_satisfied` only when every extracted condition is true *and* nothing was
widened *and* no planet named in the quoted definition went untested.

That last guard matters. The book says *"Venus **and Sun** should occupy the 7th, 9th or 5th
house"*; the extractor captured only a house-occupancy condition, so a naive binder would
announce the yoga on Venus alone. The binder compares the quoted definition to what the
conditions actually test and demotes the rule to `conditions_partial` with the reason
attached. On the demo chart that guard alone moved 9 rules from "satisfied" to "partial".

Two recoveries are made, both from the verbatim `evidence` quote rather than guesswork: a
**reference** the structured record dropped ("the 12th from Jupiter" is not "house 12"), and
a **second or third house** the sentence lists but the record captured once.

Measured coverage on one real chart (1990-05-14 14:30, Chennai):

| Verdict | Rules |
| --- | --- |
| `unevaluable` | 120 |
| `conditions_unmet` | 145 |
| `conditions_partial` | 27 |
| `conditions_satisfied` | 8 |

Of 472 extracted conditions the binder **decided 281** and **refused 191**. That number is
published with every answer, because silence about a yoga is not evidence that it is
absent. The eight satisfied rules on this chart are Sunapha, Vasi, Budha-Aditya, Kuta,
Damni, Duryoga, Dehakashta and Ekaputra; each was read back against its own sentence before
being reported.

### Every condition is accounted for

"Unknown" is not an answer, so each refused condition carries a code from a closed
vocabulary, and `coverage` reports the whole corpus:

| Refusal | Count | Why the sentence cannot be decided |
| --- | --- | --- |
| `grammar_gap` | 82 | not a shape the grammar covers; it needs a reading, not a rule |
| `strength_scheme` | 49 | leans on "powerful", "strong", or an amsa strength grade — a different computation |
| `mixed_frame` | 36 | the clause mixes a rāśi condition with a navāṁśa one, so neither chart scopes it |
| `vacuous_relation` | 12 | the two lords it relates are the same planet, so the relation says nothing |
| `divisional_chart` | 9 | stated for a varga other than the navāṁśa (shashtiamsa and the rest) |
| `unmodelled_entity` | 3 | depends on Mandi or Gulika, which the engine does not place |

`decided + refused = 472`, and a test fails if any condition reaches `unknown` without a
code or if the two ever fail to add up. The corpus is no longer "243 conditions and a
silent remainder"; it is 472 conditions, each either decided against the chart or refused
with the reason it could not be.

### The navāṁśa is computed, and it cost decisions to add

The D9 chart is now real: each rāśi divides into nine 3°20´ navāṁśas, counted from the rāśi
itself in a movable sign, the ninth from it in a fixed sign, and the fifth from it in a
common sign, and the lagna runs through the same function. `selfcheck` proves the mapping
is a partition — 108 ninths, every sign receiving exactly nine — which no spot-check
establishes, and the four classical anchors are asserted alongside.

That removed the largest single refusal. But wiring it honestly **lowered** the decided
count from 306 to 285 on this chart, because evaluating D9 sentences exposed four ways the
binder had been over-claiming, and each is now refused:

- a sentence naming a house lord (*"the 6th lord, being a malefic, should occupy the Lagna,
  8th or 10th"*) was being read as a class-occupancy statement about malefics, and passed;
- *"join benefics in a kendra"* tested only the kendra and silently dropped the benefic;
- *"exalted, and aspected by a benefic, and the 9th occupied by a benefic"* had two of its
  three requirements extracted, both testing the same thing, and passed;
- *"Rahu in the 5th house, in a Navamsa other than that of Saturn"* moved a rāśi clause into
  the navāṁśa frame.

The count is lower because it is what survives those four guards. A higher number was
available at any point by not looking.

### The book refuses to define strength, and says where it lives

The 49 `strength_scheme` refusals are not a gap in this engine. The corpus addresses them
directly, on PDF p.18 (printed p.8):

> calculate the six sources of strength and weakness of planets. The majority of readers
> will probably find it difficult to work out the shadbalas so that for purposes of
> interpreting yogas they can rely on the 'approximate' method. This consists in
> ascertaining the Saptavargaja bala which has been fully described in my *Graha and Bhava
> Balas* and which I do not propose to discuss here. … Saptavargaja bala means the strength
> a planet gets by virtue of its disposition in a friendly, neutral or inimical Rāśi, Hora,
> Drekkana, Sapthamsa, Navamsa, Dwadasamsa and Thrimsamsa.

So when a rule says *"the lord of Lagna must be powerful"*, the book has already told the
reader that answering it requires either shadbala or saptavargaja bala, and that both are
defined in a **different book**. That is recorded verbatim in `chart["conventions"]["strength"]`
and quoted back in the `strength_scheme` refusal, with the page. This engine cannot decide
those 49 conditions from this corpus, and importing a scoring table from an un-ingested
work would be exactly the kind of invention the rest of the layer refuses.

Two things in that passage *are* usable, and both are now computed:

- the **seven vargas it names** include the navāṁśa, which is implemented;
- **"a friendly, neutral or inimical Rāśi"** is a disposition this engine can grade. The
  table itself is not in the corpus, so the standard natural friendship (naisargika maitrī)
  is used and labelled an outside convention — including its asymmetry, where the Moon
  counts Mercury a friend while Mercury counts the Moon an enemy. Tidying that away would
  be a quiet error.

One more reading error was found and fixed in the same area: the evidence window sometimes
runs past the rule into the worked example that follows it, and those examples are tables
whose **column headers include the words RASI and NAVAMSA**. Reading a header as a doctrinal
claim refused Kurma and Kamala-class rules for mentioning the navāṁśa when their own sentence
never does. `prose_only()` now cuts the evidence at the first table or `Chart No.` marker, so
y88 and y89 are decided from their sentence — Kamala fails because all seven grahas are not
in the four kendras, and the answer names the four that fall outside.

`dignity_in_sign()` and `relationship()` now grade any sign, so the navāṁśa chart is graded
by the same tables as the rāśi chart, and the D9 frame reports **D9 dignity** rather than
silently reusing the rāśi one. That fix had no effect on the verdict counts, which is itself
the useful part: it means no condition was already being graded the wrong way.

### "Amsa" is two different things, and the book uses both

Chasing the remaining navāṁśa refusals turned up a reading error worth recording. The
corpus writes **Vaisesikamsa, Gopuramsa, Parvatamsa, Simhasanamsa, Neechamsa, Uttamamsa,
Mrudwamsa** — and a regex ending in `amsa` swept all of them into "the navāṁśa". They are not
the D9 cycle at all. They are **amsa strength grades**: a scheme that grades a placement by
how good the varga it falls in is, so that *"the lord of the 2nd should join Vaisesikamsa"*
is a dignity judgement, not a divisional chart.

Treating them as navāṁśa had two costs. It refused 12 conditions that belong to the strength
family, and — once the regex was narrowed — it let 19 conditions be decided in the **rāśi**
chart while their sentence still depended on a grade the engine cannot compute. Both are now
handled: grade names are their own pattern, they are refused as `strength_scheme`, and the
navāṁśa word is matched only when it is actually written.

The same pass tightened frame scoping. A navāṁśa reference now puts a condition in the D9
chart only when the navāṁśa is the sentence's **subject** (`The lord of the Navamsa occupied
by …`), not when it appears in a trailing clause. *"The lords of the 2nd and 10th should be
in conjunction in a kendra, aspected by the lord of the Navamsa"* is a rāśi condition with a
D9 aside; it is now decided in rāśi and the rule is capped, instead of being decided in D9.
And the cap reads the **definition**, not the remarks — commentary mentions the navāṁśa on
many rules that have nothing to do with it, and keying on that wrongly demoted two correct
ones (Sunapha and Damni).

### What made the rest decidable

Two changes, and only one of them is in the binder.

**The evidence quote was too short.** Extraction stored a thirty-character window around
each match, so a sentence arrived as *"The lord of the 11th in the 6th, 8th or 12th will"* —
the predicate was cut off and no grammar could recover it. The window now extends to the
enclosing sentence, which is still verbatim and still carries a page citation. Regenerating
the corpus from the OCR changed 300 definitions in **zero** cases, kept 472 conditions and
left the validation report identical (279 citation checks passed, 2 failed, 18 for review,
confidence 0.788) — only the quotes grew.

**Whole-chart shapes are now a first-class predicate.** The Nābhasa group is not about one
planet in one house; it asks what shape the nine grahas trace — "all the planets in four
contiguous signs", "the seven planets in any three signs", "all exclusively in movable
signs". Those are set relations over computed positions, so `distribution.py` decides them
by subset, equality, cardinality and modality, and names the planets that fall outside.

Grouped sentences needed one more idea. *"Sula, Yuga and Gola ... any three signs, two signs
or single sign"* says **respectively**, so each member gets its own values — recovered from
the records rather than guessed: the rules sharing one definition, ordered by yoga number,
with each name verified to appear in the sentence in that same order. If the names do not
line up, no slot is offered and the condition is refused. *"If the planets occupy the
ascendant and its trines Sringhataka is caused. If they are in other triangular houses, Hala
arises"* is the opposite problem — two opposite conditions in one sentence — so the passage
is cut to the sentence that names this rule.

Three further guards were added after the output, not before it, each because a run showed
the binder announcing something the sentence did not support:

- **"in kendras from each other"** is a relation between two lords, carried by the
  `mutual_relation` condition. It is not "in a kendra", and reading it that way tested each
  lord separately and could satisfy a yoga that requires them to face one another.
- **"all the benefics occupy the kendras"** was tested existentially, so one benefic in a
  quadrant satisfied a sentence that asks for every one of them. It is now a universal
  quantifier, and the answer names the benefics left outside.
- **A compound sentence with one extracted clause** is capped. Srik Yoga and Sarpa Yoga share
  a single sentence — one defined by benefics, one by malefics — so with only one clause
  extracted each was being satisfied by the other's half. The same cap caught *"associated
  with the 6th, 8th or 12th lord **and subjected to malefic aspects**"*, where only the first
  requirement had been extracted.
- **A relation between a lord and itself is vacuous.** With a Virgo lagna the 5th and 6th
  lords are both Saturn, so *"the lord of the 5th joins the lord of the 6th"* held trivially
  and announced two Daridra yogas. That is now refused as `vacuous_relation` rather than
  counted as a satisfied rule.

A `lordship` condition is likewise attributed per clause: in *"the lord of the 9th is in the
10th and the lord of the 10th is in the 5th"* each predicate belongs to its own lord, and a
fragment cut mid-phrase (*"of the 5th is in the 9th"*) belongs to the ordinal it opens with
only when it names no planet. Without that last guard, *"Saturn in the 7th"* would have been
read as evidence about the 7th lord.

### What it refuses

- **Transit questions.** The corpus is a collection of natal combinations and says nothing
  about transits. Transit data is still computed, but the answer says the sources cannot
  address the question instead of reaching for the nearest-looking yoga.
- **Other traditions.** Western, BaZi and numerology are refused with the reason that no
  such book has been ingested. The schema is tradition-scoped, so this is a data gap, not a
  design limit.
- **Benefic/malefic.** Not modelled; a condition saying "benefics" is evaluated as any
  planet, and the answer says so.

### Run it

```bash
python3 -m calc.selfcheck
python3 -m unittest discover -s tests            # 168 tests

python3 personal/cli.py profile-add --ref me --date 1990-05-14 --time 14:30 \
    --tz Asia/Kolkata --lat 13.0827 --lon 80.2707
python3 personal/cli.py chart --ref me --as-of 2026-02-19T00:00:00Z
python3 personal/cli.py coverage --ref me        # how far the binder reached
python3 personal/cli.py ask --ref me "What does the chart indicate about marriage?"
python3 personal/cli.py ask --ref me "what should I focus on this month?" --llm
```

The same surface is reachable as JSON, so a Go service can shell out to it without binding to
any Python ABI. Every operation returns `{"ok": true, ...}` or `{"ok": false, "error": ...}`
and nothing raises across the boundary:

```bash
echo '{"op":"health"}' | python3 personal/api.py
echo '{"op":"chart.compute","ref":"me"}' | python3 personal/api.py
echo '{"op":"periods.now","ref":"me","as_of":"2026-02-19T00:00:00Z"}' | python3 personal/api.py
python3 personal/load_postgres.py --store knowledge/personal.sqlite3 --dry-run
```

Without `--llm` (or without `LLM_API_KEY`) `ask` prints the evidence pack and nothing else:
that is the complete answer the system can stand behind, and inventing the rest is exactly
what this layer exists to avoid. With a provider configured, the prompt carries the chart,
the numbered evidence with citations, and the limitations the answer must state.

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
- **No chart calculation in the knowledge pipeline.** The extraction pipeline never computes
  or stores a chart; that work lives in `calc/` and writes only to the `personal` schema.
- **No cross-book reasoning yet.** `relationships` and `concepts` tables exist and are
  populated only where the book itself cross-references another yoga (captured per rule
  in `cross_references`).

## Uploading a book

Three books were added by hand, each needing a different extractor, and knowing which one
applied was folklore. `pipeline/intake.py` answers it from the file itself:

```bash
python3 pipeline/intake.py --pdf book.pdf                     # do I need OCR at all?
python3 pipeline/intake.py --pdf book.pdf --transcript t.md   # which extractor applies?
```

No PDF library is installed here, so the probe reads the file as bytes and counts object
markers, inflating compressed object streams first. That inflation is not optional: book
1's font objects live inside them, so the raw scan alone reports one font for a 350-page
text book.

| What the probe reports | Why it matters |
| --- | --- |
| font objects | zero means the pages are pictures, so OCR comes before anything else |
| ToUnicode maps | a hint about whether text extraction will yield real characters |
| image objects against page objects | one image per page is a scan *with* a text layer, not a scan |
| declared pages against page objects | a file that disagrees with itself is reported, not silently resolved |
| `/Encrypt` | nothing downstream can read an encrypted file |

Routing uses two densities measured on the books in this repository rather than picked by
hand, because label density separates the labelled book from the prose book by a factor
of 24 and verb density separates it from the rest by a factor of 11:

| Book | Record labels /1k words | Interpretive verbs /1k words | Route |
| --- | --- | --- | --- |
| 300 Important Combinations | 2.36 | 0.91 | `labelled-records` |
| 1897 Tamil manual | 0.00 | 0.00 | `translation` |
| Face and Palm Reading | 0.07 | 9.86 | `prose-claims` |

The routes are a closed vocabulary, and each states whether it can actually run here:

| Route | Meaning | Runs unattended? |
| --- | --- | --- |
| `awaiting-text` | no text layer, or a text layer with no transcript yet | no — produce a transcript first |
| `translation` | under 30% of letters are Latin | no — `translate.py` is per-book |
| `labelled-records` | the book tags every record | no — `extract_rules.py` keys on the 300-yoga shape |
| `prose-claims` | the book states claims in prose | **yes** — `pipeline/claim_extract.py` via `run_claims.sh` |
| `chunks-only` | Latin prose with neither signal | no — page chunks are all that can be made |

Saying so is the point. Only one of the five routes generalises today. Reporting the other
four as if they did would be the same error as a coverage figure that counts a refusal as
a decision.

So uploading a book is two steps, and the second only runs for one of the routes:

```bash
python3 pipeline/intake.py --pdf book.pdf --transcript t.md   # what kind of book is this?
./run_claims.sh t.md profiles/book.json                       # when the route says prose-claims
```

`intake.py` writes nothing to `knowledge/`; it never creates a half-filled corpus for a
book whose route cannot be served.

## Second book: an image-only Tamil scan

`knowledge/jyotisha-ganita-1897/` holds a 1897 Tamil panchanga manual — 190 pages, all
scanned images, zero embedded fonts, no text layer. That makes it the opposite of the English
book: recognition is the bottleneck, not structure.

- OCR: 155 prose pages, 28 numeric table pages, 7 sparse, 1 unusable.
- Translated: **all 190 pages**, in nineteen files under `en/`. Pages 5–8 are carried as
  structural summaries only; the scan degrades the ligatures past the point where a verse
  translation would be honest. The book itself is truncated — p.190 stops mid-sentence.
- Verse pages 5–8 are summarised structurally, not translated: the scan degrades the ligatures
  past the point where a verse translation would be honest.
- `pipeline/translate.py` remains the batching runner; `glossary.json` keeps terms consistent.
- Every table was regenerated from the OCR and re-diffed cell by cell; the book's own
  arithmetic was reproduced or explicitly flagged, and all fourteen translator errors found
  along the way are recorded in `translation_report.md` rather than quietly patched.

## Third book: a prose manual, where the unit of knowledge is the sentence

`profiles/face-and-palm-2021.json` describes a 232-page digital-text PDF on Chinese
physiognomy and palmistry: 230 pages carry text, 65 images were pulled out, no OCR was
needed. Book 1 was digital text with rigid field labels and book 2 was a pure image scan,
so recognition is no longer the interesting axis. This book's difficulty is that it has
no fields at all.

Book 1 states every rule inside a numbered yoga record with `Definition` / `Results` /
`Remarks` labels, and `common.split_sections` is built for exactly that. This book states
a claim as one ordinary sentence and moves on. So `pipeline/claim_extract.py` reads
sentences rather than sections: it finds the interpretive verb, separates what is
conditioned from what is asserted, keeps the whole sentence as the citation, and refuses
to invent a structure the book does not have.

### Every rule in that grammar is a defect it used to have

The first version extracted 209 claims and most of them were fine. The rest were wrong in
ways that are worth keeping as regressions, because each one silently produced a claim the
book never made:

| What the naive split produced | Cause | What the grammar does now |
| --- | --- | --- |
| condition `the mark they will`, result `keep for life` | a pronoun inside a relative clause was read as the main verb | a pronoun only opens a pivot at a clause boundary |
| condition `the mark that`, result `the rest of the sentence` | the verb belonged to a relative clause | a bare verb preceded by `which`/`that`/`who` is refused |
| condition `Family:** If the colour is pale, ...` | a bullet's bold label was treated as prose | labels are stripped before splitting |
| condition `Lastly, if the chin is wide` | the lead-in before `if` survived | the condition starts at `if`, `when` or `where` |
| condition `unlike other shapes` | a comparison frame read as a condition | comparison heads are refused |
| result `... will find it hard to.` | the sentence was cut inside a subordinate clause | a dangling result is refused, not kept |
| 341 sentences containing an interpretive verb but no pronoun were never split | the grammar assumed a pronoun subject | a bare verb is a pivot as well |

The examples in that table are invented to show the shape of each defect; the corpus is
where this book's own sentences are recorded, because they are the book's to publish. That
last row is the recall half: this kind of book states a claim as often with no pronoun at
all (`<feature> represents <consequence>`) as it does in an `if ... then` sentence. Adding
the bare verb, then guarding it against relative clauses, moved the corpus from 209 to 236
claims without reintroducing the false positives above.

### Citations are checked, and say how they were checked

A claim that crosses a page break has no 60-character window on either page. The first
version reported 5 such claims as unverifiable and fell back to the section's first page
— which filed a sentence printed on p.195 under p.189, i.e. it invented a citation. The
locator now widens and narrows: it tries the full prefix, then shorter prefixes, then the
two adjacent pages joined, and it records which of those worked.

- 232 claims: the prefix matched inside a single page.
- 4 claims: it matched only across the page break. The citation is the page the sentence
  starts on, and `quote_scope` says `page break`.
- 0 claims: not found. There is nothing left in this corpus whose citation is a guess.

### Coverage, and what it does not cover

| Metric | Value |
| --- | --- |
| Pages with text | 230 |
| Sections detected | 255 |
| Claims extracted | 236 |
| Claims whose quote resolves on the cited page | 236 |
| Claims taken from the book's own labelled blocks | 19 |
| Distinct section headings | 105 |
| Average confidence | 0.762 |

Four limits, stated rather than averaged away:

1. **The anchor is the book's heading, not an anatomical feature.** 208 claims sit under a
   heading that names a feature. 17 sit under an age range (`31 to 40 Years`), 6 under a
   gender scope (`In Men`), 5 under a task heading (`Practical Approach`). Those are
   attributes of a claim, not the thing being read. `anchor_scope()` splits them out, but
   it is a set of explicit patterns, so it is a floor: a heading outside those patterns
   is counted as a feature even if it names something else.
2. **One condition per claim.** A sentence carrying two independent claims yields one
   record, and the second claim is folded into the first's result. Nothing merges across
   sentences, but nothing splits within one either.
3. **No exceptions are extracted: 0 of 236.** Unlike book 1, whose `Remarks` routinely
   qualify a result, this book rarely states an exception in the same sentence. Emitting
   an empty `exceptions` field is honest; inventing one would not be.
4. **Confidence is provenance, not calibration.** Only two values occur: 0.9 when the
   claim came from one of the book's own labelled blocks and verified, 0.75 when it came
   from running prose and verified. It records where a claim came from. It is not a
   probability that the claim is correct.

### Rights

This book is **© 2021 and in copyright**, and its own notice forbids reproduction,
distribution, use, quotation and paraphrase without the rights holder's consent.

The extracted claims are committed on the repository owner's statement that that
permission has been obtained. That statement is recorded in
`profiles/face-and-palm-2021.json` as `rights_basis`; this repository cannot verify it
independently, so it says so rather than implying a clearance it did not check.

Two things are still not committed:

- `knowledge/face-and-palm-2021/chunks.jsonl`, which is the book's page text in full. A
  copy of the whole work is a different act from a record of 236 extracted claims, so it
  stays local and regenerates with `run_claims.sh`.
- Nothing outside this directory.

```bash
./run_claims.sh <transcript.md> profiles/face-and-palm-2021.json
```

Book 2 is a 1897 imprint and out of copyright. Book 1 is a 1947 Motilal Banarsidass
edition and **its rights status has not been verified here**; its corpus is already
committed under `knowledge/three-hundred-important-combinations/`, so anyone reusing this
repository should settle that question for book 1 too rather than read its presence as a
clearance.

## The council: several auditors, and one that checks them

A single pass finds only what it was built to look for, so `council/` runs independent
auditors over the same claim records as a Mistral Workflow, then makes the disagreement
explicit.

| Auditor | Uses a model? | Looks for |
| --- | --- | --- |
| `shape` | no | empty results, results that end on a function word, a condition copied from the whole sentence, a page that cannot exist |
| `meaning` | yes | an extraction that does not say what its quoted sentence says |
| `contradiction` | yes | two claims about one feature that cannot both hold |
| `adjudicate` | yes | strikes a finding that misreads the claim or repeats another |

Three things are deliberate:

1. **The mechanical auditor uses no model.** Whether a result field is empty is a fact
   about the data; asking a model to establish a fact invites it to be creative about one.
2. **The adjudicator can overrule.** Over-eager auditors are the failure mode, so struck
   findings are returned in `struck` with the reason, never discarded silently.
3. **A finding the adjudicator never rules on is kept**, and counted in
   `adjudicator_omissions`. An omission is not a dismissal.

It reads its claims from the request and touches nothing else — no corpus path, no
database — so the same code runs locally and in a deployment. Claims are capped at 200 per
run; the adjudication stage is capped at 60 findings, and anything past the cap is returned
as unadjudicated with a note rather than dropped.

```bash
cd council
bash tools/uv.sh sync --all-packages
bash tools/uv.sh run --all-packages pytest apps/worker/tests -q
bunx nx run worker:semgrep
```

The unit tests stub the model at the plugin boundary, so they exercise orchestration
without a network call. The first real model call is a deployed execution.

### Running it across every book

`pipeline/audit_all.py` runs whatever applies to each book in `knowledge/`. The books are
not the same kind of artefact, so "audit them all" cannot mean one check everywhere:

| Book | Kind | What runs |
| --- | --- | --- |
| `three-hundred-important-combinations` | claims | feed 435 claims into the council's deterministic auditor |
| `face-and-palm-2021` | claims | feed 236 claims into the same auditor |
| `jyotisha-ganita-1897` | translation | page coverage and disclosure checks; it has no claims to audit |

The shape rules are not re-implemented for the runner. It calls
`council/tools/shape_audit.py`, which imports the same activity the workflow uses, because
two copies of the same rules would drift and the report would depend on which one ran.

Latest run: **671 claims audited, 8 findings**, plus the translation checks.

| Book | Result |
| --- | --- |
| 300 combinations | 435 claims, 7 findings — every one a result cut mid-phrase |
| Face and Palm | 236 claims, 1 finding — a result that is a bare word |
| 1897 Tamil manual | 190 source pages, 188 named by a heading, last page carried, 0 `[unclear]`, 3 `uncertain` mentions |

The two unnamed pages are 1 and 2, which carry `[LOGO]` and a page number: the report says
they carry no prose rather than listing them as a gap.

**One check was measured and then withheld.** Whether every number on a source page survives
into that page's translation sounds like the right invariant for a translation, and it is
not usable here: after normalising thousands separators and Tamil digits it still flagged 49
of 178 aligned pages, and p.96 was an exact match once `1,844,919` and `1844919` were compared
as the same number. The residual flags are table restructuring, not altered values, so the
number is reported and no verdict is attached.

## The knowledge router: what each passage should become

A book is not one thing. One chapter can state a formula, explain what a placement means and
tell the reader to go and look at five charts. Routing the book to a single destination
throws two of those away, so `pipeline/route_content.py` classifies **passages**, never books,
and every unit keeps its source passage as the parent record.

| Content type | Destination |
| --- | --- |
| calculation, prediction rule | `algorithm` |
| interpretation, correspondence, classification | `ai_knowledge` |
| practice, procedure | `practice` |
| reference | `reference_only` |
| example | `training_data` |
| media | `asset_library` |
| evidence | `source_database` |

Two rules override any signal:

1. **Nothing is published.** Every unit leaves with `validation_status: "pending"`, or
   `needs_review` when the record is demonstrably incomplete. The router proposes; it does
   not approve.
2. **An algorithm component is `needs_specification`, never ready.** A formula printed in a
   book is not executable code. It needs declared inputs, operations, outputs, assumptions
   and test cases first.

Run over all three books: **714 units, 345 of them hybrid, 1 record skipped.**

| Book | Units | Where they go |
| --- | --- | --- |
| 300 combinations | 299 | algorithm 281, reference_only 18, ai_knowledge 14 |
| Face and Palm | 236 | algorithm 236, ai_knowledge 216, practice 5 |
| 1897 Tamil manual | 179 | asset_library 94, practice 91, algorithm 87, training_data 40 |

The classifier is deterministic and calls no model, so no claim is made that these labels
are what a model would say. Confidence is capped at 0.8 for exactly that reason.

### Two defects this caught while being built

- **112 of the 300 yoga rules were routed to `reference_only`,** which would have quietly
  kept them out of the knowledge base. The cause was counting only conditions the parser had
  *typed*, treating a condition captured as a whole statement as if there were none. A stated
  condition is still a condition.
- **Yoga 259 produced a unit with an empty parent passage.** It has no definition, no
  condition and no result, so there is nothing to route. The router now skips it and names
  it rather than emitting a record with no evidence.

That leaves 714 units from 715 passages, and 18 records flagged `needs_review` — the same
incomplete rules the deterministic auditor found, reached here by classification instead of
auditing.

## Next milestones

1. Human review of the 18 flagged rules, then set `validated = true`.
2. ~~Second book in a different genre to test that the section parser generalises.~~
   **Done twice** — a 1897 Tamil scan (recognition-bound) and a 2021 prose manual
   (sentence-bound, see above). A Bhava-focused text is still outstanding.
3. Embeddings for `knowledge_chunks.embedding`, with hybrid rank fusion over
   PostgreSQL FTS + pgvector.
4. ~~A front door for new books: probe, route, and say which extractor applies.~~
   **Built** — `pipeline/intake.py`. Only the prose route generalises so far.
5. Stage 2 of the rollout: run intake over a batch and track pages extracted, OCR
   failures, duplicate passages, rules extracted, rules validated, missing citations,
   conflicting interpretations, and cost per book.
6. ~~Query-time assembly service: profile → chart → matching rules → cited answer.~~
   **Built** — see "Layer four" above. Per-tradition comparison is still outstanding,
   because only one tradition has been ingested.
