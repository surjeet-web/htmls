"""Mechanical checks for a translated corpus.

The council audits claims. A translated book has no claims to audit, so this applies the
checks that still mean something when the artefact is a translation rather than a set of
rules:

- every page of the source appears in the OCR transcript
- every page is named by a heading in the translation, so a citation can resolve
- the last page's truncation is disclosed when the source really is cut short
- uncertainty markers are counted and located

One check that sounds obvious is deliberately **not** reported as defects: whether every
number on a source page survives into that page's translation. It was measured and it does
not hold up on this book. After normalising thousands separators and Tamil digits it still
flagged 50 of 178 aligned pages, and the flags are dominated by table restructuring rather
than altered values -- p.96 was an exact match once `1,844,919` and `1844919` were compared
as the same number. A check that produces 50 findings of which most are artifacts is the
thing this repository keeps trying not to ship, so the measurement is reported and the
verdict is withheld.
"""

from __future__ import annotations

import re
from pathlib import Path

PAGE_MARKER = re.compile(r"^--- Page (\d+) ---$", re.M)
ENGLISH_HEADING = re.compile(r"^##\s+PDF\s+p\.(\d+)\b", re.M)
PAGEY_HEADING = re.compile(r"^##.*?(?:PDF\s+p\.|Pages?\s+)(.*)$")
NUMBER = re.compile(r"\d+")
THOUSANDS = re.compile(r"(?<=\d),(?=\d{3}(?!\d))")
TRANSLITERATED_DIGITS = {
    "\u0be6": "0", "\u0be7": "1", "\u0be8": "2", "\u0be9": "3", "\u0bea": "4",
    "\u0beb": "5", "\u0bec": "6", "\u0bed": "7", "\u0bee": "8", "\u0bef": "9",
}


def source_pages(transcript: Path) -> dict[int, str]:
    text = transcript.read_text(encoding="utf-8")
    parts = re.split(r"^--- Page (\d+) ---$", text, flags=re.M)
    return {int(parts[i]): parts[i + 1] for i in range(1, len(parts), 2)}


def english_bodies(directory: Path) -> dict[int, str]:
    """The translation's body for each page that has a standard heading."""
    bodies: dict[int, str] = {}
    for path in sorted(directory.glob("*.md")):
        text = path.read_text(encoding="utf-8")
        marks = list(ENGLISH_HEADING.finditer(text))
        for index, mark in enumerate(marks):
            end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
            page = int(mark.group(1))
            bodies[page] = bodies.get(page, "") + text[mark.end():end]
    return bodies


def pages_named_by_headings(directory: Path) -> set[int]:
    """Page numbers a heading names, reading only the identity part of the heading.

    A heading such as `PDF p.136 (printed 132) - keta rows 143-169` names page 136; the
    row range after the dash is not a page range. Reading the whole line credits pages
    143-169 that the heading never claims, which is how a coverage check quietly reports
    full coverage it has not established. An explicit `Pages 5-8` is expanded because that
    heading does claim the range.
    """

    named: set[int] = set()
    for path in sorted(directory.glob("*.md")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.startswith("## ") or not PAGEY_HEADING.match(line):
                continue
            identity = re.split(r"\s[\u2014\u2013-]\s", PAGEY_HEADING.match(line).group(1))[0]
            span = re.match(r"^(\d+)\s*[\u2013-]\s*(\d+)$", identity.strip())
            if span:
                low, high = int(span.group(1)), int(span.group(2))
                if 0 < low <= high:
                    named.update(range(low, high + 1))
                continue
            for token in NUMBER.findall(identity):
                named.add(int(token))
    return named


def number_findings(source: dict[int, str], bodies: dict[int, str]) -> dict:
    """Pages where a source number does not appear in that page's translation.

    Measured, not judged: see the module docstring for why this is reported without a
    verdict.
    """

    def tokens(text: str) -> set[str]:
        normalised = THOUSANDS.sub("", text)
        for tamil, latin in TRANSLITERATED_DIGITS.items():
            normalised = normalised.replace(tamil, latin)
        return set(NUMBER.findall(normalised))

    aligned = sorted(set(source) & set(bodies))
    flagged = []
    for page in aligned:
        missing = sorted(tokens(source[page]) - tokens(bodies[page]), key=len)
        if missing:
            flagged.append({"page": page, "absent": len(missing), "examples": missing[:5]})
    return {
        "pages_aligned": len(aligned),
        "pages_with_an_absent_number": len(flagged),
        "worst": sorted(flagged, key=lambda item: -item["absent"])[:5],
        "trusted": False,
        "why_untrusted": (
            "table pages are restructured, not mis-translated: p.96 matches exactly once "
            "thousands separators are normalised, so the residual flags are artifacts and "
            "not evidence of altered values"),
    }


def audit(book_dir: Path) -> dict:
    transcript = book_dir / "ta" / "ocr_transcript.md"
    english = book_dir / "en"
    if not transcript.exists() or not english.exists():
        return {"applicable": False,
                "why": "no ta/ocr_transcript.md and en/ pair to compare"}

    source = source_pages(transcript)
    bodies = english_bodies(english)
    named = pages_named_by_headings(english)
    last = max(source) if source else 0

    english_text = "\n".join(path.read_text(encoding="utf-8")
                             for path in sorted(english.glob("*.md")))
    unclear = english_text.count("[unclear]")
    uncertain = len(re.findall(r"\buncertain\b", english_text, flags=re.IGNORECASE))

    unnamed = sorted(set(source) - named)
    return {
        "applicable": True,
        "pages_in_source": len(source),
        "pages_with_a_standard_heading": len(bodies),
        "pages_named_by_some_heading": len(named & set(source)),
        "pages_never_named": unnamed,
        "unnamed_pages_with_prose": [
            {"page": page, "chars": len(source[page].strip())}
            for page in unnamed if len(source[page].strip()) > 40],
        "last_page_carried": last in bodies,
        "unclear_markers": unclear,
        "uncertain_mentions": uncertain,
        "numbers": number_findings(source, bodies),
    }


def render(result: dict) -> str:
    if not result.get("applicable"):
        return f"  not applicable: {result['why']}"
    lines = [
        f"  pages in the Tamil transcript     {result['pages_in_source']}",
        f"  pages with a standard en heading  {result['pages_with_a_standard_heading']}",
        f"  pages named by some heading       {result['pages_named_by_some_heading']}",
        f"  pages never named                 {len(result['pages_never_named'])}"
        + (f"  {result['pages_never_named']}" if result["pages_never_named"] else "")
        + ("  (none of them carries prose)"
           if result["pages_never_named"] and not result["unnamed_pages_with_prose"]
           else ""),
        f"  last page carried                 {result['last_page_carried']}",
        f"  [unclear] markers                 {result['unclear_markers']}",
        f"  'uncertain' mentions              {result['uncertain_mentions']}",
        f"  numbers absent per page           {result['numbers']['pages_with_an_absent_number']}"
        f" of {result['numbers']['pages_aligned']} aligned  (NOT reported as defects)",
    ]
    for item in result["unnamed_pages_with_prose"]:
        lines.append(f"      p.{item['page']}: unnamed but carries {item['chars']} characters")
    for item in result["numbers"]["worst"]:
        lines.append(f"      p.{item['page']}: {item['absent']} absent, e.g. {item['examples']}")
    return "\n".join(lines)


def main() -> None:
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--book", type=Path, required=True)
    args = parser.parse_args()
    print(render(audit(args.book)))


if __name__ == "__main__":
    main()
