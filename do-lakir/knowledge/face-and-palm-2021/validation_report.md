# Claim extraction report

**Face and Palm Reading: How to Read People Using Chinese Physiognomy and Palmistry**
Mari Silva (2021)

Rights: In copyright. The book's own notice forbids use, quotation or paraphrase without consent, so artefacts derived from it must not be published without the rights holder's permission.

## Coverage

| Metric | Value |
| --- | --- |
| Pages | 230 |
| Sections | 255 |
| Claims extracted | 236 |
| Quotes found on the cited page | 236 |
| Quotes that only resolve across a page break | 4 |
| Quotes that could not be found | 0 |
| Claims taken from the book's own labelled blocks | 19 |
| Distinct section headings | 105 |
| Average confidence | 0.762 |

## How claims are anchored

Grouping follows the book's own section headings, not an inferred anatomical feature. Those headings are not all features, so the counts are split out:

| Heading names | Claims |
| --- | --- |
| a feature | 208 |
| an age range (when a marking applies) | 17 |
| a gender (who a marking applies to) | 6 |
| a task or a chapter purpose | 5 |

The last three rows are matched by explicit patterns in `anchor_scope()`, so they are a floor, not an exhaustive judgement: a heading outside those patterns is counted as a feature even if it names something else. A heading that is a question can still organise real claims about the thing it asks about.

Quotes resolving only across a page break: **4**. The citation is the page the sentence starts on. Nothing here was guessed; the sentence was matched against the two pages joined together, and the record says so in `quote_scope`.

| Page | Condition as extracted |
| --- | --- |
| p.49 | a person with the Earth element is not blessed with abundance |
| p.71 | the eyebrows are slightly curved, well-defined, and firm |
| p.157 | someone's palm is dark pink |
| p.195 | A more expansive space with a slightly bent little finger |

Interpretations shorter than three words: **9**. The book often writes the result as a noun phrase, so a short result is not by itself an extraction error.

## Claims per section heading

| Heading | Claims |
| --- | --- |
| Fire Hand | 36 |
| Heart Line | 10 |
| Fate Line | 8 |
| 31 to 40 Years | 7 |
| Headline | 6 |
| Reading the Thumb | 5 |
| Mount of Mars | 5 |
| Forehead | 4 |
| The Shape and Position of the Lips Also Suggest Various Mean | 4 |
| Chin and Jaw | 4 |
| In Men | 4 |
| "Which hand do I read in palm reading?" | 4 |
| Signs on the Nail | 4 |
| Checking Your Health Through the Mounts | 4 |
| Sibling House | 3 |
| Eyebrows | 3 |
| Eyes | 3 |
| 0 to 14 Years | 3 |
| Potential Partners | 3 |
| Prominent Features of the Metal Child | 3 |
| • Fan-Shaped Nails | 3 |
| Nail Quality | 3 |
| Mount of Venus | 3 |
| Lifeline | 3 |
| Marriage Line | 3 |
| Children's House | 2 |
| Parents House | 2 |
| Ti ko | 2 |
| Mouth and Lips | 2 |
| The Shape and Bridge of Your Nose Also Suggests Various Mean | 2 |
