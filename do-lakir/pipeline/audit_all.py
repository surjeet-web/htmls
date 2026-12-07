"""Run every applicable audit across every book in knowledge/.

The books in this repository are not the same kind of artefact, so "audit them all" cannot
mean one check everywhere:

- a **claims** book has `rules.json`, so `council_feed` turns it into claims and the
  council's deterministic `shape` auditor reads them. That auditor lives in the workspace
  package, so it is invoked through `council/tools/shape_audit.py` rather than copied here:
  two implementations of the same rules would drift and the report would depend on which
  one ran.
- a **translation** book has `ta/` and `en/` and no claims at all. `translation_audit`
  checks the invariants that survive translation: page coverage and disclosure.

A book with neither is reported as unclassifiable instead of being skipped quietly.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from council_feed import claims_from_corpus  # noqa: E402
from translation_audit import audit as translation_audit  # noqa: E402
from translation_audit import render as render_translation  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
COUNCIL = ROOT / "council"
SHAPE_TOOL = COUNCIL / "tools" / "shape_audit.py"


def classify(book_dir: Path) -> str:
    if (book_dir / "rules.json").exists():
        return "claims"
    if (book_dir / "ta" / "ocr_transcript.md").exists() and (book_dir / "en").is_dir():
        return "translation"
    return "unknown"


def claims_audit(book_dir: Path, timeout: int = 600) -> dict:
    payload = json.loads((book_dir / "rules.json").read_text(encoding="utf-8"))
    claims, summary = claims_from_corpus(payload)
    if not claims:
        return {"claims": 0, "findings": 0, "by_reason": {}, "examples": [],
                "error": "this corpus produced no claims to audit", "feed": summary}

    if not SHAPE_TOOL.exists():
        return {"claims": len(claims), "findings": None,
                "error": "council tooling is absent, so the shape rules were not run",
                "feed": summary}

    work = book_dir / ".claims-for-audit.json"
    work.write_text(json.dumps({"claims": claims}, ensure_ascii=False), encoding="utf-8")
    try:
        completed = subprocess.run(
            ["bash", "tools/uv.sh", "run", "--all-packages", "python",
             str(SHAPE_TOOL.relative_to(COUNCIL)), str(work)],
            cwd=COUNCIL, capture_output=True, text=True, timeout=timeout)
    finally:
        work.unlink(missing_ok=True)

    if completed.returncode != 0:
        return {"claims": len(claims), "findings": None, "feed": summary,
                "error": f"the shape auditor did not run: {completed.stderr.strip()[:300]}"}

    try:
        result = json.loads(completed.stdout)
    except json.JSONDecodeError:
        return {"claims": len(claims), "findings": None, "feed": summary,
                "error": f"unreadable auditor output: {completed.stdout[:200]}"}
    result["feed"] = summary
    return result


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, default=ROOT / "knowledge")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()

    report = {}
    for book_dir in sorted(path for path in args.knowledge.iterdir() if path.is_dir()):
        kind = classify(book_dir)
        if kind == "claims":
            report[book_dir.name] = {"kind": kind, "result": claims_audit(book_dir)}
        elif kind == "translation":
            report[book_dir.name] = {"kind": kind, "result": translation_audit(book_dir)}
        else:
            report[book_dir.name] = {"kind": kind, "result": None}

    if args.json:
        print(json.dumps(report, indent=2))
        return

    total_claims = total_findings = 0
    for name, entry in report.items():
        if entry["kind"] == "unknown":
            print(f"## {name}: unclassifiable (no rules.json, no ta/ + en/)\n")
            continue
        print(f"## {name} ({entry['kind']})")
        result = entry["result"]
        if entry["kind"] == "translation":
            print(render_translation(result))
        else:
            feed = result.get("feed") or {}
            print(f"  claims emitted                    {result.get('claims')}")
            print(f"  rules skipped at the feed         {feed.get('rules_skipped')}")
            if result.get("error"):
                print(f"  NOT AUDITED: {result['error']}")
            else:
                print(f"  findings                          {result.get('findings')}")
                for reason, count in sorted((result.get("by_reason") or {}).items()):
                    print(f"      {count:4d}  {reason}")
                total_claims += result.get("claims") or 0
                total_findings += result.get("findings") or 0
        print()

    print(f"claims audited {total_claims}, findings {total_findings}")


if __name__ == "__main__":
    main()
