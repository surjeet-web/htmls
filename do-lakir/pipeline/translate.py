"""Bilingual translation layer: source-language pages in, page-anchored English out.

Built for the 1897 Tamil panchanga book, but language-agnostic: the source language,
target language and glossary are arguments.

Usage:
    python3 pipeline/translate.py --transcript ta/ocr_transcript.md --out en \
        --glossary glossary.json --pages 9-40 --llm

Without --llm the command plans the work and reports what would be sent, so the
pipeline stays runnable without a provider. Each output file records the exact source
pages it covers, and re-running skips pages already translated.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

PAGE_MARKER = re.compile(r"^--- Page (\d+) ---$", re.M)
TAMIL = re.compile(r"[\u0B80-\u0BFF]")

SYSTEM_PROMPT = (
    "You translate classical South Asian technical literature. Rules: "
    "translate faithfully, never summarise away content; keep every number exactly as printed; "
    "keep proper nouns, work titles and technical terms transliterated with the English gloss in "
    "parentheses at first use; where the source text is garbled or unreadable, write "
    "[unclear] rather than inventing; do not add commentary. "
    "Answer with JSON only."
)

USER_TEMPLATE = """Translate these pages of {title} from {source_lang} into {target_lang}.

Use these terminological renderings consistently:
{glossary}

For each page return an object with the page number and the translation.
Answer as {{"pages": [{{"page": 9, "translation": "..."}}]}}.

{body}"""


def parse_ranges(spec: str | None, available: list[int]) -> list[int]:
    if not spec:
        return available
    wanted: list[int] = []
    for part in spec.split(","):
        part = part.strip()
        if "-" in part:
            start, end = part.split("-", 1)
            wanted.extend(range(int(start), int(end) + 1))
        elif part:
            wanted.append(int(part))
    return [page for page in wanted if page in available]


def load_pages(transcript: Path) -> dict[int, str]:
    text = transcript.read_text(encoding="utf-8")
    marks = list(PAGE_MARKER.finditer(text))
    pages: dict[int, str] = {}
    for index, mark in enumerate(marks):
        start = mark.end()
        end = marks[index + 1].start() if index + 1 < len(marks) else len(text)
        pages[int(mark.group(1))] = text[start:end].strip("\n")
    return pages


def page_class(body: str) -> str:
    words = len(re.findall(r"[^\W\d_]{2,}", body))
    digits = len(re.findall(r"\d", body))
    pipes = body.count("|")
    if pipes >= 6 and digits > len(body) * 0.25:
        return "table"
    if words < 25:
        return "sparse"
    return "prose"


def glossary_block(glossary_path: Path | None) -> str:
    if not glossary_path or not glossary_path.exists():
        return "(none supplied)"
    payload = json.loads(glossary_path.read_text(encoding="utf-8"))
    lines = []
    for term in payload.get("terms", []):
        line = f"- {term['ta']} ({term.get('iast', '')}) = {term['en']}"
        if term.get("gloss"):
            line += f" - {term['gloss']}"
        if term.get("uncertain"):
            line += " [term uncertain: keep the Tamil and mark it]"
        lines.append(line)
    return "\n".join(lines)


def already_done(out_dir: Path) -> set[int]:
    done: set[int] = set()
    for path in sorted(out_dir.glob("*.md")):
        header = path.read_text(encoding="utf-8").split("---")
        if len(header) < 2:
            continue
        match = re.search(r"pages:\s*([\d,\-\s]+)", header[1])
        if not match:
            continue
        raw = match.group(1).replace(" ", "")
        for chunk in raw.split(","):
            if not chunk:
                continue
            if "-" in chunk:
                start, end = chunk.split("-", 1)
                done.update(range(int(start), int(end) + 1))
            else:
                done.add(int(chunk))
    return done


def call_provider(body: str, args, glossary: str) -> dict | None:
    base = os.environ.get("LLM_BASE_URL", "https://api.deepseek.com/v1").rstrip("/")
    key = os.environ.get("LLM_API_KEY") or os.environ.get("DEEPSEEK_API_KEY")
    model = os.environ.get("LLM_MODEL", "deepseek-chat")
    if not key:
        return None
    payload = {
        "model": model,
        "temperature": 0,
        "response_format": {"type": "json_object"},
        "messages": [
            {"role": "system", "content": SYSTEM_PROMPT},
            {
                "role": "user",
                "content": USER_TEMPLATE.format(
                    title=args.title,
                    source_lang=args.source_lang,
                    target_lang=args.target_lang,
                    glossary=glossary,
                    body=body,
                ),
            },
        ],
    }
    request = urllib.request.Request(
        f"{base}/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=int(os.environ.get("LLM_TIMEOUT", "120"))) as response:
            raw = json.loads(response.read().decode("utf-8"))
        content = raw["choices"][0]["message"]["content"].strip()
        if content.startswith("```"):
            content = content.split("\n", 1)[1].rsplit("```", 1)[0]
        return json.loads(content)
    except (urllib.error.URLError, KeyError, IndexError, json.JSONDecodeError, TimeoutError, OSError):
        return None


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--transcript", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--glossary", type=Path)
    parser.add_argument("--pages")
    parser.add_argument("--batch", type=int, default=5)
    parser.add_argument("--title", default="a classical astrology text")
    parser.add_argument("--source-lang", default="Tamil")
    parser.add_argument("--target-lang", default="English")
    parser.add_argument("--llm", action="store_true")
    parser.add_argument("--force", action="store_true")
    args = parser.parse_args()

    pages = load_pages(args.transcript)
    classes = {page: page_class(body) for page, body in pages.items()}
    targets = parse_ranges(args.pages, sorted(pages))
    prose = [page for page in targets if classes[page] == "prose"]
    skipped = {page: classes[page] for page in targets if classes[page] != "prose"}

    done = set() if args.force else already_done(args.out)
    pending = [page for page in prose if page not in done]

    print(f"pages in book      {len(pages)}")
    print(f"requested          {len(targets)}")
    print(f"prose (translatable) {len(prose)}")
    print(f"already translated {len(prose) - len(pending)}")
    print(f"pending            {len(pending)}")
    print(f"skipped            {len(skipped)} -> {sorted(skipped.items())[:8]}")
    if not pending:
        return
    if not args.llm:
        print("\n--llm not set: planning only. Batches would be:")
        for start in range(0, len(pending), args.batch):
            print(f"  pages {pending[start:start + args.batch]}")
        return

    glossary = glossary_block(args.glossary)
    args.out.mkdir(parents=True, exist_ok=True)
    state_path = args.out / "translation_state.json"
    state = json.loads(state_path.read_text(encoding="utf-8")) if state_path.exists() else {"batches": []}
    failures = 0

    for index, start in enumerate(range(0, len(pending), args.batch), start=1):
        batch = pending[start:start + args.batch]
        body = "\n\n".join(
            f"===== PAGE {page} =====\n{pages[page]}" for page in batch
        )
        result = call_provider(body, args, glossary)
        if not result or not result.get("pages"):
            failures += len(batch)
            print(f"batch {batch[0]}-{batch[-1]} failed, left pending")
            continue
        first, last = batch[0], batch[-1]
        lines = [
            "---",
            "book: translated",
            f"pages: {first}-{last}",
            f"source_language: {args.source_lang}",
            f"target_language: {args.target_lang}",
            "translator: provider",
            "---",
            "",
            f"# {args.title} — pages {first}-{last}",
            "",
        ]
        for record in result["pages"]:
            lines += [f"## Page {record.get('page')}", "", str(record.get("translation", "")).strip(), ""]
        path = args.out / f"batch-{first:04d}-{last:04d}.md"
        path.write_text("\n".join(lines), encoding="utf-8")
        state["batches"].append({"pages": batch, "file": path.name, "status": "translated"})
        state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")
        print(f"batch {first}-{last} -> {path.name}")
        if index % 10 == 0:
            state_path.write_text(json.dumps(state, indent=2) + "\n", encoding="utf-8")

    print(f"\nfailed pages: {failures}")


if __name__ == "__main__":
    main()
