"""Shared parsing primitives for the Do Lakir knowledge pipeline."""

from __future__ import annotations

import hashlib
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
KNOWLEDGE = ROOT / "knowledge"

BOOK_ID = "tic-1947-bvraman"
BOOK_TITLE = "Three Hundred Important Combinations"
BOOK_AUTHOR = "B. V. Raman"
BOOK_PUBLISHER = "Motilal Banarsidass"
BOOK_YEAR = 1947
BOOK_TRADITION = "vedic"
BOOK_LANGUAGE = "en"

PAGE_MARKER = re.compile(r"^--- Page (\d+) ---$", re.M)
HEADING = re.compile(r"^(#{1,6})\s+(.*?)\s*$")
BARE_NUMBERED_TITLE = re.compile(
    r"^(\d{1,3})(?:\s*(?:to|and|&|\u2013|-)\s*(\d{1,3}))?\.?\s+(\S.*)$"
)
FIELD_LABEL = re.compile(
    r"^\*{0,2}(Definition|Defin\w+|Dif\w+|Results|Remarks|Note|Notes|Special|Observation|Observations)\.\*{0,2}\s*(?:\u2014|-{1,2}|:)?\s*",
    re.I,
)
LABEL_CANON = {
    "definition": "Definition",
    "results": "Results",
    "remarks": "Remarks",
    "note": "Note",
    "notes": "Notes",
    "special": "Special",
    "observation": "Observation",
    "observations": "Observations",
}
RUNNING_HEAD_NOISE = re.compile(r"^(?:\d{1,4}|[ivxlc]{2,6})$", re.I)
PART_HEADING = re.compile(
    r"^(chapter|appendix|summary|contents|preface|index)\b", re.I
)
SENTENCE_SPLIT = re.compile(r"(?<=[.!?])\s+(?=[A-Z\u201c\"'(\[])")
FLAG_LABELS = {"Definition", "Results", "Remarks", "Note", "Notes",
               "Special", "Observation", "Observations"}


def normalise(text: str) -> str:
    text = unicodedata.normalize("NFKC", text)
    text = text.replace("\u00ad", "")
    text = re.sub(r"-\n([a-z])", r"\1", text)
    return text


def sha256(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def split_sentences(text: str) -> list[str]:
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        return []
    parts = SENTENCE_SPLIT.split(text)
    return [p.strip() for p in parts if p.strip()]


@dataclass
class Page:
    pdf_page: int
    printed_page: str | None
    raw: str
    body: str


@dataclass
class Section:
    seq: int
    yoga_numbers: list[int]
    names: list[str]
    title: str
    heading_level: int
    start_pdf_page: int
    end_pdf_page: int
    printed_page: str | None
    part: str
    raw: str
    is_title_only: bool = False
    intro: bool = False
    merged_from: list[int] = field(default_factory=list)
    fields: dict[str, list[str]] = field(default_factory=dict)
    segments: list[dict] = field(default_factory=list)

    @property
    def definition(self) -> str:
        return " ".join(self.fields.get("Definition", [])).strip()

    @property
    def result_text(self) -> str:
        return " ".join(self.fields.get("Results", [])).strip()

    @property
    def remarks(self) -> str:
        joined: list[str] = []
        for key in ("Remarks", "Note", "Notes", "Special", "Observation", "Observations"):
            joined.extend(self.fields.get(key, []))
        return " ".join(joined).strip()

    @property
    def has_fields(self) -> bool:
        if any(self.fields.get(k) for k in ("Definition", "Results", "Remarks")):
            return True
        return any(
            seg.get("fields", {}).get(k)
            for seg in self.segments
            for k in ("Definition", "Results", "Remarks")
        )


def load_pages(transcript: str) -> list[Page]:
    text = normalise(transcript)
    marks = list(PAGE_MARKER.finditer(text))
    pages: list[Page] = []
    for i, mark in enumerate(marks):
        start = mark.end()
        end = marks[i + 1].start() if i + 1 < len(marks) else len(text)
        raw = text[start:end].strip("\n")
        printed, body = _split_running_head(raw)
        pages.append(Page(int(mark.group(1)), printed, raw, body))
    return pages


def _split_running_head(raw: str) -> tuple[str | None, str]:
    lines = raw.split("\n")
    kept: list[str] = []
    printed: str | None = None
    seen = False
    for line in lines:
        stripped = line.strip()
        if stripped and not seen:
            if re.fullmatch(r"\d{1,4}", stripped):
                printed = stripped
                continue
            if re.fullmatch(r"[ivxlc]{1,6}", stripped, re.I):
                printed = stripped.lower()
                continue
        if stripped:
            seen = True
        kept.append(line)
    body = "\n".join(kept).strip("\n")
    body = re.sub(
        r"^Three Hundred Important Combinations\s*$", "", body, count=1, flags=re.M
    ).strip("\n")
    return printed, body


def _is_stale_running_head(line: str, previous_title: str) -> bool:
    stripped = line.strip().strip("*").strip()
    if not stripped or len(stripped) > 70:
        return False
    if previous_title and stripped.lower() == previous_title.lower():
        return True
    if stripped.endswith((".", ",", ";", ":")) or "  " in stripped:
        return False
    if stripped.lower() == BOOK_TITLE.lower():
        return True
    return bool(
        re.fullmatch(r"[A-Z][A-Za-z'\u2019\-]*(?:\s+[A-Z][A-Za-z'\u2019\-]*){0,4}\s+Yogas?", stripped)
    )


def split_sections(pages: list[Page]) -> list[Section]:
    sections: list[Section] = []
    part = "front-matter"
    current: Section | None = None
    buffer: list[str] = []
    seq = 0
    previous_title = ""
    segment: dict | None = None

    def flush() -> None:
        nonlocal current, buffer, segment
        if segment is not None and current is not None:
            segment["raw"] = "\n".join(segment.pop("lines")).strip()
            segment["fields"] = parse_fields(segment["raw"], current.title)
            current.segments.append(segment)
            segment = None
        if current is not None:
            current.raw = "\n".join(buffer).strip()
            current.fields = parse_fields(current.raw, current.title)
            current.is_title_only = not current.has_fields
            sections.append(current)
            if current.title:
                previous_title = current.title
        current = None
        buffer = []

    for page in pages:
        lines = page.body.split("\n")
        if lines and current is not None:
            first = next((i for i, l in enumerate(lines) if l.strip()), None)
            if first is not None and _is_stale_running_head(lines[first], previous_title):
                lines = lines[:first] + lines[first + 1:]
        for line in lines:
            heading = HEADING.match(line)
            target = None
            level = 0
            if heading:
                text = heading.group(2).strip().strip("*").strip()
                level = len(heading.group(1))
                if PART_HEADING.match(text):
                    if current is not None:
                        flush()
                    part = text
                    continue
                bare_number = re.fullmatch(r"(\d{1,3})\.?", text)
                if bare_number and current is not None and len(current.yoga_numbers) > 1:
                    number = int(bare_number.group(1))
                    if number in current.yoga_numbers:
                        if segment is not None:
                            segment["raw"] = "\n".join(segment.pop("lines")).strip()
                            segment["fields"] = parse_fields(segment["raw"], current.title)
                            current.segments.append(segment)
                        segment = {"number": number, "lines": []}
                        continue
                probe = BARE_NUMBERED_TITLE.match(text)
                if probe and _looks_like_yoga_title(probe):
                    target = (probe, text)
                else:
                    continue
            else:
                candidate = line.strip().strip("*").strip()
                if candidate and len(candidate) <= 90 and re.match(r"^\d{1,3}\.", candidate):
                    probe = BARE_NUMBERED_TITLE.match(candidate)
                    if probe and _looks_like_yoga_title(probe):
                        target = (probe, candidate)
            if target:
                probe, text = target
                flush()
                seq += 1
                current = Section(
                    seq=seq,
                    yoga_numbers=_expand_numbers(probe.group(1), probe.group(2)),
                    names=[],
                    title=_clean_title(probe.group(3)),
                    heading_level=level,
                    start_pdf_page=page.pdf_page,
                    end_pdf_page=page.pdf_page,
                    printed_page=page.printed_page,
                    part=part,
                    raw="",
                )
                current.names = [current.title]
                buffer = []
                continue
            if current is not None:
                current.end_pdf_page = page.pdf_page
                stripped = line.strip()
                if RUNNING_HEAD_NOISE.match(stripped) or stripped.lower() == BOOK_TITLE.lower():
                    continue
                if segment is not None:
                    segment["lines"].append(line)
                else:
                    buffer.append(line)
    flush()
    return sections


def _looks_like_yoga_title(match: re.Match[str]) -> bool:
    title = match.group(3)
    low = title.lower()
    if "yoga" in low or "arishta" in low:
        return True
    return bool(re.match(r"^(?:[A-Z][A-Za-z]+)(?:\s+[A-Z][A-Za-z]+){0,4}$", title)) and len(title) < 60


def _clean_title(raw: str) -> str:
    title = raw.strip().strip("*").strip()
    title = re.sub(r"\s{2,}", " ", title)
    title = re.sub(r"\s*[(\[]\s*(?:Contd\.?|Continued)\s*[)\]]\s*$", "", title, flags=re.I)
    return title.strip(" .")


def _expand_numbers(first: str, second: str | None) -> list[int]:
    a = int(first)
    b = int(second) if second else a
    if b < a:
        a, b = b, a
    return list(range(a, b + 1))


def parse_fields(raw: str, title: str) -> dict[str, list[str]]:
    fields: dict[str, list[str]] = {}
    label: str | None = None
    buf: list[str] = []

    def commit() -> None:
        nonlocal label, buf
        if label and buf:
            text = " ".join(x.strip() for x in buf if x.strip())
            text = re.sub(r"\s{2,}", " ", text).strip()
            if text:
                fields.setdefault(label, []).append(text)
        buf = []

    for line in raw.split("\n"):
        stripped = line.strip()
        match = FIELD_LABEL.match(stripped)
        if match:
            commit()
            raw_label = match.group(1).lower()
            label = LABEL_CANON.get(raw_label)
            if label is None:
                label = "Definition" if raw_label.startswith(("defin", "dif")) else raw_label.capitalize()
            remainder = stripped[match.end():].strip()
            buf = [remainder] if remainder else []
            continue
        if not stripped or RUNNING_HEAD_NOISE.match(stripped):
            continue
        if stripped.lower() in (title.lower(), BOOK_TITLE.lower()):
            continue
        if label:
            buf.append(stripped)
    commit()
    return fields


def merge_clusters(sections: list[Section]) -> list[Section]:
    merged: list[Section] = []
    run: list[Section] = []

    def close_run() -> None:
        nonlocal run
        if run:
            head = run[0]
            head.names = [s.title for s in run]
            head.yoga_numbers = sorted(n for s in run for n in s.yoga_numbers)
            head.intro = True
            merged.append(head)
        run = []

    for section in sections:
        mergeable = (
            section.is_title_only
            and len(section.yoga_numbers) == 1
            and not run and _next_is_boundary(sections, section)
        )
        if mergeable:
            run.append(section)
            continue
        if run and section.is_title_only and len(section.yoga_numbers) == 1:
            run.append(section)
            continue
        if run and section.has_fields and len(run) < 12:
            run.append(section)
            group = _collapse(run)
            merged.append(group)
            run = []
            continue
        close_run()
        if section.is_title_only and len(section.yoga_numbers) > 1:
            section.intro = True
            section.names = [section.title]
        merged.append(section)
    close_run()
    return merged


def _next_is_boundary(sections: list[Section], current: Section) -> bool:
    index = sections.index(current)
    for nxt in sections[index + 1:]:
        if nxt.has_fields:
            return True
        if nxt.is_title_only and len(nxt.yoga_numbers) > 1:
            return False
        if not nxt.is_title_only:
            return False
    return False


def _collapse(run: list[Section]) -> Section:
    head = run[0]
    tail = run[-1]
    names: list[str] = []
    numbers: list[int] = []
    for section in run:
        names.extend(section.names if not section.is_title_only else [section.title])
        numbers.extend(section.yoga_numbers)
    head.names = names
    head.yoga_numbers = sorted(set(numbers))
    head.end_pdf_page = tail.end_pdf_page
    head.fields = tail.fields
    head.raw = "\n".join(s.raw for s in run if s.raw)
    head.merged_from = [s.seq for s in run]
    head.intro = False
    return head


SECONDARY_NAME = re.compile(r"\b([A-Z][a-z]{2,12})\s+(?:Yoga|Yogas|Yogam)\b")
SKIP_WORDS = {"Three", "Hundred", "Important", "Combinations", "The", "This",
              "That", "These", "Nabhasa", "Chapter", "Appendix"}


def recover_missing_members(sections: list[Section], total: int = 300) -> list[dict]:
    substantive = [s for s in sections if s.has_fields]
    covered = {number for section in substantive for number in section.yoga_numbers}
    missing = [number for number in range(1, total + 1) if number not in covered]
    recovered: list[dict] = []
    for gap in missing:
        host = None
        for section in substantive:
            if section.yoga_numbers and gap - 1 in section.yoga_numbers:
                host = section
                break
            if section.yoga_numbers and gap + 1 in section.yoga_numbers:
                host = section
        if host is None:
            continue
        known = {name.lower() for name in host.names}
        text = f"{host.definition} {host.result_text}"
        candidates: list[str] = []
        for match in SECONDARY_NAME.finditer(text):
            name = f"{match.group(1)} Yoga"
            if name.lower() in known or match.group(1) in SKIP_WORDS:
                continue
            if name not in candidates:
                candidates.append(name)
        if len(candidates) != 1:
            continue
        name = candidates[0]
        host.yoga_numbers = sorted(set(host.yoga_numbers) | {gap})
        host.names = list(host.names) + [name]
        recovered.append(
            {
                "yoga_no": gap,
                "name": name,
                "host_section": host.title,
                "host_pdf_page": host.start_pdf_page,
                "reason": "heading absent from source; yoga named inside neighbouring section",
            }
        )
    return recovered


def load_json(path: Path):
    return json.loads(path.read_text(encoding="utf-8"))


def dump_json(path: Path, payload) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(payload, indent=2, ensure_ascii=False) + "\n", encoding="utf-8"
    )


def dump_jsonl(path: Path, rows) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        for row in rows:
            handle.write(json.dumps(row, ensure_ascii=False) + "\n")
