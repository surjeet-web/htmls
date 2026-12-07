"""The knowledge router: decide what each extracted passage should become.

A book is not one thing. A single chapter can state a formula, explain what a placement
means, and tell the reader to go and look at five charts. Routing the whole book to one
destination throws two of those away, so the unit here is the passage, never the book, and
every unit keeps its source passage as the parent record.

Destinations are a closed vocabulary mapped from the content types in the design:

    calculation, prediction rule   -> algorithm        (deterministic, testable)
    interpretation, correspondence,
    classification                 -> ai_knowledge     (retrieval + citation)
    practice, procedure            -> practice         (a person does something)
    reference                      -> reference_only   (archive)
    example                        -> training_data
    media                          -> asset_library
    evidence                       -> source_database
    contradiction                  -> conflict_resolution

Two rules of this module override any signal:

1. **Nothing is published.** Every unit leaves with ``validation_status: "pending"``. The
   router proposes; it does not approve. The design's human-validation stage is not
   optional and this module has no authority to skip it.
2. **An algorithm component is ``needs_specification``, not ``ready``.** A formula printed
   in a book is not executable code. It needs declared inputs, operations, outputs,
   assumptions and test cases before anything can run it, and pretending otherwise is how a
   corpus starts producing confident wrong calculations.

The classifier here is deterministic. No language model is called, so no claim is made that
these labels are what a model would say; they are what the text's own signals support, and
the confidence ceiling reflects that.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

DESTINATION_BY_TYPE = {
    "calculation": "algorithm",
    "prediction rule": "algorithm",
    "interpretation": "ai_knowledge",
    "correspondence": "ai_knowledge",
    "classification": "ai_knowledge",
    "practice": "practice",
    "procedure": "practice",
    "reference": "reference_only",
    "example": "training_data",
    "media": "asset_library",
    "evidence": "source_database",
    "contradiction": "conflict_resolution",
}

COMPONENT_STATUS = {
    "algorithm": "needs_specification",
    "ai_knowledge": "extracted",
    "practice": "candidate",
    "reference_only": "archived",
    "training_data": "candidate",
    "asset_library": "extracted",
    "source_database": "extracted",
    "conflict_resolution": "flagged",
}

SIGNALS = {
    "arithmetic": re.compile(
        r"\b(?:multipl\w+|divid\w+|subtract\w*|add\w*|quotient|remainder|divided by|"
        r"multiplied by|product)\b", re.IGNORECASE),
    "interpretive": re.compile(
        r"\b(?:means|indicates|suggests|denotes|signifies|reveals|represents|shows|"
        r"points to|stands for|gives rise to)\b", re.IGNORECASE),
    "imperative": re.compile(
        r"\b(?:learn|observe|try|identify|maintain|practise|practice|exercise|remember|"
        r"consider|look at|keep a|note down)\b", re.IGNORECASE),
    "procedure": re.compile(
        r"\b(?:first|second|third|then|next|finally)\b", re.IGNORECASE),
    "history": re.compile(
        r"\b(?:born|died|published|edition|century|history|historical|"
        r"according to tradition|translated by|author of)\b", re.IGNORECASE),
    "example": re.compile(
        r"\b(?:for example|e\.g\.|example|sample|illustration|chart no)\b", re.IGNORECASE),
    "correspondence": re.compile(
        r"\b\w+\s*(?:\u2014|:)\s*(?:fire|water|earth|air|ether|gold|silver|copper)\b",
        re.IGNORECASE),
    "table": re.compile(r"^\s*\|", re.MULTILINE),
    "citation": re.compile(r"\b(?:p\.\s*\d+|pp\.\s*\d+|ibid|op\. cit|according to)\b",
                           re.IGNORECASE),
}

MAX_PASSAGE = 40000


def signals_in(text: str) -> dict[str, bool]:
    return {name: bool(rx.search(text)) for name, rx in SIGNALS.items()}


def classify_passage(text: str, *, structured_conditions: int = 0,
                     has_result: bool = True) -> tuple[list[str], list[str], float]:
    """Content types for one passage, its destinations, and how sure the signals make us.

    `structured_conditions` is the count of conditions a claim carries, of any kind. It is a
    structural signal rather than a lexical one: a book that states "Jupiter in a kendra from
    the Moon" has written a prediction rule whether or not the sentence contains any of the
    words above, and whether or not the parser managed to type the condition.
    """
    seen = signals_in(text)
    types: list[str] = []

    if structured_conditions and has_result:
        types.append("prediction rule")
    if seen["arithmetic"]:
        types.append("calculation")
    if seen["interpretive"]:
        types.append("interpretation")
    if seen["imperative"]:
        types.append("practice")
    if seen["procedure"]:
        types.append("procedure")
    if seen["correspondence"]:
        types.append("correspondence")
    if seen["example"]:
        types.append("example")
    if seen["table"]:
        types.append("media")
    if seen["citation"] and not types:
        types.append("evidence")
    if seen["history"] and not types:
        types.append("reference")

    if not types:
        types = ["reference"]

    destinations: list[str] = []
    for content_type in types:
        destination = DESTINATION_BY_TYPE[content_type]
        if destination not in destinations:
            destinations.append(destination)

    agreement = len([name for name, hit in seen.items() if hit])
    confidence = round(min(0.8, 0.35 + 0.1 * agreement), 2)
    return types, destinations, confidence


def components_for(types: list[str]) -> list[dict]:
    seen: list[str] = []
    for content_type in types:
        destination = DESTINATION_BY_TYPE[content_type]
        if destination not in seen:
            seen.append(destination)
    return [{"type": destination, "status": COMPONENT_STATUS[destination]}
            for destination in seen]


def unit(unit_id: str, book_id: str, passage: str, source: dict, *,
         structured_conditions: int = 0, has_result: bool = True,
         incomplete: bool = False) -> dict:
    text = (passage or "").strip()
    types, destinations, confidence = classify_passage(
        text, structured_conditions=structured_conditions, has_result=has_result)
    truncated = len(text) > MAX_PASSAGE
    return {
        "unit_id": unit_id,
        "book_id": book_id,
        "source": source,
        "passage": text[:MAX_PASSAGE],
        "passage_truncated": truncated,
        "content_type": types,
        "destinations": destinations,
        "hybrid": len(destinations) > 1,
        "components": components_for(types),
        "confidence": confidence,
        # A record with a condition and no consequence is demonstrably incomplete, and
        # saying "pending" like every other unit would flatten that into the pile.
        "validation_status": "needs_review" if incomplete else "pending",
        "classifier": "deterministic",
    }


def units_from_claims(book_id: str, payload: dict) -> tuple[list[dict], list[dict]]:
    """Units and the records skipped because they carry no passage at all.

    A unit whose parent passage is empty cannot be routed to anything: there is nothing to
    archive, retrieve, compute from or act on. Emitting it anyway would put a record with no
    evidence into the corpus, so it is counted and named instead.
    """
    units = []
    skipped: list[dict] = []
    for index, rule in enumerate(payload.get("rules") or [], start=1):
        conditions = rule.get("conditions") or []
        interpretation = rule.get("interpretation") or {}
        result = (interpretation.get("result_text") or "").strip()
        pieces = []
        definition = (rule.get("definition") or "").strip()
        if definition:
            pieces.append(definition)
        for condition in conditions:
            # The quote is the parent record. `detail` is the parsed condition with its
            # pivot stripped, so using it as the passage loses the sentence the claim came
            # from -- and with it every lexical signal the sentence carried. The structural
            # signals still come from `kind` below.
            chosen = None
            for key in ("quote", "evidence", "detail", "text"):
                if condition.get(key):
                    chosen = str(condition[key]).strip()
                    break
            if chosen and chosen not in pieces:
                pieces.append(chosen)
        if result:
            pieces.append(f"Result: {result}")
        if not "\n\n".join(pieces).strip():
            skipped.append({"rule_id": rule.get("rule_id"),
                            "why": "the record carries no passage: no definition, no "
                                   "condition and no result"})
            continue
        source = rule.get("source") or {}
        # Every stored condition counts, whatever its kind. A condition the parser could
        # only capture as a whole statement ("statement") is still the circumstance the
        # rule requires; excluding it sent 112 of this book's 300 rules to reference-only,
        # which would have quietly kept them out of the knowledge base.
        structured = len(conditions)
        units.append(unit(
            f"{book_id}-u{index:04d}", book_id, "\n\n".join(pieces),
            {"section": source.get("section_title"),
             "page_start": source.get("pdf_page"),
             "page_end": source.get("pdf_page_end") or source.get("pdf_page"),
             "chapter": source.get("chapter")},
            structured_conditions=structured, has_result=bool(result),
            incomplete=(not result) or (not conditions)))
    return units, skipped


def units_from_translation(book_id: str, book_dir: Path) -> tuple[list[dict], list[dict]]:
    english = book_dir / "en"
    text = "\n".join(path.read_text(encoding="utf-8")
                     for path in sorted(english.glob("*.md")))
    marks = list(re.finditer(r"^##\s+PDF\s+p\.(\d+)\b.*$", text, re.MULTILINE))
    units = []
    for index, mark in enumerate(marks, start=1):
        end = marks[index].start() if index < len(marks) else len(text)
        body = text[mark.end():end].strip()
        if not body:
            continue
        page = int(mark.group(1))
        units.append(unit(f"{book_id}-u{index:04d}", book_id, body,
                          {"page_start": page, "page_end": page,
                           "heading": mark.group(0).lstrip("# ").strip()}))
    return units, []


def summarise(units: list[dict]) -> dict:
    types: dict[str, int] = {}
    destinations: dict[str, int] = {}
    hybrid = 0
    for entry in units:
        for content_type in entry["content_type"]:
            types[content_type] = types.get(content_type, 0) + 1
        for destination in entry["destinations"]:
            destinations[destination] = destinations.get(destination, 0) + 1
        if entry["hybrid"]:
            hybrid += 1
    per_book: dict[str, dict] = {}
    for entry in units:
        book = per_book.setdefault(entry["book_id"], {"units": 0, "hybrid": 0,
                                                     "destinations": {}})
        book["units"] += 1
        if entry["hybrid"]:
            book["hybrid"] += 1
        for destination in entry["destinations"]:
            book["destinations"][destination] = book["destinations"].get(destination, 0) + 1

    return {
        "units": len(units),
        "hybrid_units": hybrid,
        "per_book": per_book,
        "content_types": dict(sorted(types.items(), key=lambda pair: -pair[1])),
        "destinations": dict(sorted(destinations.items(), key=lambda pair: -pair[1])),
        "by_confidence": {
            band: sum(1 for entry in units
                      if (entry["confidence"] >= 0.6) == (band == "0.60 and above"))
            for band in ("0.60 and above", "below 0.60")},
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path,
                        default=Path(__file__).resolve().parent.parent / "knowledge")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    units: list[dict] = []
    skipped: list[dict] = []
    for book_dir in sorted(path for path in args.knowledge.iterdir() if path.is_dir()):
        rules = book_dir / "rules.json"
        if rules.exists():
            book_units, book_skipped = units_from_claims(
                book_dir.name, json.loads(rules.read_text(encoding="utf-8")))
        elif (book_dir / "en").is_dir():
            book_units, book_skipped = units_from_translation(book_dir.name, book_dir)
        else:
            continue
        units.extend(book_units)
        skipped.extend(book_skipped)

    if not units:
        raise SystemExit("no passage in knowledge/ could be routed")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"units": units}, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")

    summary = summarise(units)
    if args.json:
        print(json.dumps(summary, indent=2))
        return
    print(f"units routed      {summary['units']}")
    print(f"records skipped   {len(skipped)}  (no passage to route)")
    for item in skipped:
        print(f"   - {item['rule_id']}: {item['why']}")
    print(f"hybrid units      {summary['hybrid_units']}")
    print("content types:")
    for name, count in summary["content_types"].items():
        print(f"   {count:5d}  {name}")
    print("destinations:")
    for name, count in summary["destinations"].items():
        print(f"   {count:5d}  {name}")
    print("per book:")
    for book, detail in summary["per_book"].items():
        ranked = sorted(detail["destinations"].items(), key=lambda pair: -pair[1])
        shown = ", ".join(f"{name} {count}" for name, count in ranked[:4])
        print(f"   {book:36s} {detail['units']:4d} units  ({shown})")
    print(f"out               {args.out}")


if __name__ == "__main__":
    main()
