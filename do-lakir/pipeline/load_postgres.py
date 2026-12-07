"""Load pipeline output into PostgreSQL.

Usage:
    python3 pipeline/load_postgres.py --knowledge knowledge/<book> --dsn "$DATABASE_URL"

Requires schema/schema.sql to have been applied and psycopg 3 installed.
Idempotent: re-running replaces the book's rows rather than duplicating them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from common import BOOK_ID, load_json  # noqa: E402


def load(knowledge: Path, dsn: str) -> None:
    try:
        import psycopg  # type: ignore
        from psycopg.types.json import Jsonb  # type: ignore
    except ImportError as exc:  # pragma: no cover
        raise SystemExit(
            "psycopg 3 is required: pip install 'psycopg[binary]'"
        ) from exc

    book = load_json(knowledge / "book.json")
    chapters = load_json(knowledge / "chapters.json")["chapters"]
    rules = load_json(knowledge / "rules.json")["rules"]
    validation = []
    validation_path = knowledge / "validation_records.jsonl"
    if validation_path.exists():
        with validation_path.open(encoding="utf-8") as handle:
            validation = [json.loads(line) for line in handle]
    chunks = []
    with (knowledge / "chunks.jsonl").open(encoding="utf-8") as handle:
        chunks = [json.loads(line) for line in handle]
    validation_by_yoga = {record["yoga_no"]: record for record in validation}

    with psycopg.connect(dsn) as connection, connection.cursor() as cursor:
        cursor.execute("DELETE FROM books WHERE slug = %s", (book["book_id"],))
        cursor.execute(
            """
            INSERT INTO books (slug, title, author, publisher, published_year, tradition,
                               language, source_file, source_bytes, source_sha256,
                               page_count, extraction_mode)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
            RETURNING id
            """,
            (
                book["book_id"], book["title"], book["author"], book["publisher"],
                book["year"], book["tradition"], book["language"], book["source_file"],
                book["source_bytes"], book["source_sha256"], book["pages"],
                book["extraction_mode"],
            ),
        )
        book_uuid = cursor.fetchone()[0]

        chapter_ids: dict[str, object] = {}
        for ordinal, chapter in enumerate(chapters, start=1):
            cursor.execute(
                """
                INSERT INTO chapters (book_id, slug, title, ordinal, start_page, end_page)
                VALUES (%s, %s, %s, %s, %s, %s) RETURNING id
                """,
                (
                    book_uuid, chapter["chapter_id"], chapter["title"], ordinal,
                    chapter["start_pdf_page"], chapter["end_pdf_page"],
                ),
            )
            chapter_ids[chapter["chapter_id"]] = cursor.fetchone()[0]

        for chunk in chunks:
            cursor.execute(
                """
                INSERT INTO book_pages (book_id, chapter_id, pdf_page, printed_page,
                                        content, quote_sha256)
                VALUES (%s, %s, %s, %s, %s, %s)
                """,
                (
                    book_uuid, chapter_ids.get(chunk["chapter_id"]), chunk["pdf_page"],
                    chunk["printed_page"], chunk["text"], chunk["quote_sha256"],
                ),
            )
            cursor.execute(
                """
                INSERT INTO knowledge_chunks (book_id, chapter_id, chunk_ref, pdf_page,
                                              printed_page, content, approx_tokens, quote_sha256)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    book_uuid, chapter_ids.get(chunk["chapter_id"]), chunk["chunk_id"],
                    chunk["pdf_page"], chunk["printed_page"], chunk["text"],
                    chunk["approx_tokens"], chunk["quote_sha256"],
                ),
            )

        for rule in rules:
            cursor.execute(
                """
                INSERT INTO rules (book_id, chapter_id, rule_ref, yoga_no, name, tradition,
                                   system, category, subjects, definition, definition_scope,
                                   interpretation, remarks, confidence, extraction_method,
                                   needs_review, validated, source_page_start, source_page_end,
                                   definition_sha256)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                RETURNING id
                """,
                (
                    book_uuid, chapter_ids.get(_chapter_for(rule)), rule["rule_id"],
                    rule["yoga_no"], rule["name"], rule["tradition"], rule["system"],
                    rule["category"], rule["subjects"], rule["definition"],
                    rule["definition_scope"], Jsonb(rule["interpretation"]),
                    rule["remarks"], rule["extraction"]["confidence"],
                    rule["extraction"]["method"], rule["extraction"]["needs_review"],
                    rule["extraction"]["validated"], rule["source"]["pdf_page"],
                    rule["source"]["pdf_page_end"], rule["source"]["definition_sha256"],
                ),
            )
            rule_uuid = cursor.fetchone()[0]

            for ordinal, condition in enumerate(rule["conditions"], start=1):
                location = condition.get("location") or {}
                cursor.execute(
                    """
                    INSERT INTO rule_conditions (rule_id, ordinal, kind, planet, house,
                                                 sign, reference, relation, state, text_form, evidence)
                    VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        rule_uuid, ordinal, condition["kind"], condition.get("planet"),
                        location.get("house") or condition.get("house"),
                        location.get("sign"), condition.get("reference"),
                        condition.get("relation"), condition.get("state"),
                        condition.get("text"), condition.get("evidence"),
                    ),
                )

            for ordinal, exception in enumerate(rule["exceptions"], start=1):
                cursor.execute(
                    """
                    INSERT INTO rule_exceptions (rule_id, ordinal, kind, cue, body, evidence_page)
                    VALUES (%s, %s, %s, %s, %s, %s)
                    """,
                    (
                        rule_uuid, ordinal, exception["kind"], exception["cue"],
                        exception["text"], rule["source"]["pdf_page"],
                    ),
                )

            cursor.execute(
                """
                INSERT INTO sources (rule_id, book_id, pdf_page, printed_page, chapter_title,
                                     quote, quote_sha256, citation)
                VALUES (%s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    rule_uuid, book_uuid, rule["source"]["pdf_page"],
                    rule["source"]["printed_page"], rule["source"]["chapter"],
                    rule["source"]["definition_quote"], rule["source"]["definition_sha256"],
                    rule["source"]["citation"],
                ),
            )

            record = validation_by_yoga.get(rule["yoga_no"])
            if record:
                cursor.execute(
                    """
                    INSERT INTO validation_records (rule_id, validator, status, checks, issues)
                    VALUES (%s, %s, %s, %s, %s)
                    """,
                    (
                        rule_uuid, record["validator"], record["status"],
                        Jsonb(record["checks"]), record["issues"],
                    ),
                )

        connection.commit()
        print(
            f"loaded {book['title']}\n"
            f"  chapters {len(chapters)}\n"
            f"  pages    {len(chunks)}\n"
            f"  rules    {len(rules)}\n"
            f"  checks   {len(validation)}"
        )


def _chapter_for(rule: dict) -> str:
    page = rule["source"]["pdf_page"]
    if page <= 11:
        return "front-matter"
    if page <= 18:
        return "chapter-i"
    if page <= 333:
        return "combinations"
    if page <= 335:
        return "summary"
    if page <= 339:
        return "appendix-i"
    return "appendix-ii"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, required=True)
    parser.add_argument("--dsn", required=True)
    args = parser.parse_args()
    load(args.knowledge, args.dsn)


if __name__ == "__main__":
    main()
