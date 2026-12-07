"""Hybrid retrieval over the extracted knowledge, without a database server.

BM25-style lexical ranking over both structured rules and original passages,
so every answer can carry a page citation. This is the same contract the
PostgreSQL implementation provides (`rules.search_vector` + `knowledge_chunks.search_vector`),
which means the retrieval layer can move to pgvector later without changing the
agents that call it.

Usage:
    python3 search/query.py --knowledge knowledge/<book> --query "saturn marriage seventh house"
    python3 search/query.py --knowledge knowledge/<book> --yoga 7
    python3 search/query.py --knowledge knowledge/<book> --query "kemadruma" --json
"""

from __future__ import annotations

import argparse
import json
import math
import re
import sys
from pathlib import Path

STOPWORDS = {
    "the", "a", "an", "of", "in", "on", "and", "or", "is", "are", "to", "for", "with",
    "what", "which", "should", "i", "my", "me", "this", "that", "it", "be", "by", "as",
}

TOKEN = re.compile(r"[a-z0-9']+")


def tokenise(text: str) -> list[str]:
    return [t for t in TOKEN.findall(text.lower()) if t not in STOPWORDS and len(t) > 1]


def load(knowledge: Path) -> tuple[list[dict], list[dict], dict]:
    rules = json.loads((knowledge / "rules.json").read_text(encoding="utf-8"))["rules"]
    chunks = []
    with (knowledge / "chunks.jsonl").open(encoding="utf-8") as handle:
        for line in handle:
            chunks.append(json.loads(line))
    book = json.loads((knowledge / "book.json").read_text(encoding="utf-8"))
    return rules, chunks, book


def searchable(rule: dict) -> str:
    parts = [
        rule["name"],
        rule["definition"] or "",
        rule["interpretation"]["result_text"],
        " ".join(rule["category"]),
        " ".join(rule["subjects"]),
        " ".join(rule["source"]["section_title"].split()),
        rule["remarks"][:600],
    ]
    return " ".join(parts)


def bm25(documents: list[list[str]], query: list[str], k1: float = 1.5, b: float = 0.75) -> list[float]:
    if not documents:
        return []
    doc_count = len(documents)
    average_length = sum(len(doc) for doc in documents) / doc_count or 1
    frequencies: dict[str, int] = {}
    for term in query:
        frequencies[term] = sum(1 for doc in documents if term in doc)
    scores = []
    for doc in documents:
        length = len(doc) or 1
        score = 0.0
        for term in query:
            if not doc:
                continue
            term_frequency = doc.count(term)
            if not term_frequency:
                continue
            document_frequency = frequencies.get(term, 0) or 1
            idf = math.log(1 + (doc_count - document_frequency + 0.5) / (document_frequency + 0.5))
            denominator = term_frequency + k1 * (1 - b + b * length / average_length)
            score += idf * (term_frequency * (k1 + 1)) / denominator
        scores.append(score)
    return scores


def run_query(rules: list[dict], chunks: list[dict], query: str, top: int) -> dict:
    terms = tokenise(query)
    if not terms:
        return {"rules": [], "passages": []}
    rule_scores = bm25([tokenise(searchable(rule)) for rule in rules], terms)
    ranked_rules = sorted(
        ((score, rule) for score, rule in zip(rule_scores, rules) if score > 0),
        key=lambda item: -item[0],
    )[:top]
    chunk_scores = bm25([tokenise(chunk["text"]) for chunk in chunks], terms)
    ranked_chunks = sorted(
        ((score, chunk) for score, chunk in zip(chunk_scores, chunks) if score > 0),
        key=lambda item: -item[0],
    )[:top]
    return {
        "query": query,
        "terms": terms,
        "rules": [
            {
                "score": round(score, 3),
                "yoga_no": rule["yoga_no"],
                "name": rule["name"],
                "category": rule["category"],
                "definition": rule["definition"],
                "results": rule["interpretation"]["results"],
                "citation": rule["source"]["citation"],
                "confidence": rule["extraction"]["confidence"],
                "needs_review": rule["extraction"]["needs_review"],
            }
            for score, rule in ranked_rules
        ],
        "passages": [
            {
                "score": round(score, 3),
                "pdf_page": chunk["pdf_page"],
                "printed_page": chunk["printed_page"],
                "chapter": chunk["chapter_title"],
                "excerpt": _excerpt(chunk["text"], terms),
                "citation": chunk["citation"],
            }
            for score, chunk in ranked_chunks
        ],
    }


def _excerpt(text: str, terms: list[str], width: int = 240) -> str:
    flat = " ".join(text.split())
    best = 0
    best_hits = -1
    for position in range(0, max(1, len(flat) - 40), 60):
        window = flat[position: position + width].lower()
        hits = sum(window.count(term) for term in terms)
        if hits > best_hits:
            best, best_hits = position, hits
    window = flat[best: best + width]
    return ("..." if best else "") + window + ("..." if best + width < len(flat) else "")


def show_rule(rule: dict) -> str:
    lines = [
        f"[{rule['yoga_no']}] {rule['name']}",
        f"  category     {', '.join(rule['category']) or '-'}",
        f"  confidence   {rule['extraction']['confidence']}"
        + ("  (needs review)" if rule["extraction"]["needs_review"] else ""),
        f"  definition   {rule['definition'] or '-'}",
        f"  results      {rule['interpretation']['result_text'] or '-'}",
    ]
    if rule["conditions"]:
        conditions = "; ".join(
            c.get("text") or f"{c['kind']}:{c.get('planet') or c.get('house') or c.get('relation') or ''}"
            for c in rule["conditions"]
        )
        lines.append(f"  conditions   {conditions}")
    if rule["exceptions"]:
        lines.append(f"  exceptions   {rule['exceptions'][0]['text'][:160]}")
    if rule["chart_examples"]:
        lines.append(f"  charts       {', '.join(str(c) for c in rule['chart_examples'])}")
    lines.append(f"  source       {rule['source']['citation']}")
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, required=True)
    parser.add_argument("--query")
    parser.add_argument("--yoga", type=int)
    parser.add_argument("--top", type=int, default=5)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    rules, chunks, book = load(args.knowledge)

    if args.yoga is not None:
        matches = [rule for rule in rules if rule["yoga_no"] == args.yoga]
        if not matches:
            raise SystemExit(f"yoga {args.yoga} not found in {book['book_id']}")
        rule = matches[0]
        print(json.dumps(rule, indent=2, ensure_ascii=False) if args.json else show_rule(rule))
        return

    if not args.query:
        parser.error("pass --query or --yoga")

    result = run_query(rules, chunks, args.query, args.top)
    if args.json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return

    print(f"query: {result['query']}")
    print(f"\nstructured rules ({len(result['rules'])})")
    for hit in result["rules"]:
        print(f"\n[{hit['yoga_no']}] {hit['name']}  score={hit['score']}  conf={hit['confidence']}")
        print(f"  {(hit['definition'] or '-')[:200]}")
        if hit["results"]:
            print(f"  result: {hit['results'][0][:160]}")
        print(f"  cite:   {hit['citation']}")

    print(f"\nbook passages ({len(result['passages'])})")
    for hit in result["passages"]:
        print(f"\n  {hit['citation']}")
        print(f"  {hit['excerpt']}")


if __name__ == "__main__":
    main()
