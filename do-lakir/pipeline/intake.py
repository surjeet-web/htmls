"""Book intake: decide what kind of book this is before extracting anything.

Adding a book used to mean knowing in advance which of the three extractors applied. This
module answers that from the file itself, and says plainly which routes this repository can
run unattended and which it cannot.

Two independent questions, measured rather than assumed:

1. **Does the PDF carry a text layer?** No PDF library is available here, so the file is
   read as bytes and its object markers counted. Font objects inside compressed object
   streams are only visible after inflating those streams, which is why the raw scan alone
   undercounts them.
2. **If there is text, what shape is it?** Label density separates a book that tags every
   record (`Definition:` / `Results:`) from one that states claims in prose, and
   interpretive-verb density separates both from a book that is neither.

The thresholds below are not guesses. Measured on the three books this repository holds:

    book                labels/1k   verbs/1k   digit ratio   latin ratio
    300 combinations          2.4        0.9          0.03          0.70
    1897 Tamil manual         0.0        0.0          0.15          0.01
    face and palm (2021)      0.1        9.9          0.01          0.78

Label density differs by a factor of 24 and verb density by a factor of 11 between the
books that are separated, so the cut points sit in wide empty intervals rather than on a
knife edge.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

PAGE_MARKER = re.compile(r"^--- Page (\d+) ---$", re.M)

LABEL = re.compile(
    r"^\s*(?:\*\*)?(?:Definition|Results?|Remarks?|Note|Notes)\b\s*:?", re.I | re.M)
INTERPRETIVE = re.compile(
    r"\b(?:means|indicates|suggests|denotes|signifies|reveals|represents|shows|"
    r"points\s+to|stands\s+for)\b", re.I)

LABELLED_THRESHOLD = 1.0
PROSE_THRESHOLD = 3.0
LATIN_THRESHOLD = 0.30

MAX_STREAMS = 4000
MAX_INFLATED_BYTES = 256 * 1024 * 1024

ROUTES = ("awaiting-text", "translation", "labelled-records", "prose-claims", "chunks-only")


def inflated_streams(raw: bytes) -> list[bytes]:
    """Every stream in the file that inflates, so object markers inside them are visible."""
    out: list[bytes] = []
    total = 0
    for match in re.finditer(rb"stream\r?\n", raw):
        start = match.end()
        end = raw.find(b"endstream", start)
        if end <= start:
            continue
        try:
            blob = zlib.decompress(raw[start:end])
        except zlib.error:
            continue
        out.append(blob)
        total += len(blob)
        if len(out) >= MAX_STREAMS or total >= MAX_INFLATED_BYTES:
            break
    return out


def probe_pdf(path: Path) -> dict:
    """What the bytes say about the file, without trusting any PDF library."""
    raw = path.read_bytes()
    searchable = raw + b"".join(inflated_streams(raw))

    page_objects = len(re.findall(rb"/Type\s*/Page[^s]", searchable))
    counts = [int(value) for value in re.findall(rb"/Count\s+(\d+)", searchable)]
    fonts = len(re.findall(rb"/Type\s*/Font", searchable))
    tounicode = len(re.findall(rb"/ToUnicode", searchable))
    images = len(re.findall(rb"/Subtype\s*/Image", searchable))
    encrypted = bool(re.search(rb"/Encrypt\s", searchable))

    if fonts == 0:
        verdict = "scanned"
    elif images >= max(1, page_objects) and tounicode == 0:
        verdict = "text-layer-with-a-page-image"
    else:
        verdict = "text-layer"

    return {
        "path": str(path),
        "bytes": len(raw),
        "pages_declared": max(counts) if counts else None,
        "page_objects": page_objects,
        "font_objects": fonts,
        "to_unicode_maps": tounicode,
        "image_objects": images,
        "encrypted": encrypted,
        "verdict": verdict,
        "page_count_agrees": (max(counts) == page_objects) if counts else None,
    }


def transcript_stats(text: str) -> dict:
    words = max(1, len(text.split()))
    pages = len(PAGE_MARKER.findall(text))
    letters = [char for char in text if char.isalpha()]
    latin = sum(1 for char in letters if char.isascii()) / max(1, len(letters))
    return {
        "words": len(text.split()),
        "pages": pages,
        "labels_per_1k_words": round(len(LABEL.findall(text)) * 1000 / words, 2),
        "interpretive_verbs_per_1k_words": round(
            len(INTERPRETIVE.findall(text)) * 1000 / words, 2),
        "digit_ratio": round(sum(char.isdigit() for char in text) / max(1, len(text)), 3),
        "latin_letter_ratio": round(latin, 3),
    }


def classify_route(probe: dict | None, stats: dict | None, text_extractor: bool) -> dict:
    """One route from a closed vocabulary, with the reason it was chosen."""
    if stats is None:
        if probe and probe["verdict"] == "scanned":
            return {
                "route": "awaiting-text",
                "reason": ("no font objects, so the pages are images and nothing can be "
                           "read until the file is OCR'd"),
                "runnable_here": False,
                "runner": None,
            }
        return {
            "route": "awaiting-text",
            "reason": ("a text layer exists but no transcript was supplied and no PDF text "
                       "extractor is installed" if not text_extractor
                       else "a text layer exists but no transcript was supplied"),
            "runnable_here": False,
            "runner": None,
        }

    if stats["latin_letter_ratio"] < LATIN_THRESHOLD:
        return {
            "route": "translation",
            "reason": (f"only {stats['latin_letter_ratio']:.2f} of letters are Latin, so the "
                       "text has to be translated before any claim can be read"),
            "runnable_here": False,
            "runner": "pipeline/translate.py",
        }

    if stats["labels_per_1k_words"] >= LABELLED_THRESHOLD:
        return {
            "route": "labelled-records",
            "reason": (f"{stats['labels_per_1k_words']} record labels per 1k words, so the "
                       "book tags each rule"),
            "runnable_here": False,
            "runner": "pipeline/extract_rules.py",
            "caveat": ("extract_rules.py is specific to the 300-yoga structure it was "
                       "written for: it keys on yoga numbers and expects 300 of them. A "
                       "different labelled book needs its own profile."),
        }

    if stats["interpretive_verbs_per_1k_words"] >= PROSE_THRESHOLD:
        return {
            "route": "prose-claims",
            "reason": (f"{stats['interpretive_verbs_per_1k_words']} interpretive verbs per "
                       "1k words, so the book states claims in prose"),
            "runnable_here": True,
            "runner": "pipeline/claim_extract.py",
        }

    return {
        "route": "chunks-only",
        "reason": (f"{stats['labels_per_1k_words']} labels and "
                   f"{stats['interpretive_verbs_per_1k_words']} interpretive verbs per 1k "
                   "words, so neither extractor has a signal to work on"),
        "runnable_here": False,
        "runner": None,
    }


def text_extractor_installed() -> bool:
    for name in ("fitz", "pypdf", "PyPDF2"):
        try:
            __import__(name)
        except ImportError:
            continue
        return True
    return False


def build_report(pdf: Path | None, transcript: Path | None) -> dict:
    probe = probe_pdf(pdf) if pdf else None
    stats = None
    if transcript:
        stats = transcript_stats(transcript.read_text(encoding="utf-8", errors="replace"))
    has_extractor = text_extractor_installed()
    route = classify_route(probe, stats, has_extractor)
    return {
        "pdf": probe,
        "transcript": stats,
        "text_extractor_installed": has_extractor,
        "route": route,
    }


def render_report(report: dict) -> str:
    probe = report["pdf"]
    stats = report["transcript"]
    route = report["route"]
    lines = ["# Book intake", ""]

    if probe:
        lines += ["## The file", "", "| Property | Value |", "| --- | --- |"]
        rows = [
            ("Bytes", probe["bytes"]),
            ("Verdict", probe["verdict"]),
            ("Pages declared by the file", probe["pages_declared"]),
            ("Page objects found", probe["page_objects"]),
            ("Font objects", probe["font_objects"]),
            ("ToUnicode maps", probe["to_unicode_maps"]),
            ("Image objects", probe["image_objects"]),
            ("Encrypted", probe["encrypted"]),
        ]
        for name, value in rows:
            lines.append(f"| {name} | {value if value is not None else 'not stated'} |")
        lines.append("")
        if probe["page_count_agrees"] is False:
            lines += [
                f"The file disagrees with itself: it declares "
                f"{probe['pages_declared']} pages and contains "
                f"{probe['page_objects']} page objects. Both numbers are reported rather "
                "than one being chosen.",
                "",
            ]
        if probe["encrypted"]:
            lines += ["The file is encrypted. Nothing downstream can read it until that "
                      "is removed.", ""]

    if stats:
        lines += ["## The text", "", "| Metric | Value |", "| --- | --- |"]
        for name, key in (("Words", "words"), ("Page markers", "pages"),
                          ("Record labels per 1k words", "labels_per_1k_words"),
                          ("Interpretive verbs per 1k words",
                           "interpretive_verbs_per_1k_words"),
                          ("Digit ratio", "digit_ratio"),
                          ("Latin letter ratio", "latin_letter_ratio")):
            lines.append(f"| {name} | {stats[key]} |")
        lines.append("")

    lines += [
        "## Route",
        "",
        f"**{route['route']}** — {route['reason']}.",
        "",
        f"- Runs unattended here: **{'yes' if route['runnable_here'] else 'no'}**",
        f"- Runner: {route['runner'] or 'none'}",
    ]
    if route.get("caveat"):
        lines.append(f"- Caveat: {route['caveat']}")
    lines.append("")

    if stats is None:
        lines += [
            "## What to do next",
            "",
            "Produce a transcript and run this again with `--transcript`. The transcript is "
            "one block per page, each headed `--- Page N ---`; every downstream citation "
            "addresses that number, so the marking has to be right.",
            "",
        ]
    return "\n".join(lines)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pdf", type=Path, help="the book, probed for a text layer")
    parser.add_argument("--transcript", type=Path, help="page-marked text of the book")
    parser.add_argument("--json", action="store_true", help="print the report as JSON")
    parser.add_argument("--report", type=Path, help="write the report to this path")
    args = parser.parse_args()

    if not args.pdf and not args.transcript:
        parser.error("give --pdf, --transcript, or both")

    report = build_report(args.pdf, args.transcript)
    rendered = render_report(report)

    if args.json:
        print(json.dumps(report, indent=2))
    else:
        print(rendered)
    if args.report:
        args.report.write_text(rendered, encoding="utf-8")


if __name__ == "__main__":
    main()
