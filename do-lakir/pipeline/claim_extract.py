"""Generic claim extraction for prose books that state feature -> interpretation rules.

Book 1 in this repository is a specialist: its rules live in numbered yoga records with
Definition / Results / Remarks fields, and `common.split_sections` is tuned to that. A
prose manual has no such fields. It states a claim as one ordinary sentence, in the shape

    <a state of a feature>, it means that <a consequence>

or, just as often, with no pronoun at all:

    <a state of a feature> represents <a consequence>

so this module reads those, keeps the sentence verbatim as the citation, and refuses to
invent structure the book does not have. The examples in this module and in its tests are
invented: they exercise the grammar without reproducing the sentences it was written for.

Every record keeps: the feature it is about, the condition it states, the interpretation,
the page, the section, and the quote. A record whose quote cannot be found on the page it
claims is marked, not silently kept.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import Page, load_pages, normalise  # noqa: E402

HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$", re.M)
PAGE_MARKER = re.compile(r"^--- Page (\d+) ---$", re.M)

LABEL_LINE = re.compile(
    r"^\s*(?:Location|What\s+it\s+represents|What\s+it\s+suggests|What\s+it\s+indicates)"
    r"\s*:?\s*", re.I | re.M)

LABEL = re.compile(
    r"^\s*(?:\*\*)?(Location|What it represents|What it suggests|What it indicates)"
    r"(?:\*\*)?\s*:?\s*", re.I | re.M)

CLAUSE_START = r"(?:^|(?<=[,;:\u2014])|(?<=[.!?]\s))"

PIVOT = re.compile(
    CLAUSE_START + r"\s*(?:"
    r"(?:it|this|that|they|these|those)\s+(?:(?:could|may|might|can|would|will)\s+)?"
    r"(?:means|indicates|suggests|denotes|signifies|shows|reveals|represents|"
    r"points\s+to|stands\s+for|tells\s+you)\b\s*(?:that\s+)?"
    r"|(?:they|he|she|these|those)\s+(?:have|has|are|is|will|tend|tends|possess|possesses|"
    r"enjoy|enjoys|like|likes)\b"
    r"|the\s+(?:individual|person|native|owner)\s+(?:will|is|has|tends|may|can|might)\b"
    r"|(?:someone|somebody)\s+(?:is|has|will|may)\b"
    r")",
    re.IGNORECASE)

BARE_PIVOT = re.compile(
    r"\b(?:represents?|indicates?|denotes?|signifies?|reveals?|suggests?|means?|"
    r"points?\s+to|stands?\s+for)\b", re.IGNORECASE)

GUARDED_BEFORE = re.compile(
    r"\b(?:which|that|who|whose|where|it|this|he|she|they|we|you|could|may|might|can|"
    r"would|will|to|not|also)\s*$", re.IGNORECASE)

COMPARISON_HEAD = re.compile(
    r"^(?:but\s+)?(?:unlike|like|similar\s+to|compared\s+to|as\s+with|as\s+opposed\s+to)\b",
    re.IGNORECASE)

BAD_TAIL_START = re.compile(
    r"^(?:be|been|being|have|has|had|do|does|did|am|is|are|was|were|will|would|can|could|"
    r"may|might|must|scared|going|also|just|only)\b", re.IGNORECASE)

DANGLING_TAIL = re.compile(
    r"\b(?:with|for|of|to|and|but|that|which|who|from|into|in|on|at|by|as|or|the|a|an|"
    r"his|her|their|its|your|our)\s*[.!,;:]*$", re.IGNORECASE)

LEADING_LABEL = re.compile(r"^[\-\u2013\u2014\u2022\s]*\*\*[^*]{2,48}:\*\*\s*")
MAX_HEAD_CHARS = 200

AFFIRMATIVE = re.compile(
    r"\b(?:indicates|denotes|suggests|signifies|represents|reveals|points\s+to|"
    r"is\s+a\s+sign\s+of|stands\s+for)\b", re.IGNORECASE)

IMAGE_MARK = re.compile(r"\[Extracted image:[^\]]*\]")

FEATURE_TERMS = (
    "face", "nose", "eye", "eyes", "ear", "ears", "forehead", "chin", "cheek", "cheeks",
    "jaw", "lip", "lips", "mouth", "eyebrow", "eyebrows", "hair", "skin", "head", "neck",
    "palm", "line", "lines", "finger", "fingers", "thumb", "nail", "nails", "hand", "hands",
    "mount", "mounts", "wrist", "fate", "heart", "head", "life", "sun", "mercury", "venus",
    "mars", "jupiter", "saturn", "moon", "apollo",
)
FEATURE_RE = re.compile(r"\b(?:" + "|".join(FEATURE_TERMS) + r")\b", re.IGNORECASE)

CONNECTIVE = re.compile(
    r"^(?:while|lastly|since|as\s+such|in\s+fact|in\s+parallel|however|moreover|"
    r"on\s+the\s+other\s+hand|in\s+short|therefore|thus|also|instead|similarly|"
    r"even\s+so|above\s+all|but|and|so|yet|then|additionally|furthermore|conversely|"
    r"overall|hence|that\s+said|in\s+addition|for\s+example|for\s+instance|of\s+course|"
    r"as\s+a\s+result|due\s+to\s+this|by\s+contrast|in\s+conclusion|in\s+essence|"
    r"needless\s+to\s+say|generally|usually|often|sometimes|because|although|though)\b",
    re.IGNORECASE)

SENTENCE_SPLIT = re.compile(
    r"(?<=[.!?])\s+(?=[A-Z*\u201c(\-\u2013\u2014])|(?<=;)\s+")

AGE_RANGE_HEADING = re.compile(r"^\d+\s*(?:to|-|\u2013)\s*\d+\s+Years?$|^\d+(?:st|nd|rd|th)\s+Year$",
                                re.IGNORECASE)
GENDER_HEADING = re.compile(r"^in\s+(?:men|women)$", re.IGNORECASE)
DISCOURSE_HEADING = re.compile(
    r"^(?:practical\s+approach|potential\s+partners|advantages\s+of|benefits\s+of|"
    r"other\s+benefits\s+of|late\s+marriage\s+implications)", re.IGNORECASE)


def anchor_scope(heading: str) -> str:
    """What kind of thing the book's own section heading names.

    Grouping claims by the book's heading is only useful when the heading names a
    feature. These three shapes do not: an age range says when a forehead marking
    applies, a gender says who it applies to, and a discourse heading says why the
    chapter exists. They are counted rather than silently treated as features.
    """
    if AGE_RANGE_HEADING.match(heading):
        return "age range"
    if GENDER_HEADING.match(heading):
        return "gender"
    if DISCOURSE_HEADING.match(heading):
        return "discourse"
    return "feature"


BOILERPLATE = re.compile(
    r"^(?:chapter|part|conclusion|introduction|references|table of contents|"
    r"your free gift|disclaimer|legal notice|copyright)", re.IGNORECASE)


def sentences(text: str) -> list[str]:
    flat = re.sub(r"\s+", " ", text or "")
    return [part.strip() for part in SENTENCE_SPLIT.split(flat) if part.strip()]


def clean_heading(raw: str) -> str:
    text = re.sub(r"\*+", "", raw or "").strip()
    text = re.sub(r"^\d+\.\s*", "", text)
    return text.strip(" .:-")


def page_sections(pages: list[Page]) -> list[dict]:
    """Every markdown heading with the pages it spans."""
    sections: list[dict] = []
    current: dict | None = None
    for page in pages:
        for line in page.raw.splitlines():
            match = HEADING.match(line.strip())
            if match:
                title = clean_heading(match.group(2))
                if not title or BOILERPLATE.match(title):
                    continue
                current = {"title": title, "level": len(match.group(1)),
                           "start_page": page.pdf_page, "end_page": page.pdf_page,
                           "lines": []}
                sections.append(current)
            elif current is not None:
                current["lines"].append(line)
                current["end_page"] = page.pdf_page
    for section in sections:
        section["text"] = "\n".join(section["lines"]).strip()
    return sections


def labelled_blocks(text: str) -> dict[str, str]:
    """Pull 'Location:', 'What it represents:', 'What it suggests:' out of a section."""
    found: dict[str, str] = {}
    matches = list(LABEL.finditer(text or ""))
    for index, match in enumerate(matches):
        key = match.group(1).lower().replace("what it ", "")
        end = matches[index + 1].start() if index + 1 < len(matches) else len(text)
        found[key] = text[match.end():end].strip()
    return found


TRAILING_PIVOT = re.compile(
    r"(?:[,\s]+(?:and|that|which|it|this|they|he|she)?)?[,\s]*"
    r"(?:often|also|usually|generally|sometimes|still|then|further)?[,\s]*"
    r"(?:indicates?|means?|suggests?|denotes?|signifies?|represents?|shows?|reveals?|"
    r"points?\s+to|stands?\s+for)\s*(?:that)?\s*$",
    re.IGNORECASE)
LEADING_JUNK = re.compile(r"^[\-\u2013\u2014\u00b7*\u2022>\s]+")


def clean_fragment(text: str) -> str:
    """Tidy one extracted fragment without altering its wording."""
    body = re.sub(r"\s+", " ", text or "").strip()
    body = LEADING_LABEL.sub("", body)
    body = LEADING_JUNK.sub("", body)
    body = TRAILING_PIVOT.sub("", body)
    body = re.sub(r"[,\s]+(?:also|too|then|again|even|only|just|thus|very)\s*$", "", body,
                  flags=re.IGNORECASE)
    body = re.sub(r"[,\s]+(?:and|or|but|so|yet)\s*$", "", body, flags=re.IGNORECASE)
    body = re.sub(r"^(?:if|when|where)\s+", "", body, flags=re.IGNORECASE)
    return body.strip(" ,;:-\u2014")


def strip_connective(text: str) -> str:
    body = (text or "").strip(" ,;:")
    for _ in range(3):
        match = CONNECTIVE.match(body)
        if not match:
            break
        body = body[match.end():].strip(" ,;:")
    return body


def is_feature_condition(condition: str, sentence: str) -> bool:
    """True only when the quote states a *state of a feature*, not a discourse aside.

    The first pass accepted anything before a verb, which produced rules like
    "Lastly -> also great planners". A condition has to name a feature (face, line, palm,
    finger ...) or open with if/when; a bare connective is a sentence fragment, not a rule.
    """
    body = (condition or "").strip()
    if len(body.split()) < 2:
        return False
    if re.match(r"^(?:they|it|he|she|this|these|those|there|such|that)\b", body,
                re.IGNORECASE):
        return False
    if body.lower().startswith(("if ", "when ")):
        return True
    if re.match(r"^(?:people|a\s+person|someone|those|individuals|persons)\s+with\b",
                body, re.IGNORECASE):
        return True
    return bool(FEATURE_RE.search(body))


def pivot_for(sentence: str) -> tuple[int, int] | None:
    """Earliest usable place to cut the sentence into condition and interpretation.

    A pronoun branch only counts at the start of a clause. Without that guard the grammar
    reads a relative clause as the main clause and cuts "the mark they will | keep for
    life" out of a sentence whose subject is elsewhere. The bare-verb branch recovers the
    shape with no pronoun to anchor on, "<a state of a feature> represents <a
    consequence>", which is half of what a book like this writes.
    """
    cuts: list[tuple[int, int, bool]] = []
    for match in PIVOT.finditer(sentence):
        cuts.append((match.start(), match.end(), False))
    for match in BARE_PIVOT.finditer(sentence):
        cuts.append((match.start(), match.end(), True))
    for start, end, is_bare in sorted(cuts):
        if is_bare and GUARDED_BEFORE.search(sentence[:start]):
            return None
        return start, end
    return None


def split_condition(sentence: str) -> tuple[str | None, str | None]:
    """(condition, interpretation) for one sentence, or (None, None)."""
    body = sentence.strip().rstrip()
    lowered = body.lower()
    has_if = lowered.startswith(("if ", "when ", "where ")) or " if " in lowered
    cut = pivot_for(body)
    if cut is None:
        return None, None
    head = body[:cut[0]].strip(" ,;:")
    tail = clean_fragment(re.sub(r"^\s*that\s+", "", body[cut[1]:], flags=re.IGNORECASE))
    if not tail or len(tail) < 8:
        return None, None
    if BAD_TAIL_START.match(tail) or DANGLING_TAIL.search(tail):
        return None, None
    if has_if:
        start = re.search(r"\b(?:if|when|where)\b", head, re.IGNORECASE)
        if start is None:
            return None, None
        condition = clean_fragment(head[start.end():])
    else:
        condition = clean_fragment(strip_connective(head))
    if not condition or len(condition) > MAX_HEAD_CHARS:
        return None, None
    if COMPARISON_HEAD.match(condition):
        return None, None
    return condition, tail


PROBE_LENGTHS = (60, 40, 30, 24)


def flatten(pages: list[Page]) -> dict[int, str]:
    return {page.pdf_page: re.sub(r"\s+", " ", page.raw) for page in pages}


def locate(sentence: str, section: dict,
           flat: dict[int, str]) -> tuple[int | None, int, str]:
    """The page the sentence is printed on, and how many characters were needed.

    A claim that crosses a page break has no 60-character window on either page, so a
    full-length probe reports it as unverifiable and the citation falls back to the
    section's first page, which is wrong by however many pages the section spans. Trying
    the adjacent pages joined recovers the page the claim starts on, and the probe length
    is kept so a citation checked on 24 characters is not mistaken for one checked on 60.
    """
    text = re.sub(r"\s+", " ", sentence or "").strip()
    for length in PROBE_LENGTHS:
        probe = text[:length]
        if len(probe) < 16:
            break
        for number in range(section["start_page"], section["end_page"] + 1):
            if probe in flat.get(number, ""):
                return number, length, "single page"
        for number in range(section["start_page"], section["end_page"] + 1):
            window = flat.get(number, "") + " " + flat.get(number + 1, "")
            if probe in window:
                return number, length, "page break"
        if length == PROBE_LENGTHS[0]:
            for number in sorted(flat):
                if probe in flat[number]:
                    return number, length, "outside the section"
    return None, 0, "not found"


def looks_like_claim(sentence: str) -> bool:
    body = sentence.strip()
    if len(body) < 25 or len(body) > 600:
        return False
    if not (body.lower().startswith(("if ", "when ")) or AFFIRMATIVE.search(body)
            or PIVOT.search(body)):
        return False
    return True


def build(transcript: Path, profile: dict) -> dict:
    raw = normalise(transcript.read_text(encoding="utf-8"))
    raw = IMAGE_MARK.sub(" ", raw)
    pages = load_pages(raw)
    sections = page_sections(pages)

    flat = flatten(pages)
    rules: list[dict] = []
    seen: set[str] = set()

    for section in sections:
        blocks = labelled_blocks(section["text"])
        domain = blocks.get("represents") or blocks.get("indicates") or ""
        location = blocks.get("location") or ""
        suggests = blocks.get("suggests") or ""

        candidates: list[tuple[str, str]] = []
        for sentence in sentences(suggests):
            candidates.append((sentence, "stated"))
        for sentence in sentences(LABEL_LINE.sub("", section["text"])):
            if sentence in suggests:
                continue
            if looks_like_claim(sentence):
                candidates.append((sentence, "prose"))

        for sentence, origin in candidates:
            condition, interpretation = split_condition(sentence)
            if not condition or not interpretation:
                continue
            if len(interpretation) < 8:
                continue
            if "Extracted image" in condition or "Extracted image" in interpretation:
                continue
            if not is_feature_condition(condition, sentence):
                continue
            key = f"{section['title']}|{condition[:80]}|{interpretation[:80]}".lower()
            if key in seen:
                continue
            seen.add(key)

            found, probe_chars, scope = locate(sentence, section, flat)
            verified = found is not None
            page_no = found or section["start_page"]

            rules.append({
                "rule_id": f"{profile['book_id']}-{len(rules) + 1:04d}",
                "rule_no": len(rules) + 1,
                "name": f"{section['title']}: {condition[:70]}",
                "tradition": profile["tradition"],
                "category": [word for word in re.findall(r"[a-z]+", domain.lower())
                             if len(word) > 4][:4],
                "subjects": [section["title"]] + ([location] if location else []),
                "conditions": [{
                    "kind": "feature_state",
                    "feature": section["title"],
                    "feature_source": "book section heading",
                    "feature_scope": anchor_scope(section["title"]),
                    "location": location or None,
                    "detail": condition,
                    "quote": sentence,
                    "verified": verified,
                    "quote_probe_chars": probe_chars,
                    "quote_scope": scope,
                }],
                "interpretation": {"result_text": interpretation, "results": []},
                "domain": domain or None,
                "exceptions": None,
                "remarks": "",
                "origin": origin,
                "source": {
                    "title": profile["title"],
                    "pdf_page": page_no,
                    "section_title": section["title"],
                    "citation": f"{profile['short_title']} - PDF p.{page_no}",
                    "quote": sentence,
                },
                "extraction": {
                    "method": "pattern/feature-state",
                    "confidence": 0.9 if (origin == "stated" and verified) else
                                  0.75 if verified else 0.5,
                },
            })

    chapters = []
    for index, section in enumerate(sections):
        chapters.append({
            "chapter_id": f"{index + 1:03d}",
            "title": section["title"],
            "level": section["level"],
            "start_page": section["start_page"],
            "end_page": section["end_page"],
        })

    chunks = []
    for page in pages:
        body = page.raw.strip()
        if not body:
            continue
        chunks.append({
            "page": page.pdf_page,
            "citation": f"{profile['short_title']} - PDF p.{page.pdf_page}",
            "text": body,
            "chars": len(body),
            "sha256": hashlib.sha256(body.encode("utf-8")).hexdigest(),
        })

    return {"profile": profile, "rules": rules, "chapters": chapters, "chunks": chunks,
            "pages": len(pages), "sections": len(sections),
            "source_sha256": hashlib.sha256(raw.encode("utf-8")).hexdigest()}


def coverage(result: dict) -> dict:
    rules = result["rules"]
    verified = sum(1 for rule in rules if rule["conditions"][0]["verified"])
    stated = sum(1 for rule in rules if rule["origin"] == "stated")
    with_domain = sum(1 for rule in rules if rule["domain"])
    pages_with_rules = {rule["source"]["pdf_page"] for rule in rules}
    return {
        "pages": result["pages"],
        "sections": result["sections"],
        "rules": len(rules),
        "rules_quote_verified": verified,
        "rules_from_structured_blocks": stated,
        "rules_with_a_domain": with_domain,
        "pages_referenced": len(pages_with_rules),
        "distinct_sections": len({rule["subjects"][0] for rule in rules}),
        "claims_by_anchor_scope": {
            scope: sum(1 for rule in rules if rule["conditions"][0]["feature_scope"] == scope)
            for scope in ("feature", "age range", "gender", "discourse")
        },
        "quotes_found_across_a_page_break": sum(
            1 for rule in rules if rule["conditions"][0]["quote_scope"] == "page break"),
        "average_confidence": round(
            sum(rule["extraction"]["confidence"] for rule in rules) / len(rules), 3
        ) if rules else 0.0,
    }


def render_report(result: dict, summary: dict) -> str:
    rules = result["rules"]
    unverified = [rule for rule in rules if not rule["conditions"][0]["verified"]]
    crossers = [rule for rule in rules if rule["conditions"][0]["quote_scope"] == "page break"]
    thin = [rule for rule in rules if len(rule["interpretation"]["result_text"].split()) < 3]
    scopes = summary["claims_by_anchor_scope"]
    headings: dict[str, int] = {}
    for rule in rules:
        headings[rule["subjects"][0]] = headings.get(rule["subjects"][0], 0) + 1

    lines = [
        "# Claim extraction report",
        "",
        f"**{result['profile']['title']}**",
        f"{result['profile'].get('author', '')} ({result['profile'].get('year', '')})",
        "",
        f"Rights: {result['profile'].get('rights', 'not stated')}",
        "",
        "## Coverage",
        "",
        "| Metric | Value |",
        "| --- | --- |",
        f"| Pages | {summary['pages']} |",
        f"| Sections | {summary['sections']} |",
        f"| Claims extracted | {summary['rules']} |",
        f"| Quotes found on the cited page | {summary['rules_quote_verified']} |",
        f"| Quotes that only resolve across a page break | "
        f"{summary['quotes_found_across_a_page_break']} |",
        f"| Quotes that could not be found | {len(unverified)} |",
        f"| Claims taken from the book's own labelled blocks | "
        f"{summary['rules_from_structured_blocks']} |",
        f"| Distinct section headings | {summary['distinct_sections']} |",
        f"| Average confidence | {summary['average_confidence']} |",
        "",
        "## How claims are anchored",
        "",
        "Grouping follows the book's own section headings, not an inferred anatomical "
        "feature. Those headings are not all features, so the counts are split out:",
        "",
        "| Heading names | Claims |",
        "| --- | --- |",
        f"| a feature | {scopes['feature']} |",
        f"| an age range (when a marking applies) | {scopes['age range']} |",
        f"| a gender (who a marking applies to) | {scopes['gender']} |",
        f"| a task or a chapter purpose | {scopes['discourse']} |",
        "",
        "The last three rows are matched by explicit patterns in `anchor_scope()`, so they "
        "are a floor, not an exhaustive judgement: a heading outside those patterns is "
        "counted as a feature even if it names something else. A heading that is a "
        "question can still organise real claims about the thing it asks about.",
        "",
    ]

    if crossers:
        lines += [
            f"Quotes resolving only across a page break: **{len(crossers)}**. The "
            "citation is the page the sentence starts on. Nothing here was guessed; the "
            "sentence was matched against the two pages joined together, and the record "
            "says so in `quote_scope`.",
            "",
            "| Page | Condition as extracted |",
            "| --- | --- |",
        ]
        for rule in crossers:
            detail = rule["conditions"][0]["detail"].replace("|", "\\|")
            lines.append(f"| p.{rule['source']['pdf_page']} | {detail[:90]} |")
        lines.append("")

    if unverified:
        lines += [
            f"Quotes that could not be found at all: **{len(unverified)}**. These are "
            "kept and marked, not dropped. The citation is the section's first page, "
            "which is a fallback and may be wrong.",
            "",
            "| Page | Scope | Condition as extracted |",
            "| --- | --- | --- |",
        ]
        for rule in unverified:
            detail = rule["conditions"][0]["detail"].replace("|", "\\|")
            lines.append(f"| p.{rule['source']['pdf_page']} | "
                         f"{rule['conditions'][0]['quote_scope']} | {detail[:80]} |")
        lines.append("")

    if thin:
        lines += [
            f"Interpretations shorter than three words: **{len(thin)}**. The book often "
            "writes the result as a noun phrase, so a short result is not by itself an "
            "extraction error.",
            "",
        ]

    lines += ["## Claims per section heading", "", "| Heading | Claims |", "| --- | --- |"]
    for name, count in sorted(headings.items(), key=lambda pair: -pair[1])[:30]:
        lines.append(f"| {name[:60]} | {count} |")
    lines.append("")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcript", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--profile", type=Path, required=True)
    args = parser.parse_args()

    profile = json.loads(args.profile.read_text(encoding="utf-8"))
    result = build(args.transcript, profile)
    args.out.mkdir(parents=True, exist_ok=True)

    (args.out / "book.json").write_text(json.dumps({
        **profile,
        "pages": result["pages"],
        "sections": result["sections"],
        "source_sha256": result["source_sha256"],
    }, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    (args.out / "chapters.json").write_text(
        json.dumps(result["chapters"], indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    with (args.out / "chunks.jsonl").open("w", encoding="utf-8") as handle:
        for chunk in result["chunks"]:
            handle.write(json.dumps(chunk, ensure_ascii=False) + "\n")

    (args.out / "rules.json").write_text(
        json.dumps({"rules": result["rules"]}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8")

    summary = coverage(result)
    unverified = [rule for rule in result["rules"] if not rule["conditions"][0]["verified"]]
    (args.out / "stats.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    (args.out / "validation_report.md").write_text(render_report(result, summary),
                                                   encoding="utf-8")

    print(f"pages            {summary['pages']}")
    print(f"sections         {summary['sections']}")
    print(f"rules            {summary['rules']}")
    print(f"quote verified   {summary['rules_quote_verified']}")
    print(f"from blocks      {summary['rules_from_structured_blocks']}")
    print(f"distinct sections{summary['distinct_sections']:>3}")
    print(f"unverifiable     {len(unverified):>4}")
    print(f"avg confidence   {summary['average_confidence']}")
    print(f"out              {args.out}")


if __name__ == "__main__":
    main()
