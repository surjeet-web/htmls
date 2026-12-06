"""Stage 1 ingestion: transcript or PDF in, structured page/chapter corpus out.

Usage:
    python3 pipeline/ingest.py --transcript path/to/extracted.md --out knowledge/<book>
    python3 pipeline/ingest.py --pdf book.pdf --out knowledge/<book>       (needs PyMuPDF)

Produces:
    book.json       book metadata and file checksums
    chapters.json   document structure with page ranges
    chunks.jsonl    one searchable record per page, citation addresses intact
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import (  # noqa: E402
    BOOK_AUTHOR,
    BOOK_ID,
    BOOK_LANGUAGE,
    BOOK_PUBLISHER,
    BOOK_TITLE,
    BOOK_TRADITION,
    BOOK_YEAR,
    Page,
    dump_json,
    dump_jsonl,
    load_pages,
    sha256,
    split_sections,
)

CHAPTER_RULES = (
    ("front-matter", 1, 11, "Front matter (title, preface, contents)"),
    ("chapter-i", 12, 18, "Chapter I - General Introduction and Interpretation of Yogas"),
    ("combinations", 19, 333, "The three hundred combinations"),
    ("summary", 334, 335, "Summary"),
    ("appendix-i", 336, 339, "Appendix I - A Note on Kala Sarpa Yoga"),
    ("appendix-ii", 340, 350, "Appendix II - Index of Yogas"),
)


def extract_pdf_text(pdf_path: Path) -> str:
    try:
        import fitz  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "PyMuPDF is required for --pdf mode. Install with `pip install pymupdf`, "
            "or pass --transcript with pre-extracted text."
        ) from exc
    document = fitz.open(pdf_path)
    parts = []
    for index, page in enumerate(document, start=1):
        parts.append(f"--- Page {index} ---\n\n{page.get_text()}")
    return "\n\n".join(parts)


def chapter_for(page_number: int) -> tuple[str, str]:
    for chapter_id, start, end, title in CHAPTER_RULES:
        if start <= page_number <= end:
            return chapter_id, title
    return "unassigned", "Unassigned"


def build(transcript: str, out_dir: Path, source_name: str, source_bytes: int | None, checksum: str | None) -> dict:
    pages = load_pages(transcript)
    sections = split_sections(pages)

    chapters: dict[str, dict] = {}
    for chapter_id, start, end, title in CHAPTER_RULES:
        chapters[chapter_id] = {
            "chapter_id": chapter_id,
            "title": title,
            "start_pdf_page": start,
            "end_pdf_page": end,
            "yoga_numbers": [],
            "sections": 0,
        }

    for section in sections:
        chapter_id, _ = chapter_for(section.start_pdf_page)
        record = chapters.setdefault(
            chapter_id,
            {
                "chapter_id": chapter_id,
                "title": chapter_id,
                "start_pdf_page": section.start_pdf_page,
                "end_pdf_page": section.end_pdf_page,
                "yoga_numbers": [],
                "sections": 0,
            },
        )
        record["sections"] += 1
        record["yoga_numbers"].extend(section.yoga_numbers)

    for record in chapters.values():
        record["yoga_numbers"] = sorted(set(record["yoga_numbers"]))
        record["yoga_count"] = len(record["yoga_numbers"])

    chunks = []
    for page in pages:
        chapter_id, chapter_title = chapter_for(page.pdf_page)
        text = page.body.strip()
        if not text:
            continue
        chunks.append(
            {
                "chunk_id": f"{BOOK_ID}-p{page.pdf_page:03d}",
                "book_id": BOOK_ID,
                "chapter_id": chapter_id,
                "chapter_title": chapter_title,
                "pdf_page": page.pdf_page,
                "printed_page": page.printed_page,
                "text": text,
                "char_count": len(text),
                "approx_tokens": max(1, len(text) // 4),
                "quote_sha256": sha256(text),
                "citation": f"{BOOK_TITLE}, {BOOK_AUTHOR}, PDF p.{page.pdf_page}"
                + (f" (printed p.{page.printed_page})" if page.printed_page else ""),
            }
        )

    book = {
        "book_id": BOOK_ID,
        "title": BOOK_TITLE,
        "author": BOOK_AUTHOR,
        "publisher": BOOK_PUBLISHER,
        "year": BOOK_YEAR,
        "tradition": BOOK_TRADITION,
        "language": BOOK_LANGUAGE,
        "source_file": source_name,
        "source_bytes": source_bytes,
        "source_sha256": checksum,
        "pages": len(pages),
        "chunks": len(chunks),
        "sections": len(sections),
        "extraction_mode": "text-layer",
        "notes": "Digital PDF with a clean text layer; no image OCR required.",
    }

    dump_json(out_dir / "book.json", book)
    dump_json(out_dir / "chapters.json", {"book_id": BOOK_ID, "chapters": list(chapters.values())})
    dump_jsonl(out_dir / "chunks.jsonl", chunks)
    return book


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcript", type=Path, help="pre-extracted page-delimited markdown")
    parser.add_argument("--pdf", type=Path, help="source PDF (requires PyMuPDF)")
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    if not args.transcript and not args.pdf:
        parser.error("pass either --transcript or --pdf")

    if args.pdf:
        transcript = extract_pdf_text(args.pdf)
        source_name = args.pdf.name
        source_bytes = args.pdf.stat().st_size
        checksum = hashlib.sha256(args.pdf.read_bytes()).hexdigest()
    else:
        transcript = args.transcript.read_text(encoding="utf-8")
        source_name = args.transcript.name
        source_bytes = args.transcript.stat().st_size
        checksum = hashlib.sha256(args.transcript.read_bytes()).hexdigest()

    args.out.mkdir(parents=True, exist_ok=True)
    book = build(transcript, args.out, source_name, source_bytes, checksum)
    print(
        f"book      {book['title']}\n"
        f"pages     {book['pages']}\n"
        f"chunks    {book['chunks']}\n"
        f"sections  {book['sections']}\n"
        f"out       {args.out}"
    )


if __name__ == "__main__":
    main()
