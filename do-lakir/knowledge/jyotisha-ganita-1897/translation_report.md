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
| Chapter II §19 (viṁśati) and Chapter III §1–4: the sixty saṁvatsara names, ayana, the six ṛtus, four kinds of day | 73–83 | Translated in full; §19 formula body corrupt, see below |
| Chapter III §5–6: the *kali-śuddha-dina* by six independent methods, the year-multiples table | 84–88 | Translated in full; every figure checked |
| Chapter III §7: the parivṛtti tables, 23rd and 24th cycles (Kali 4,908–5,027) | 89–94 | Translated in full; 120 of 120 rows arithmetically exact |
| Chapter III §7 end: 25th and 26th cycles (Kali 5,028–5,089) | 95–97 | Translated in full; 8 cells restored, each isolated and bracketed by correct neighbours |
| Chapter III §8: the solar month, month lengths, the *vākkiya* mnemonics, weekday offsets | 97–101 | Translated in full; vākkiya syllable strings flagged unreliable |
| Chapter III §8 end: the year and the months in sixteen named siddhāntas | 102–105 | Translated in full; p.104 table does not reconcile and is flagged |
| Chapter III §9–11: lunar months and the adhika/nija rule, English months and the leap rule, Muhammadan months | 106–110 | Translated in full; Julian leap rule does not hold for AD 1900 |
| Chapter IV §1–2: the weekday rule and its four-calendar table, the 248 vākkiyas and the candra-turuvam chain | 110–115 | Translated; all mnemonic words corrupt and left undecoded |
| Chapter IV §4–5: the *candra-turuvam* worked examples, the day-figure lookup table, the *jāpitā* year table | 116–125 | Translated in full; three worked examples arithmetically exact, two table cells do not reproduce, year table's absolutes unreconciled — see below |
| Chapter IV §5 end and §6: the rest of the *jāpitā* table (Kali 5,002–5,089), the three notes that decode the `*` `†` `‡` marks, and the *keta-vākkiya* table rows 1–142 | 126–135 | Translated in full; 137 of 142 keta steps exact, five cells isolated and left as printed; the marks are now explained |
| Chapter IV §6 end: *keta-vākkiya* rows 143–248, completing the table | 136–139 | Translated in full; 213 of 247 steps exact, 27 of the 34 failures are one lost column-digit on p.138 |
| Chapter IV §7–9: the *candra-turuvam* by a second method with a fully worked example, the “easy way” lookup table, and a jāpitā table for the 24th *parivṛtti* | 140–145 | Translated in full; the §7 example is exact at every step; §9's jāpitā column differs from §5's by exactly 55 |
| Chapter IV §10: the *nakṣatra-vikalādi-vākkiya* table, 248 rows | 146–155 | Translated in full; 202 of 247 steps exact, one column-group unreadable on 221 of 248 rows, six ordinals restored by sequence. Row 248 prints the 248-day turuvam and so settles the §8/§7 conflict |
| Chapter IV §11, opening: the *candra-turuvam* by a third way | 155 | Translated; the section breaks off after one sentence |
| Chapter IV §11 end and §12: the third way's example, and a fourth way with an example of its own | 156–160 | Translated in full; §12's example is exact at all five steps, §11's steps 2–4 are not reproducible from the print |
| Chapter IV §13–14: a fifth way with its example, and the beginning of the jīyā procedure with the 24-entry table | 161–165 | Translated; §13's division chain is exact, §14's vocabulary is undefined in the book and is left unglossed |
| Chapter IV §14 end and §15–16: generating a vākkiya, correcting a wrong one, and the true *candra-turuvam* with three worked examples | 166–171 | Translated; all three §16 examples exact against their printed totals, §15 exact, §14's last subtraction 2 kalai short |
| Chapter IV §17: the pañcāṅga solar sphuṭa, the *pūpāti-vākkiya* table and the sun's daily-motion table | 171–175 | Translated; both tables transcribed in full (37 entries each) |

Output files:

- `en/01-front-matter.md` — pages 1–8
- `en/02-introduction-panchanga-elements.md` — pages 9–20: tithi, nakshatra, yoga, karana, the
  three kinds of day, the three kinds of year, ayana and ayanamsa, year-fruits
- `en/03-introduction-end-and-contents.md` — pages 21–32
- `en/04-contents-end-and-chapter-1.md` — pages 33–45
- `en/05-abda-ganita-creation-epoch.md` — pages 46–56
- `en/06-yuga-and-era-conversions.md` — pages 57–66
- `en/07-parsi-hijri-and-jupiter-cycle.md` — pages 67–72
- `en/08-vimsati-and-chapter-3-samvatsara.md` — pages 73–83: the *viṁśati*, the sixty
  saṁvatsara names with both computation methods, ayana and its traditional starting
  nakshatras, the six ṛtus including the book's own mapping of them to English seasons, and
  the four kinds of day — solar, Muhammadan, European and lunar
- `en/09-kali-suddha-dina-six-methods.md` — pages 84–94: six methods for the *kali-śuddha-dina*
  with their worked example, the 10,000-year multiples table, and the 23rd and 24th *parivṛtti*
  tables with running day-counts for Kali 4,908–5,027, machine-readable
- `en/10-parivritti-end-and-chapter-3-months.md` — pages 95–105: the 25th and 26th *parivṛtti*
  cycles (Kali 5,028–5,089), the solar month and its lengths, the *vākkiya* mnemonics, and the
  comparative table of sixteen siddhāntas
- `en/11-chapter-3-months-end-and-chapter-4-weekday-vakkiyas.md` — pages 106–115: lunar, English
  and Muhammadan months, the weekday rule from the kali day, the four-calendar weekday table,
  and the 248 *vākkiya* chain for the Moon's position
- `en/12-candra-turuvam-worked-examples-and-tables.md` — pages 116–125: three fully worked
  *candra-turuvam* examples with their arithmetic shown, the 38-entry day-figure lookup table,
  and the first 94 rows of the *jāpitā* table (Kali 4,908–5,001), all machine-readable
- `en/13-japita-table-end-notes-and-keta-vakkiyas.md` — pages 126–135: the remaining 88 rows of the
  *jāpitā* table (Kali 5,002–5,089), the three printed notes that define the `*`, `†` and `‡`
  margin marks, and the first 142 rows of the 248 *keta-vākkiya* table with its running arc and
  per-row *gati*
- `en/14-candra-turuvam-second-and-easy-methods-and-japita.md` — pages 136–145: the *keta* rows
  143–248 that complete that table, §7's second method for the *candra-turuvam* with its worked
  example verified step by step, §8's 36-entry lookup table, and §9's jāpitā table for Kali
  4,968–5,028
- `en/15-nakshatra-vikaladi-vakkiya-table.md` — pages 146–155: §10's full 248-row table with its
  cumulative turuvam, increment and *hārakam* columns, and the opening sentence of §11
- `en/16-turuvam-third-fourth-fifth-ways-and-japita.md` — pages 156–165: §11's example and eight
  notes, §12's fourth way and its exact worked example, §13's fifth way, and §14's opening with the
  24-entry jīyā table
- `en/17-vakkiya-generation-and-solar-sphuta.md` — pages 166–175: §14's vākkiya example, §15's
  correction rule, §16's true *candra-turuvam* with three worked examples verified against their
  totals, and §17's opening with the two solar tables
- `en/18-nakshatra-computation-and-bala-dvaya.md` — pages 176–185: §17's examples 2, 3 and 4 all
  verified exact (10இ 16° 50′ 7″, 5இ 18° 50′ 0″, 5இ 13° 19′ 15″) plus example 1's first nine
  days, the opening of §18 on the nakshatra computation with its six numbered items, the
  27-nakshatra table, the fifteen sages, the *balattuvaya* rection, and the *māniyāti* and
  rāśi/nakshatra tables
- `en/19-closing-tables-and-truncation.md` — pages 186–190: the pada table, the 27-nakshatra
  nāḻikai table and its two totals, §18's only complete worked example (Viśākam 12 nā 21 vi, then
  Anuṣṭam 13 nā 25 vi), the *nittiya-māniyāti* rule, and the point at which the book stops

Coverage, restated on a basis that can be checked page by page: **190 of 190 pages carried**
(pp.1–190). Of those, **185 are fully translated**; pp.5–8 are carried as structural summaries only
(the Navagraha stotra verses are unrecoverable at this scan resolution) and p.4 is unusable.
**No pages remain.** The complete contents are
translated, so the structure of all eleven chapters is readable in English even where the body is
not.

> **The book does not end; the scan ends.** p.190 stops mid-sentence, mid-item, mid-chapter, at the
> first syllable of மார்கழி in the clause that would say what to do with the six night-month
> *saṅkramaṇas*. So the translation is complete *for this scan* and incomplete *for the book*: the
> contents list names matter that is not present in the file. This is recorded in `book.json`
> (`truncation.truncated: true`, `last_page: 190`, `ends_mid_sentence: true`) so no downstream step
> treats §18 as finished.

> **The last ten pages are the end of the book, not a reference section.** An earlier version of
> this line called pp.181–190 "references". They are body text — §18 continues through them to
> the last page — and this PDF has no reference pages at all. `book.json` has been corrected
> (`structure.body` is now 21–190, `structure.references` is empty) and a `truncation` block added,
> because **the scan ends mid-sentence on p.190** in the middle of the month-comparison rule.

> **Why this line changed.** Earlier versions said "x of 155 prose pages". That denominator came
> from a page-classification pass whose per-page breakdown was **not persisted** — `book.json` keeps
> only the totals (155 prose / 28 table / 7 sparse / 1 unusable), never the list. Batches 09 and 10
> therefore counted whole page ranges as prose when in fact part of each range (the parivṛtti tables)
> had been classified as table. The percentages were too high as a result. The count above uses the
> page range actually carried at this batch, which anyone can verify against the files.

## What is not translated yet, and why

- **No pages remain.** pp.186–190 are done. Nothing is left to translate at the current scan
  quality, and nothing further can be: the source stops at p.190.
- **Four pages are summaries, not translations.** pp.5–8, the Navagraha stotra, verses 1–10. Old
  verse Tamil whose ligatures the scan destroys; a verse translation from this image would be
  invention. This needs a 400 dpi re-scan of the paper original before it can be attempted.
- **28 table pages** should not be translated wholesale. Their value is the numbers, which OCR
  already captures. What they need is header translation and a machine-readable transcription
  (columns for Kaliyugadi, samvatsara, weekday, tithi, nakshatra, etc.), not prose.
- **The *jāpitā* table** (pp.122–129, Kali 4,908–5,089) is now transcribed **complete**: 182
  contiguous rows, no duplicates, Śaka = Kali − 3,179 on every row. Its absolute arcs, however,
  **cannot** be derived from anything the book supplies — not from the §2 chain (which gives 42 for
  Kali 4,908 where the table prints 61, with no constant offset), and not from the §6 *keta* table
  either (0 matches of 107 comparable rows). The book never states which day Cittirai 1 is counted
  from. So the table is reproduced as printed: its internal arithmetic is certified where it can be,
  and the origin of the absolute values is not claimed at all.
- **§19, the *viṁśati* formula** (pdf p.74) is half legible. The constants (21, 291, 1885,
  12, 30, 60) and the three 20-year divisions are clear, but the clause describing what
  happens to the carried year, and the two mnemonic words attached to 291 and 1885, are not.
  The method is described in translation without an arithmetic reconstruction, because a
  reconstruction would be the translator's arithmetic presented as the book's.
- **The verse on pdf p.83** is unrecoverable. Six lines of OCR output survive as Tamil-shaped
  noise; a handful of words (*cakkaram*, *puvic cūḻtal*, *pakal iravāku*) hint at a
  cosmological sense, which is exactly enough to tempt a fabricated verse. Left untranslated.

## Discrepancies in the book itself, reproduced and flagged

These are not OCR failures. They are what the 1897 press set, and they are kept in the
translation with a note rather than silently corrected:

| Page | What is printed | Why it is flagged |
| --- | --- | --- |
| p.46 | square-root radicand and root do not agree | arithmetic |
| p.53 | two conflicting figures for the same day count | arithmetic |
| p.73 | Jupiter's 8th yuga printed **Vāsutēvaṉ** | usual name is Vāsiṣṭha |
| p.75 | saṁvatsara 11 printed **Cakavara** | usual name is Īśvara |
| p.77 | numerator printed **1445** | 1804 − 349 = 1455, and only 1455 gives the stated remainder 15 |
| p.89 | year-multiples row for 90 and 100 years | the values do not follow from the stated year length; see the file |
| p.81 | English seasons mapped to only four of the six ṛtus | Varṣa and Śiśira unaccounted for |
| p.120 | day-figure **4,94,880** printed as (1, 2, 6, 10) | rebuilt from the book's own base units (248, 3,031, 12,372) it is (1, 2, 6, **40**). No worked example exercises this cell, so it is left exactly as printed with a note rather than corrected |
| p.121 | day-figure **6,062** printed as (10, 15, **5**, 2) | 6,062 = 2 × 3,031, and the base 3,031 is (11, 7, 31, 1), so the cell is (10, 15, **2**, 2). Confirmed by the p.121 example, which only sums to the printed (4, 21, 29, 43) with kalai = 2; with 5 it would give (4, 21, 32, 43). This is the one cell corrected in the translation, and the correction is marked in place |
| pp.89–97 vs pp.122–129 | the same 182 saṃvatsara names are printed twice and disagree on **28 rows** | most are single-letter scan variants (காளயுக்தி / காளயுத்தி, ருத்தோத்தகாரி / ருத்ரோத்தகாரி), but some change the name: Kali 4,949 லைக / கீலக, 5,025 ரத்தாகதி / ரத்தாகுரி, 5,053 நந்தன / சந்தன, 5,070 சௌமிய / ஸவும்பிய, 5,076 ராக்ஷஸ / இராசுஷல, 5,087 அக்ஷய / அகழய. Both printings are reproduced; neither is corrected |
| p.129 | keta row 70, measure printed (6, 23, **30**) | rows 70 and 71 print `gati` 859 and 855, and those two values sum to exactly what the printed arcs require only if this cell is **36**. One digit explains both failures; whether the press set 30 or the scan lost a stroke cannot be told from this image |
| p.130 | keta row 104, `gati` printed **88** | the printed arc requires **788**; neighbouring `gati` are 803 and 773. The leading figure is missing |
| p.130 | keta row 108, `gati` printed **736** | the printed arc requires **734**. The arcs of rows 107–109 are each consistent with their own neighbours, so the fault is the printed `gati`, not the arc |
| p.131 | keta row 131, `gati` printed **817** | the printed arc requires **797**; rows 130 and 132 both agree with their printed arcs |
| p.130 | the *keta* table columns are headed **குறு** and **கூ.** | neither is defined anywhere in the book. Arithmetically the first behaves as a rāśi (30 pākai, 12 to a revolution) and the second as kalai (60 to a pākai). These readings are inferred from the arithmetic, not taken from the book, and are marked as inferred in `en/13` |
| p.134 | the *gati* column loses its final digit on **27 consecutive rows** (197–223) | one production or scan fault, not 27 setting errors: the printed figure is in every case the derived step with its last digit cut off — 744 prints as `74`, 850 as `85`, 725 as `72`. Reproduced as printed, with the derived steps tabulated |
| p.132 | keta row 157, `gati` printed **870** | neighbours require **820**; rows 156 and 158 each agree with their own printed arcs |
| p.135 | keta row 226, `gati` printed **773** | neighbours require **763**; only this row's `gati` departs from its arc |
| p.136 | the 248-day turuvam is stated as **(0, 27, 43, 29)** | the §8 lookup table's own base row prints **(0, 27, 43, 2)**, and **neither** regenerates the table's twelve multiples of 248. No rounding rule is given that would explain the drift, so the column is reproduced and left uncertified |
| pp.117–121 vs p.136 | the 3,031-day turuvam is **(11, 7, 31, 1)** in the §4–5 examples and **(11, 7, 31, 10)** in §7's text and again in the §8 table | the two readings cannot both be intended. The §8 table decides for (11,7,31,10) — all four of its multiples of 3,031 reproduce with it and four fail with the other — but §4–5's examples equally require (11,7,31,1). Recorded as the book's conflict, not resolved |
| pp.122–129 vs pp.138–141 | the same **katavākkiya / jāpitā** value is printed twice per year, and the two printings differ by **exactly 55** on alternate runs of four years (Kali 4,972–4,975, 4,980–4,983, 4,989–4,992, and so on) | 31 of 61 rows identical, 20 differ by 55 and 10 by 56 — the same number seen across the 249 modulus. 55 is exactly what “skip the 56th vākkiya and resume at the 1st” implies (56 − 1), so the two tables differ by the very adjustment the notes describe. The book never states this |
| p.145 | the ordinal column of the §10 table prints `5, 6, 7, 8, 9, 0` for rows **75–80** | every leading digit was lost on six consecutive rows. Restored to 75–80, which the sequence forces — the page opens at 74 and resumes at 81 — and nothing else does |
| pp.142–151 | one column-group of the §10 table prints as `…` on **221 of its 248 rows** | the scan does not resolve it. Preserved as a visible gap rather than filled in; the 27 rows that do print it (p.151) still do not agree with the increment their own cumulative column implies |
| pp.142–151 | the printed increment contradicts the cumulative column on 27 rows | they arrive in **neighbouring pairs with identical deltas** (114/115, 144/145, 148/149, 208/209), and the deltas are round multiples — 1,800, 36,000, 72,000, 1,224,000 vikalē. That is one misread digit in a single row's cumulative figure breaking the step into and out of it, not 27 independent errors |
| p.156 | note 3 says the 3,031 days lie within **110** *jāmaṇḍalas*; note 4 says a *jāmaṇḍala* is **248** days | 110 × 248 = 27,280, not 3,031. The two notes cannot both hold, and the book gives no third figure to arbitrate |
| p.165 | note 4 says the *jīyā-maṇḍala* “completes 9” in 248 days | 248 ÷ 9 ≈ 27.6 days per *maṇḍala*, against the 248-day *jāmaṇḍala* of p.152. Again incompatible, and again unflagged in the book |
| p.158 | §11's example, steps 2–4 | the multipliers print as bare `08` and `02` with no unit, and no arrangement of the three groups reconciles them by addition or subtraction. Reproduced as printed; no reconstruction is offered |
| p.160 | §12 step 4 prints **1°** 24′ 37″ 42″ | must be **11°**; only 11 reaches the stated final answer (6,24,20,42). Leading digit lost |
| p.160 | note 1 declares the third and fourth ways “one and the same” | both compute Kali 4,985 Cittirai 1, and §11 gets (6,24,19) where §12 gets (6,24,20,42) — 1 kalai 42 vikalē apart. The declaration is contradicted by the book's own two examples |
| p.164 | the *சந்திரலிபா 24* table carries kalai values for entries 13–24 | the scan's cell boundary cuts them off: only 12 of the 24 values survive. Twelve names and serials are legible, their twelve figures are not |
| pp.161–165 | §14's technical vocabulary — *iruṇa-tanam*, *tanam*, *pujākōṭi*, *jīyā*, *candra-jīya-kriyā*, *anvākkiya*, *keti* — is never defined | the operations are described only by the names of other undefined operations. Left unglossed rather than guessed |
| p.166 | §14's vākkiya example ends **4 rāśi 7° 56′** | the chain as printed gives **(4,7,58)** — 2 kalai short. Six of its seven steps are exact, including the *pujākōṭi* result, so the slip is confined to the final subtraction |
| pp.158, 168, 136 | the 3,031-day turuvam is printed as **(11,7,31,1)**, **(11,7,31,22)** and **(11,7,31,10)** in three different sections | three variants in one book. Each is exact inside the worked examples that use it, which is the only reason these can be recorded as variants rather than as errors |
| p.173 | table A, entries 29 and 37 are both named **வாதாடி** and both carry kalai **322** | either the table repeats an entry or its sequence closes on itself. The book does not say which |
| p.174 | the sun's daily motion is printed identically for entries 9, 10 and 11 (57:0) and again for 24 and 25 (61:12) | the solar motion should not hold constant across three consecutive days. Press or scan cannot be distinguished from this image |
| p.181 | entry **11** of the 27-nakshatra table gives its Tamil name as **பூசம்**, the same word as entry 8 | the transliteration column on the same row reads பூர்வபற்குணி (Pūrva-phalgunī), whose Tamil name is பூரம். The row cannot name Puṣya twice out of 27. Reproduced as printed |
| p.185 | the 12-rāśi table states **2¼** nakshatras per rāśi on every row, but the fractions inside five rows do not sum to 2¼ | rows 2, 6, 7 and 10 sum to 1¾; row 11 sums to 1½. Across the table the printed fractions total **24¼, not 27**. This is a row contradicting its own stated total, not a cross-page disagreement. The correct fractions are determinate (13⅓° per nakshatra) and are given in `en/18` as a separate reconstruction, while the printed cells stand |
| pp.181 vs 185 | four nakshatra names are spelled differently two pages apart: ரோஹிணி/ரோகணி, முலம்/மூலம், திருவோணம்/திருவேணம், மிருகசீர்ஷம்/மிருகசீர்வம் | each table is internally consistent, so normalising them would erase which spelling a given table expects. Both spellings are kept |
| p.176 vs p.171–172 | the rule says to multiply by the *antirāṭai* between the **elapsed** vākkiya and the **next**; example 1 multiplies by **14**, the first vākkiya's own value, where the *antirāṭai* between entries 1 and 2 (14 and 32) is **18** | 18 produces 84″, not the printed 65″, and 14 reproduces the printed 654′ 44″ and 65″ exactly. Either the first entry is a special case the rule omits, or “elapsed vākkiya” means something else on day 1. Unresolved |
| pp.179–185 | the *balattuvaya* rection and the whole of §18's vocabulary — *kālānala-balam*, *tēva-balam*, *iruṇa-vikalai*, *taṹa-vikalai*, *kuṇa-rākam*, *iruṇam*, *jeṹa-kalaskāram*, *māniyāti*, *candira-keti*, *kandira-mati-maka-keti* — is never defined | the operations are given only as manipulations of other undefined terms, and the two inputs (*kālānala-balam*, *tēva-balam*) are never derived anywhere in pp.1–185. Left transliterated rather than guessed |
| p.184 | the twelve *māniyāti* values (15, 10, 7, 8, 11, 17, 21, 28, 30, 29, 26, 21) form no series that the surrounding pages explain | not an error, a gap: nothing in pp.176–185 consumes these numbers, and the worked nakshatra examples that would are on pp.188–190. No construction is claimed |
| p.184 vs p.190 | the book gives two different twelve-month series: *māniyāti* 15, 10, 7, 8, 11, 17, 21, 28, 30, 29, 26, 21, and the *nittiya-māniyāti* multipliers 12, 10, 6, 2, 6, 12, 8, 15, 4, 2, 6, 10 | only Vaikāci's 10 is common to both, and no arithmetic relates the two series. They serve different quantities, and the page that would have stated the relation is the one the scan cuts off |
| p.188 | two superior-figure marks, சித்திரைமீ¹ and பங்குனிமீ², are printed with **no notes anywhere on p.188 or p.189** | either the notes fell at the foot of a cut page or the press dropped them. Marked missing; not reconstructed |
| p.188 | the nakshatra-nāḻikai is given as **1598** and the maṇḍala-pramāṇa-nāḻikai as **1642**, with no relation stated | the p.187 table sums to 1,598 exactly, so the first total is certified; the second differs by **44** and nothing on any page explains where those 44 come from. Recorded, not reconciled |
| p.188 | every nakshatra is assigned **6½ nāḻikai** as *vaṟṟanai* and **4½ nāḻikai** as *kai* | 27 × 6½ = 175½ and 27 × 4½ = 121½, neither of which appears anywhere in the table or in either total. What *vaṟṟanai* and *kai* are is not stated |
| p.189 | item 4's vināṭi step: 30,121 × 60 ÷ *hāraka* is printed as **39 vināṭi** | the divisor the page names, 47,377, gives **38.15 → 38**. The next day's 46,447 gives 38.91, which reaches 39 only by rounding — and the book truncates elsewhere. The one step in §18's worked example that does not reproduce. The printed 39 is what the following cast-out needs (60 nā − 47 nā 39 vi = 12 nā 21 vi), so the slip is confined to the division |
| p.189 | the items are numbered **1, 3, 4, 5, 6** with no 2 | not a loss: item 2 was the *māniyāti* derivation, numbered on p.188. The press carried the numbering across the page-break and then restarted at 1 for the sub-result |
| p.186 | all four column headers print the same word, **பொதுவானிய** ("generic") | a placeholder, not a header. The column meanings are recovered from the arithmetic (all nine rows are exact multiples of 3° 20′) and that reading is inferred, not read off the page. The running head also differs from the rest of the book and a stray **3** sits above the heading |
| p.186 | the heading says **21**, and nothing on the page yields 21 of anything | the table's nine rows stop at one rāśi. The word preceding it, *ōppanta-pācu*, appears nowhere else in pp.1–190. Unresolved, marked `[?]` |
| p.190 | the book **stops mid-sentence** on the last page, at the first syllable of மார்கழி | the sentence, the item, §18 and the chapter are all unfinished, and the contents list refers to matter that is not in the file. This is a truncated scan, not a translation gap |

## Corrections to earlier passes of this translation

Each of these was a mistake in an earlier pass of this translation, not a defect in the book. They
are corrected in place, with the correction left visible rather than quietly patched:

| Where | What was wrong | How it was settled |
| --- | --- | --- |
| `en/07`, p.67 | rendered **கி. பி.** as "Kollam (K. P.)" | it is the Tamil abbreviation for *AD* (கிறிஸ்து பிற்பட்ட); Śaka 1804 + 78 = AD 1882 |
| `en/08`, p.77 vs p.78 | claimed the two sections contradict each other on remainder 15 | the parivṛtti table on p.93 gives Kali 4,983 = Cittirabāṉu, so both sections say the same thing from opposite sides |
| `en/08`, p.83 note | attributed the book's year of 365.258681 d to the Sūrya-siddhānta | p.102–103 identifies it as the first **Ārya-paṭaya**; the Sūrya-siddhānta row is a different value |
| coverage figures, batches 09–10 | counted whole page ranges as "prose pages", giving 57% and 64% | the page-class list was never persisted, so the denominator could not be checked; restated as 110 of 190 pages carried |
| `en/12` and this report | stated that the `*`, `†` and `‡` marks were unexplained | pp.129–130 define all three in printing: each says to skip the 56th vākkiya and resume at the 1st, differing only in whether that falls in this *parivṛtti*, the next, or the third. `en/13` translates them and the claim is withdrawn |
| `en/12` | called the *jāpitā* table a "year table" of 94 rows | the table is 182 rows (Kali 4,908–5,089); `en/12` had translated only the 94 rows printed on pp.122–125. `en/13` completes it |
| `en/12` | derived the 3,031-day turuvam as (11, 7, 31, 1) and could find no 248-day base that worked | p.136 states 3,031 → (11, 7, 31, 10) and 248 → (0, 27, 43, 29) outright, and the §8 table reproduces completely on the first. `en/12`'s reading is kept because the pp.117–121 examples really do need it; the conflict is the book's and is now recorded as such |
| `en/14` | described the book's conflicting turuvam constants as a single conflict that “cannot both be intended”, and said `en/12`'s (11,7,31,1) was superseded | **revised, not withdrawn**: §12 (pp.158–160) works with exactly `en/12`'s values — 3,031 → (11,7,31,1) and 248 → (0,27,44,6) — and its worked example is exact at all five steps. So the book runs **two constant families**, each exact inside its own section: §7 and §10 use (11,7,31,10)/(0,27,43,29), while §4–5 and §12 use (11,7,31,1)/(0,27,44,6). `en/12` was not wrong; it was right for the sections it translated |
| `en/14` | recorded the 248-day turuvam as “uncertified”, with §7 and the §8 table in open conflict | §10's own last row prints **(0,27,43,29)**, digit for digit the §7 value. Two printings now agree against one, so the constant is settled in §7's favour and §8's base row `(0,27,43,2)` is the outlier. §8's arithmetic still fails on its own terms — even with the corrected base only 6 of its 12 multiples of 248 reproduce |
| this pass, caught before commit | recorded p.162's 12,96,000 ÷ 47,034 time remainder as wrong, giving 6 nāḻikai 58 vināṭi against the book's 33 nāḻikai 16 vināṭi 19 taṟparai | the book is **exact to the last taṟparai**. My working had used 25,082 as the remainder where 1,296,000 − 27 × 47,034 = **26,082**, and then converted the wrong number. Stated in `en/17` as an exact step, with the error recorded here |
| this pass | `book.json` recorded `structure.references: [181, 190]`, and this report repeated it: "20 pages remaining, of which pp.181–190 are references" | **pp.181–190 are body text.** They carry the 27-nakshatra table, the sage list, the *balattuvaya* rection, the *māniyāti* table, and a fully worked nakshatra example. The book has no reference pages. `structure.body` is now 21–190 and `structure.references` is empty; the mistake survived eleven batches because nobody translated past p.180 until now |
| this pass | `en/17` headed p.172's rule as part of "PDF p.171 — §17 begins" and quoted only the shorter p.171 wording | p.172 restates the same item at greater length and adds two operative clauses that `en/17` omits: the **night case** (add the *saṅkramaṇa* remainder instead of casting it out) and the **closing subtraction** that turns *pūpāti-balam* into the solar sphuṭa. Both are required by every example in `en/18`. The missing text is supplied at the top of `en/18`; `en/17` should be read as incomplete there, not wrong |
| this pass | `en/17`'s page headings skip pp.169 and 172, which looks like two missing pages | both pages are translated — p.169 inside the p.168 section, p.172 inside the p.171 section — the headings only failed to name them. Content is complete for 166–175; the labelling was defective and is noted so the next reader does not go looking |
| this pass | `en/18`'s p.185 table labels its first column **"No."** and its last **"Stated total"** | neither is what the page prints. The first header survives only as the fragment **சு க தெ**, which I did not decode; the last reads சங்க யை. Both labels are the translator's reading of the column's function, and `en/18` did not say so. Disclosed here; the figures are unaffected |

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
