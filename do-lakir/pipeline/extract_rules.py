"""Stage 2 extraction: sections in, structured rule records out.

Deterministic regex extraction runs by default so the pipeline works offline and
every field is traceable. Pass --llm to route the same sections through a
provider (DeepSeek or any OpenAI-compatible endpoint) and merge its output over
the heuristic record; a failed provider call falls back per section.

Usage:
    python3 pipeline/extract_rules.py --knowledge knowledge/<book> [--llm]
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    BOOK_AUTHOR,
    BOOK_ID,
    BOOK_TITLE,
    BOOK_TRADITION,
    Section,
    dump_json,
    load_pages,
    merge_clusters,
    normalise,
    recover_missing_members,
    sha256,
    split_sections,
    split_sentences,
)
from llm import extract_with_provider  # noqa: E402

PLANETS = ["Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu"]
PLANET_ALIASES = {"Kethu": "Ketu", "Rahu": "Rahu", "Moon": "Moon", "Sun": "Sun"}
SIGNS = ["Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo", "Libra",
         "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces"]
ORDINALS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
    "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12,
}

HOUSE_PATTERN = r"(\d{1,2})(?:st|nd|rd|th)?"
PLANET_PATTERN = r"(?:the\s+)?(Sun|Moon|Mars|Mercury|Jupiter|Venus|Saturn|Rahu|Kethu|Ketu)"
LABEL_PATTERN = re.compile(r"\*([A-Z][A-Za-z' ]{2,40})\*\s*[\u2014\u2013-]{1,2}\s*")
MARKER_PATTERN = re.compile(
    r"\(\s*(\d{1,3})\s*\)|[\u2014\u2013]{1,2}\s*(\d{1,3})(?=[.;,)\s]|$)|[\u2014\u2013]{1,2}\s*(\d{1,3})\.(?=\s|$)"
)
CHART_PATTERN = re.compile(r"Chart No\.?\s*(\d{1,3})", re.I)

CATEGORY_KEYWORDS = {
    "wealth": ["wealth", "money", "rich", "fortune", "income", "gold", "property",
               "prosper", "affluen", "treasure", "dhanam", "pecuniary"],
    "debts": ["debt", "loan", "insolven"],
    "career": ["king", "ruler", "magistrate", "minister", "officer", "government",
               "army", "commander", "jail", "position", "employment", "service",
               "collector", "tahsildar", "leadership", "authority", "politic"],
    "marriage": ["wife", "husband", "marriage", "marital", "spouse", "women", "woman",
                 "co-wife", "widow", "wedlock"],
    "children": ["children", "child", "progeny", "son", "daughter", "putra", "offspring"],
    "health": ["disease", "health", "sick", "illness", "body", "deformity", "blind",
               "deaf", "lame", "leprosy", "fever", "ailment"],
    "longevity": ["long-lived", "longevity", "death", "die", "dies", "life-span",
                  "span of life", "premature"],
    "education": ["learned", "education", "scholar", "intelligent", "wisdom", "wise",
                  "erudite", "literature", "poet", "genius"],
    "speech": ["speech", "eloquent", "dumb", "stammer", "talkative", "silent"],
    "enemies": ["enem", "quarrel", "litigation", "dispute", "opponent", "foe"],
    "spirituality": ["religious", "spiritual", "devotee", "moksha", "sadhu", "saint",
                     "renunciation", "ascetic", "yogi", "temple", "virtuous"],
    "fame": ["famous", "fame", "reputation", "honour", "honored", "celebrated",
             "respected", "renown", "greatness"],
    "character": ["charitable", "generous", "truthful", "cruel", "sinful", "thief",
                  "liar", "wicked", "virtuous", "noble", "mean", "greedy", "anger"],
    "misfortune": ["poor", "poverty", "suffer", "misfortune", "misery", "grief",
                   "loss", "imprison", "danger", "trouble", "affliction", "calamity",
                   "evil", "adversity"],
    "relations": ["mother", "father", "brother", "sister", "relations", "relatives",
                  "friends", "parents", "family"],
    "body": ["body", "physique", "appearance", "personality", "beauty", "handsome",
             "emaciated", "stout", "tall", "short"],
}

EXCEPTION_CUES = [
    ("unless", "unless"),
    ("provided", "condition"),
    ("not otherwise", "void-if-absent"),
    ("only if", "condition"),
    ("only when", "condition"),
    ("cannot", "negation"),
    ("will not", "negation"),
    ("does not", "negation"),
    ("should not be predicted", "caution"),
    ("no yoga", "void"),
    ("cancels", "cancellation"),
    ("cancel", "cancellation"),
    ("nullif", "cancellation"),
    ("depends", "dependency"),
    ("subject to", "dependency"),
    ("except", "exception"),
    ("on the other hand", "counter-indication"),
    ("quite the contrary", "counter-indication"),
    ("is weakened", "modifier"),
    ("loses much", "modifier"),
    ("modified", "modifier"),
    ("not necessary", "negation"),
]


def planet_name(raw: str) -> str:
    return PLANET_ALIASES.get(raw, raw)


def house_number(raw: str) -> int | None:
    value = raw.strip().lower()
    if value in ORDINALS:
        return ORDINALS[value]
    try:
        number = int(value)
    except ValueError:
        return None
    return number if 1 <= number <= 12 else None


def parse_conditions(text: str) -> list[dict]:
    atoms: list[dict] = []
    if not text:
        return atoms
    working = normalise(text)
    for ordinal, number in ORDINALS.items():
        working = re.sub(rf"\b{ordinal}\b", f"{number}th", working, flags=re.I)

    for match in re.finditer(
        rf"lord(?:s)? of (?:the )?(?:Lagna|{HOUSE_PATTERN})", working, flags=re.I
    ):
        raw = match.group(1)
        house = "lagna" if raw is None or raw.lower() == "lagna" else house_number(raw)
        atoms.append(
            {
                "kind": "lordship",
                "house": house,
                "relation": "occupies",
                "evidence": _window(working, match.start(), match.end()),
            }
        )

    for match in re.finditer(
        rf"{PLANET_PATTERN}\s*(?:is |are |should be |must be |be )?(?:posited |placed |situated )?"
        rf"(?:in|on|at)\s+(?:the\s+)?(?:{HOUSE_PATTERN}\s*(?:house|bhava)?|Lagna|{ '|'.join(SIGNS) })",
        working,
        flags=re.I,
    ):
        planet = planet_name(match.group(1).capitalize()) if match.group(1) else None
        location = match.group(2)
        if not location:
            continue
        atoms.append(
            {
                "kind": "placement",
                "planet": planet,
                "location": _location(location),
                "evidence": _window(working, match.start(), match.end()),
            }
        )

    for match in re.finditer(
        rf"{HOUSE_PATTERN}\s*from\s*(?:the\s+)?(Sun|Moon|Lagna|Ascendant)", working, flags=re.I
    ):
        house = house_number(match.group(1))
        reference = match.group(2).capitalize()
        if reference == "Ascendant":
            reference = "Lagna"
        if house:
            atoms.append(
                {
                    "kind": "relative_placement",
                    "offset": house,
                    "reference": reference,
                    "evidence": _window(working, match.start(), match.end()),
                }
            )

    for state, label in (
        ("exalted", "exalted"),
        ("debilitated", "debilitated"),
        ("own sign", "own-sign"),
        ("own house", "own-sign"),
        ("moolatrikona", "moolatrikona"),
        ("retrograde", "retrograde"),
        ("combust", "combust"),
    ):
        for match in re.finditer(state, working, flags=re.I):
            atoms.append(
                {
                    "kind": "dignity",
                    "state": label,
                    "evidence": _window(working, match.start(), match.end()),
                }
            )

    for match in re.finditer(
        r"aspected by ([A-Za-z ,\-]{3,60})|joined by ([A-Za-z ,\-]{3,60})|"
        r"conjunction with ([A-Za-z ,\-]{3,60})|conjoined with ([A-Za-z ,\-]{3,60})",
        working,
        flags=re.I,
    ):
        actors = next((g for g in match.groups() if g), "")
        relation = "aspect" if "aspected" in match.group(0).lower() else "conjunction"
        planets = [planet_name(p.capitalize()) for p in re.findall(
            r"Sun|Moon|Mars|Mercury|Jupiter|Venus|Saturn|Rahu|Kethu", actors, flags=re.I
        )]
        if planets:
            atoms.append(
                {
                    "kind": relation,
                    "planets": planets,
                    "evidence": _window(working, match.start(), match.end()),
                }
            )

    for match in re.finditer(
        r"(?:in|occup(?:y|ies))\s+(?:a\s+)?(kendras?|quadrants?|trines?|trikonas?)\s+from\s+"
        r"(?:each other|(?:the\s+)?(Sun|Moon|Lagna|Ascendant))",
        working,
        flags=re.I,
    ):
        relation = match.group(1).lower()
        kind = "kendra" if relation.startswith(("kendra", "quadrant")) else "trine"
        reference = match.group(2)
        if reference:
            reference = reference.capitalize()
            if reference == "Ascendant":
                reference = "Lagna"
        atoms.append(
            {
                "kind": "mutual_relation" if not reference else "relative_relation",
                "relation": kind,
                "reference": reference,
                "evidence": _window(working, match.start(), match.end()),
            }
        )

    for match in re.finditer(r"occup(?:y|ies|ying)\s+the\s+(\d{1,2})", working, flags=re.I):
        house = house_number(match.group(1))
        if house:
            atoms.append(
                {
                    "kind": "house_occupancy",
                    "house": house,
                    "evidence": _window(working, match.start(), match.end()),
                }
            )

    if not atoms:
        atoms.append({"kind": "statement", "text": text.strip(), "evidence": text.strip()})
    return atoms


def _location(raw: str) -> dict:
    value = raw.strip().rstrip(".,;")
    house = house_number(value)
    if house:
        return {"type": "house", "house": house}
    if value.lower().startswith("lagna"):
        return {"type": "lagna"}
    for sign in SIGNS:
        if value.lower().startswith(sign.lower()):
            return {"type": "sign", "sign": sign}
    return {"type": "text", "value": value}


SENTENCE_END = ".!?"
MAX_EVIDENCE_CHARS = 400


def _window(text: str, start: int, end: int, pad: int = 30) -> str:
    """The enclosing sentence around a match, not a fixed character window.

    A fixed window cut predicates in half - "the lord of the 2nd is in the 6th, 8th or
    12th" was stored as far as "should be in K" - so the quote could not decide the
    condition it was attached to. A sentence is the smallest unit that carries a
    complete predicate, and it is still verbatim.
    """
    left = max(0, start - pad)
    while left > 0 and text[left - 1] not in SENTENCE_END and start - left < MAX_EVIDENCE_CHARS:
        left -= 1
    right = min(len(text), end + pad)
    while right < len(text) and text[right - 1] not in SENTENCE_END \
            and right - end < MAX_EVIDENCE_CHARS:
        right += 1
    return text[left:right].strip()


def split_definition(definition: str, members: list[int]) -> tuple[dict[int, str], str]:
    if not definition:
        return {}, ""
    if len(members) < 2:
        return {members[0]: definition}, definition
    markers = []
    for match in MARKER_PATTERN.finditer(definition):
        number = next((int(g) for g in match.groups() if g), None)
        if number in members:
            markers.append((number, match))
    if not markers:
        return {}, definition
    clauses: dict[int, str] = {}
    lead = definition[: markers[0][1].start()].strip(" .;,")
    lead = MARKER_PATTERN.sub("", lead).strip()
    if lead:
        for number in members:
            if number < markers[0][0]:
                clauses[number] = lead
    cursor = 0
    for number, match in markers:
        clause = definition[cursor: match.start()].strip(" .;,")
        clause = MARKER_PATTERN.sub("", clause).strip()
        if clause:
            clauses[number] = clause
        cursor = match.end()
    tail = definition[cursor:].strip(" .;,")
    if tail:
        last = markers[-1][0]
        clauses[last] = f"{clauses.get(last, '')} {tail}".strip()
    return clauses, definition


def split_results(result_text: str, members: list[str]) -> tuple[dict[str, list[str]], list[str], list[str]]:
    if not result_text:
        return {}, [], []
    labels = [m.group(1).strip() for m in LABEL_PATTERN.finditer(result_text)]
    if labels and len(labels) == len(members):
        segments: dict[str, list[str]] = {}
        spans = [m.start() for m in LABEL_PATTERN.finditer(result_text)]
        spans.append(len(result_text))
        matchers = list(LABEL_PATTERN.finditer(result_text))
        for index, label in enumerate(labels):
            body = result_text[matchers[index].end(): spans[index + 1]].strip(" .;,")
            segments[members[index]] = split_sentences(body) if body else []
        return segments, labels, []
    sentences = split_sentences(result_text)
    if len(members) < 2:
        return {members[0]: sentences}, [], []
    segmented, uncovered = _segment_by_alias(result_text, members)
    if segmented:
        return segmented, [], uncovered
    assigned: dict[str, list[str]] = {member: [] for member in members}
    shared: list[str] = []
    for sentence in sentences:
        best = None
        best_score = 0
        for member in members:
            alias = _alias(member)
            if not alias:
                continue
            score = sentence.lower().count(alias.lower())
            if score > best_score:
                best, best_score = member, score
        if best and best_score > 0:
            assigned[best].append(sentence)
        else:
            shared.append(sentence)
    return assigned, [], shared


def _segment_by_alias(result_text: str, members: list[str]) -> tuple[dict, list[str]]:
    hits: list[tuple[int, int, str]] = []
    for member in members:
        alias = _alias(member)
        if not alias:
            continue
        for match in re.finditer(rf"\b{re.escape(alias)}\b", result_text):
            hits.append((match.start(), match.end(), member))
    if len(hits) < 2:
        return {}, []
    hits.sort()
    if hits[0][0] > 60:
        return {}, []
    keep: list[tuple[int, int, str]] = []
    for hit in hits:
        if keep and keep[-1][2] == hit[2]:
            continue
        keep.append(hit)
    segmented: dict[str, list[str]] = {}
    for index, (start, end, member) in enumerate(keep):
        stop = keep[index + 1][0] if index + 1 < len(keep) else len(result_text)
        body = result_text[start:stop].strip(" ;,.")
        if body:
            segmented.setdefault(member, []).extend(split_sentences(body))
    return segmented, []


def _alias(name: str) -> str:
    if "(" in name:
        return ""
    alias = re.sub(r"\s+(?:yogas?|arishtas?)$", "", name.strip(), flags=re.I).strip()
    if len(alias) < 3:
        return ""
    return alias


def extract_exceptions(remarks: str) -> list[dict]:
    found = []
    for sentence in split_sentences(remarks):
        low = sentence.lower()
        for cue, kind in EXCEPTION_CUES:
            if cue in low:
                found.append({"text": sentence.strip(), "cue": cue, "kind": kind})
                break
    return found


def classify(text: str) -> list[str]:
    low = text.lower()
    scored = []
    for category, keywords in CATEGORY_KEYWORDS.items():
        hits = sum(1 for keyword in keywords if keyword in low)
        if hits:
            scored.append((hits, category))
    scored.sort(reverse=True)
    return [category for _, category in scored[:3]]


def subjects(conditions: list[dict]) -> list[str]:
    found: list[str] = []
    for atom in conditions:
        if atom.get("planet"):
            found.append(atom["planet"])
        for planet in atom.get("planets", []) or []:
            found.append(planet)
    ordered = []
    for planet in found:
        if planet in PLANETS and planet not in ordered:
            ordered.append(planet)
    return ordered


def build_rules(sections: list[Section], llm: bool) -> tuple[list[dict], dict]:
    name_index: dict[str, int] = {}
    for section in sections:
        for number, name in zip(section.yoga_numbers, _member_names(section)):
            name_index.setdefault(name.lower(), number)

    rules: list[dict] = []
    stats = {"sections": len(sections), "llm_used": 0, "llm_failed": 0, "heuristic": 0}
    for section in sections:
        if not section.yoga_numbers:
            continue
        if section.intro and not section.has_fields:
            continue
        members = list(zip(section.yoga_numbers, _member_names(section)))
        clauses, definition_full = split_definition(section.definition, [m[0] for m in members])
        result_map, labels, shared_results = split_results(
            section.result_text, [name for _, name in members]
        )
        if labels and len(labels) == len(members):
            members = [(number, label) for (number, _), label in zip(members, labels)]
            result_map, _, shared_results = split_results(
                section.result_text, [name for _, name in members]
            )
        chart_refs = sorted({int(m.group(1)) for m in CHART_PATTERN.finditer(section.raw)})
        remarks = section.remarks
        exceptions = extract_exceptions(remarks)
        segments = {seg["number"]: seg["fields"] for seg in section.segments}
        for seg_fields in segments.values():
            seg_definition = " ".join(seg_fields.get("Definition", []))
            if seg_definition:
                inner, _ = split_definition(seg_definition, [m[0] for m in members])
                for number, clause in inner.items():
                    clauses.setdefault(number, clause)
        for number, name in members:
            seg_fields = segments.get(number, {})
            seg = {key: " ".join(value) for key, value in seg_fields.items()}
            definition = seg.get("Definition") or clauses.get(number) or ""
            if not definition and not segments:
                definition = definition_full
            if not definition and segments and number == min(section.yoga_numbers):
                definition = definition_full
            conditions = parse_conditions(definition)
            rule_results = result_map.get(name) or shared_results
            if seg.get("Results"):
                rule_results = split_sentences(seg["Results"])
            if not rule_results and len(members) == 1:
                rule_results = split_sentences(section.result_text)
            if seg.get("Remarks"):
                remarks = seg["Remarks"]
            categories = classify(f"{definition or ''} {section.result_text}")
            if not categories:
                categories = classify(remarks[:900])
            cross_refs = _cross_refs(remarks + " " + (definition or ""), name_index, number)
            source = {
                "book_id": BOOK_ID,
                "title": BOOK_TITLE,
                "author": BOOK_AUTHOR,
                "section_title": section.title,
                "pdf_page": section.start_pdf_page,
                "pdf_page_end": section.end_pdf_page,
                "printed_page": section.printed_page,
                "chapter": section.part,
                "definition_quote": definition or "",
                "definition_sha256": sha256(definition or ""),
                "results_quote": section.result_text,
                "remarks_quote": remarks,
                "citation": _citation(section),
            }
            confidence, reasons = _confidence(
                section, definition, rule_results, conditions, exceptions, len(members)
            )
            record = {
                "rule_id": f"{BOOK_ID}-y{number:03d}",
                "yoga_no": number,
                "name": name,
                "tradition": BOOK_TRADITION,
                "system": "jyotisha",
                "category": categories,
                "subjects": subjects(conditions),
                "conditions": conditions,
                "definition": definition or "",
                "definition_scope": "shared" if (definition_full and not clauses) else "specific",
                "interpretation": {
                    "results": rule_results,
                    "result_text": " ".join(rule_results),
                },
                "exceptions": exceptions,
                "remarks": remarks,
                "chart_examples": chart_refs,
                "cross_references": cross_refs,
                "source": source,
                "extraction": {
                    "method": "regex-v1",
                    "confidence": confidence,
                    "confidence_reasons": reasons,
                    "validated": False,
                    "needs_review": confidence < 0.6 or not definition,
                },
            }
            if llm:
                enriched = extract_with_provider(section, record)
                if enriched:
                    record = _merge_llm(record, enriched)
                    stats["llm_used"] += 1
                else:
                    stats["llm_failed"] += 1
            else:
                stats["heuristic"] += 1
            rules.append(record)
    rules = _dedupe(rules)
    rules.sort(key=lambda item: item["yoga_no"])
    stats["duplicates_dropped"] = stats.get("duplicates_dropped", 0)
    return rules, stats


def _dedupe(rules: list[dict]) -> list[dict]:
    best: dict[int, dict] = {}
    for rule in rules:
        existing = best.get(rule["yoga_no"])
        if existing is None:
            best[rule["yoga_no"]] = rule
            continue
        score = (bool(rule["definition"]), rule["extraction"]["confidence"], len(rule["interpretation"]["results"]))
        current = (
            bool(existing["definition"]),
            existing["extraction"]["confidence"],
            len(existing["interpretation"]["results"]),
        )
        if score > current:
            best[rule["yoga_no"]] = rule
    return list(best.values())


def _member_names(section: Section) -> list[str]:
    numbers = section.yoga_numbers
    if len(numbers) == 1:
        return [section.title]
    if len(section.names) == len(numbers):
        return section.names
    if section.names and len(section.names) == 1:
        base = section.names[0]
        if len(numbers) > 1:
            return [f"{base} ({number})" for number in numbers]
    names = []
    for index, number in enumerate(numbers):
        if index < len(section.names):
            names.append(section.names[index])
        else:
            names.append(f"{section.title} ({number})")
    return names


def _cross_refs(text: str, name_index: dict[str, int], current: int) -> list[int]:
    found = set()
    for name, number in name_index.items():
        if number == current or len(name) < 5:
            continue
        if re.search(rf"\b{re.escape(name)}\b", text, flags=re.I):
            found.add(number)
    return sorted(found)


def _citation(section: Section) -> str:
    page = f"p.{section.printed_page}" if section.printed_page else ""
    pdf = f"PDF p.{section.start_pdf_page}"
    parts = [BOOK_TITLE, BOOK_AUTHOR, section.title]
    tail = ", ".join(p for p in (page, pdf) if p)
    return f"{' - '.join(parts)}, {tail}"


def _confidence(section, definition, results, conditions, exceptions, member_count) -> tuple[float, list[str]]:
    score = 0.40
    reasons = []
    if definition:
        score += 0.15
        reasons.append("definition present")
    if results:
        score += 0.15
        reasons.append("results present")
    if conditions and conditions[0].get("kind") != "statement":
        score += 0.10
        reasons.append("conditions parsed")
    if section.start_pdf_page:
        score += 0.05
        reasons.append("page citation resolved")
    if exceptions:
        score += 0.05
        reasons.append("exceptions found in remarks")
    if definition and not any(c.get("kind") == "statement" for c in conditions):
        reasons.append("all definition clauses structured")
    if member_count >= 6:
        score -= 0.15
        reasons.append("definition shared across large group")
    elif member_count > 1:
        score -= 0.05
        reasons.append("definition shared across group")
    if not definition:
        score -= 0.25
        reasons.append("definition missing")
    return round(max(0.05, min(0.92, score)), 2), reasons


def _merge_llm(record: dict, enriched: dict) -> dict:
    merged = dict(record)
    for key in ("category", "subjects", "conditions", "exceptions"):
        if enriched.get(key):
            merged[key] = enriched[key]
    if enriched.get("interpretation"):
        merged["interpretation"] = enriched["interpretation"]
    extraction = dict(record["extraction"])
    extraction.update({"method": "llm+regex", "validated": False})
    if enriched.get("confidence") is not None:
        extraction["confidence"] = enriched["confidence"]
    merged["extraction"] = extraction
    return merged


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcript", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--llm", action="store_true", help="enrich sections via provider")
    args = parser.parse_args()

    transcript = args.transcript.read_text(encoding="utf-8")
    sections = merge_clusters(split_sections(load_pages(transcript)))
    recovered = recover_missing_members(sections)
    rules, stats = build_rules(sections, args.llm)
    stats["recovered_members"] = recovered

    args.out.mkdir(parents=True, exist_ok=True)
    dump_json(args.out / "rules.json", {"book_id": BOOK_ID, "rules": rules})
    dump_json(args.out / "extraction_stats.json", stats)

    covered = len({rule["yoga_no"] for rule in rules})
    with_conditions = sum(1 for r in rules if r["conditions"] and r["conditions"][0]["kind"] != "statement")
    with_exceptions = sum(1 for r in rules if r["exceptions"])
    print(
        f"rules            {len(rules)}\n"
        f"yogas covered    {covered}/300\n"
        f"conditions       {with_conditions}\n"
        f"exceptions       {with_exceptions}\n"
        f"llm used         {stats['llm_used']} (failed {stats['llm_failed']})\n"
        f"recovered        {len(stats['recovered_members'])}\n"
        f"out              {args.out}"
    )


if __name__ == "__main__":
    main()
