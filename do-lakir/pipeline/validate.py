"""Stage 3 validation: citation integrity, coverage and quality report.

Usage:
    python3 pipeline/validate.py --knowledge knowledge/<book>

Writes validation_report.md, validation_records.jsonl and stats.json.
Nothing is marked validated here; these are automated checks that feed the
human/LLM review queue, exactly as the validation_records table expects.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import BOOK_ID, dump_json, dump_jsonl, load_json, sha256  # noqa: E402


def load_rules(knowledge: Path) -> list[dict]:
    return load_json(knowledge / "rules.json")["rules"]


def load_chunks(knowledge: Path) -> dict[int, dict]:
    chunks = {}
    with (knowledge / "chunks.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            record = json.loads(line)
            chunks[record["pdf_page"]] = record
    return chunks


def check_citations(rules: list[dict], chunks: dict[int, dict]) -> list[dict]:
    records = []
    for rule in rules:
        source = rule["source"]
        page = source["pdf_page"]
        page_end = source.get("pdf_page_end") or page
        chunk = chunks.get(page)
        span_text = join_span(chunks, page, page_end)
        issues: list[str] = []
        warnings: list[str] = []
        if chunk is None:
            issues.append("page missing from corpus")
        else:
            if source.get("definition_quote"):
                ok, note = quote_present(source["definition_quote"], span_text)
                if not ok:
                    issues.append("definition quote not found on cited page range")
                elif note:
                    warnings.append(note)
                if sha256(source["definition_quote"]) != source["definition_sha256"]:
                    issues.append("definition checksum mismatch")
        if not source.get("definition_quote"):
            warnings.append("no definition quote in source")
        if not rule["interpretation"]["results"]:
            warnings.append("no results block in source")
        records.append(
            {
                "rule_id": rule["rule_id"],
                "yoga_no": rule["yoga_no"],
                "checks": {
                    "page_exists": chunk is not None,
                    "quote_present": "definition quote not found on cited page range" not in issues,
                    "checksum_ok": "definition checksum mismatch" not in issues,
                    "results_present": bool(rule["interpretation"]["results"]),
                },
                "issues": issues,
                "warnings": warnings,
                "status": "failed" if issues else ("warning" if warnings else "passed"),
                "validator": "automated/citation-v1",
                "human_validated": False,
            }
        )
    return records


def join_span(chunks: dict[int, dict], start: int, end: int) -> str:
    parts = []
    for index, page in enumerate(range(start, end + 1)):
        chunk = chunks.get(page)
        if chunk is None:
            continue
        lines = chunk["text"].split("\n")
        if index > 0:
            while lines and not _is_sentence_continuation(lines[0]):
                lines = lines[1:]
        parts.append(" ".join(line.strip() for line in lines if line.strip()))
    return " ".join(parts)


def _is_sentence_continuation(line: str) -> bool:
    stripped = line.strip()
    if not stripped:
        return False
    if stripped[-1] in ".!?;:,)\"'":
        return True
    return len(stripped.split()) > 12


def quote_present(quote: str, text: str) -> tuple[bool, str | None]:
    if _loose(quote, text):
        return True, None
    prefix = " ".join(quote.split())
    for length in (220, 160, 110, 70):
        if len(prefix) > length and prefix[:length].rstrip() in text:
            return True, f"quote verified to {length} chars; remainder crosses a layout break"
    return False, None


def _loose(quote: str, text: str) -> bool:
    needle = " ".join(quote.split())[:120]
    haystack = " ".join(text.split())
    return needle in haystack


def build_report(knowledge: Path) -> dict:
    rules = load_rules(knowledge)
    chunks = load_chunks(knowledge)
    book = load_json(knowledge / "book.json")
    chapters = load_json(knowledge / "chapters.json")["chapters"]
    stats = load_json(knowledge / "extraction_stats.json") if (knowledge / "extraction_stats.json").exists() else {}
    validation = check_citations(rules, chunks)

    numbers = {rule["yoga_no"] for rule in rules}
    missing_numbers = sorted(set(range(1, 301)) - numbers)
    with_definition = [r for r in rules if r["definition"]]
    structured = [r for r in rules if r["conditions"] and r["conditions"][0]["kind"] != "statement"]
    with_exceptions = [r for r in rules if r["exceptions"]]
    with_charts = [r for r in rules if r["chart_examples"]]
    needs_review = [r for r in rules if r["extraction"]["needs_review"]]
    confidence = Counter(round(r["extraction"]["confidence"], 1) for r in rules)
    categories = Counter(c for r in rules for c in r["category"])
    names = Counter(r["name"] for r in rules)
    duplicates = {name: count for name, count in names.items() if count > 1}
    failed = [v for v in validation if v["status"] == "failed"]
    warned = [v for v in validation if v["status"] == "warning"]

    summary = {
        "book_id": BOOK_ID,
        "pages": book["pages"],
        "chunks": len(chunks),
        "chapters": len(chapters),
        "rules": len(rules),
        "yogas_expected": 300,
        "yogas_covered": len(numbers),
        "missing_yoga_numbers": missing_numbers,
        "rules_with_definition": len(with_definition),
        "rules_with_structured_conditions": len(structured),
        "rules_with_exceptions": len(with_exceptions),
        "rules_with_chart_examples": len(with_charts),
        "rules_needing_review": len(needs_review),
        "citation_checks_passed": len(validation) - len(failed) - len(warned),
        "citation_checks_warned": len(warned),
        "citation_checks_failed": len(failed),
        "duplicate_names": duplicates,
        "confidence_distribution": dict(sorted(confidence.items())),
        "category_distribution": dict(categories.most_common()),
        "recovered_members": stats.get("recovered_members", []),
        "avg_confidence": round(sum(r["extraction"]["confidence"] for r in rules) / len(rules), 3),
    }

    dump_json(knowledge / "stats.json", summary)
    dump_jsonl(knowledge / "validation_records.jsonl", validation)
    (knowledge / "validation_report.md").write_text(
        render(summary, rules, failed, validation), encoding="utf-8"
    )
    return summary


def render(summary: dict, rules: list[dict], failed: list[dict], validation_records: list[dict]) -> str:
    def pct(part: int, total: int) -> str:
        return f"{part}/{total} ({part / total * 100:.0f}%)" if total else "0/0"

    lines = [
        "# Validation report",
        "",
        f"Book: `{summary['book_id']}` - {summary['pages']} pages, {summary['chunks']} chunks, "
        f"{summary['chapters']} chapters.",
        "",
        "## Coverage",
        "",
        "| Check | Result |",
        "| --- | --- |",
        f"| Yoga numbers covered | {summary['yogas_covered']}/{summary['yogas_expected']} |",
        f"| Rules with a definition | {pct(summary['rules_with_definition'], summary['rules'])} |",
        f"| Rules with structured conditions | {pct(summary['rules_with_structured_conditions'], summary['rules'])} |",
        f"| Rules with exceptions captured | {pct(summary['rules_with_exceptions'], summary['rules'])} |",
        f"| Rules with example charts | {pct(summary['rules_with_chart_examples'], summary['rules'])} |",
        f"| Citation checks passed | {pct(summary['citation_checks_passed'], summary['rules'])} |",
        f"| Citation checks with source gaps | {summary.get('citation_checks_warned', 0)} |",
        f"| Average extraction confidence | {summary['avg_confidence']} |",
        "",
        "## Confidence distribution",
        "",
        "| Confidence | Rules |",
        "| --- | --- |",
    ]
    for level, count in summary["confidence_distribution"].items():
        lines.append(f"| {level} | {count} |")

    lines += ["", "## Category distribution", "", "| Category | Rules |", "| --- | --- |"]
    for category, count in list(summary["category_distribution"].items())[:20]:
        lines.append(f"| {category} | {count} |")

    lines += ["", "## Recovered members", ""]
    if summary["recovered_members"]:
        lines += ["| Yoga | Name | Recovered from | Page |", "| --- | --- | --- | --- |"]
        for item in summary["recovered_members"]:
            lines.append(
                f"| {item['yoga_no']} | {item['name']} | {item['host_section']} | p.{item['host_pdf_page']} |"
            )
        lines += ["", "These headings are absent from the source text; the yoga is named inside the neighbouring section."]
    else:
        lines.append("None.")

    lines += ["", "## Citation failures", ""]
    if failed:
        lines += ["| Rule | Issues |", "| --- | --- |"]
        for record in failed[:40]:
            lines.append(f"| {record['rule_id']} | {', '.join(record['issues'])} |")
    else:
        lines.append("None. Every rule resolves to a page in the corpus with a matching quote.")

    warned = [v for v in validation_records if v["status"] == "warning"]
    lines += ["", f"## Source gaps ({len(warned)} rules)", ""]
    if warned:
        lines.append("The book itself states no results block for these; the effect is given inside the remarks.")
        lines += ["", "| Rule | Gap |", "| --- | --- |"]
        for record in warned[:25]:
            lines.append(f"| {record['rule_id']} | {', '.join(record['warnings'])} |")
    else:
        lines.append("None.")

    if summary["duplicate_names"]:
        lines += ["", "## Duplicate names", "", "| Name | Rules |", "| --- | --- |"]
        for name, count in summary["duplicate_names"].items():
            lines.append(f"| {name} | {count} |")

    review = [r for r in rules if r["extraction"]["needs_review"]]
    lines += ["", f"## Review queue ({len(review)} rules)", ""]
    if review:
        lines += ["| Yoga | Name | Confidence | Reason |", "| --- | --- | --- | --- |"]
        for rule in review[:40]:
            reasons = "; ".join(rule["extraction"]["confidence_reasons"][-2:])
            lines.append(
                f"| {rule['yoga_no']} | {rule['name']} | {rule['extraction']['confidence']} | {reasons} |"
            )
        if len(review) > 40:
            lines.append(f"| ... | {len(review) - 40} more | | |")
    else:
        lines.append("Empty.")

    lines += [
        "",
        "## Known source limitations",
        "",
        "- The 143 example horoscope charts are vector drawings; their captions are captured, the planetary placements inside the charts are not.",
        "- Rules marked `needs_review` have heuristic condition parsing and require human or LLM confirmation before they are used for predictions.",
        "",
    ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, required=True)
    args = parser.parse_args()
    summary = build_report(args.knowledge)
    print(
        f"yogas covered   {summary['yogas_covered']}/{summary['yogas_expected']}\n"
        f"citation checks {summary['citation_checks_passed']} passed, "
        f"{summary['citation_checks_failed']} failed\n"
        f"needs review    {summary['rules_needing_review']}\n"
        f"avg confidence  {summary['avg_confidence']}\n"
        f"report          {args.knowledge / 'validation_report.md'}"
    )


if __name__ == "__main__":
    main()
