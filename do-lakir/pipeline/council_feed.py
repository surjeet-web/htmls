"""Turn a knowledge corpus into the request the council expects.

The council audits claims it is given; it never reads a corpus itself. This module is the
bridge, and the bridge is where the corpora differ:

- the prose book stores a claim as `conditions[0].detail` plus `conditions[0].quote`
- the 1947 labelled book stores it as `conditions[0].evidence` and has no `quote` field
  at all, because for that book the evidence sentence *is* the quoted definition

Guessing across those two shapes is how a feed silently starts emitting empty quotes, so
the shape is detected and anything unrecognised is refused rather than defaulted.

A rule with several conditions becomes several claims, one per condition, with the
condition's position appended to the rule id. Collapsing them to the first condition would
quietly audit one part of a rule and report the whole rule as reviewed.

Some corpora store a claim's condition and its quote as one clause, so for those the two
fields come out equal. That is counted once here, as a property of the corpus, rather than
left for the auditor to report per claim: on the 1947 book it fired for all 435 claims at
once, which says nothing about any of them.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

DETAIL_SHAPE = "prose-claims"
EVIDENCE_SHAPE = "labelled-records"


def detect_shape(rule: dict) -> str | None:
    """Which corpus wrote this rule, or None when it is neither known shape.

    The marker is the key itself, not whether the key holds text. A prose claim whose
    quote came out empty is still a prose claim, and saying so produces "condition 1 has no
    readable text" instead of the vaguer "no recognised condition".
    """
    conditions = rule.get("conditions") or []
    if not conditions:
        return None
    first = conditions[0]
    if "detail" in first:
        return DETAIL_SHAPE
    if "evidence" in first:
        return EVIDENCE_SHAPE
    return None


def condition_text(rule: dict, condition: dict, shape: str) -> str:
    if shape == DETAIL_SHAPE:
        return (condition.get("detail") or "").strip()
    return (condition.get("evidence") or "").strip()


def quote_text(rule: dict, condition: dict, shape: str) -> str:
    if shape == DETAIL_SHAPE:
        return (condition.get("quote") or "").strip()
    return (condition.get("evidence") or "").strip()


def feature_text(rule: dict, condition: dict, shape: str) -> str:
    if shape == DETAIL_SHAPE:
        return (condition.get("feature") or rule.get("name") or "").strip()
    subjects = rule.get("subjects") or []
    return str(subjects[0]).strip() if subjects else (rule.get("name") or "").strip()


def result_text(rule: dict) -> str:
    interpretation = rule.get("interpretation") or {}
    return (interpretation.get("result_text") or "").strip()


def page_number(rule: dict) -> int:
    source = rule.get("source") or {}
    value = source.get("pdf_page")
    return value if isinstance(value, int) else 0


def claims_from_corpus(payload: dict) -> tuple[list[dict], dict]:
    """Claims in the council's shape, plus an account of what was left out and why."""
    rules = payload.get("rules") or []
    claims: list[dict] = []
    skipped: list[dict] = []
    shapes: dict[str, int] = {}

    for rule in rules:
        shape = detect_shape(rule)
        if shape is None:
            skipped.append({"rule_id": rule.get("rule_id"), "why": "no recognised condition"})
            continue
        shapes[shape] = shapes.get(shape, 0) + 1
        conditions = rule.get("conditions") or []
        multiple = len(conditions) > 1
        for index, condition in enumerate(conditions, start=1):
            condition_body = condition_text(rule, condition, shape)
            quote_body = quote_text(rule, condition, shape)
            result = result_text(rule)
            if not condition_body or not quote_body:
                skipped.append({"rule_id": rule.get("rule_id"),
                                "why": f"condition {index} has no readable text"})
                continue
            if not result:
                skipped.append({"rule_id": rule.get("rule_id"),
                                "why": f"condition {index} has no result"})
                continue
            rule_id = f"{rule.get('rule_id')}#{index}" if multiple else str(rule.get("rule_id"))
            claims.append({
                "rule_id": rule_id,
                "feature": feature_text(rule, condition, shape),
                "condition": condition_body,
                "result": result,
                "quote": quote_body,
                "page": page_number(rule),
            })

    same_field = sum(1 for claim in claims
                     if claim["condition"].lower() == claim["quote"].lower())

    return claims, {
        "rules_in_corpus": len(rules),
        "shapes_seen": shapes,
        "claims_emitted": len(claims),
        "rules_skipped": len(skipped),
        "claims_where_condition_is_the_quote": same_field,
        "skipped": skipped[:20],
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--knowledge", type=Path, required=True,
                        help="a knowledge/<book> directory holding rules.json")
    parser.add_argument("--out", type=Path, required=True, help="where to write the request")
    args = parser.parse_args()

    rules_path = args.knowledge / "rules.json"
    if not rules_path.exists():
        raise SystemExit(f"no rules.json in {args.knowledge}")

    claims, summary = claims_from_corpus(json.loads(rules_path.read_text(encoding="utf-8")))
    if not claims:
        raise SystemExit("no claim in this corpus has a recognised shape; refusing to write "
                         "an empty request")

    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps({"claims": claims}, ensure_ascii=False, indent=1) + "\n",
                        encoding="utf-8")

    print(f"rules            {summary['rules_in_corpus']}")
    print(f"shapes           {summary['shapes_seen']}")
    print(f"claims emitted   {summary['claims_emitted']}")
    print(f"rules skipped    {summary['rules_skipped']}")
    print(f"condition==quote {summary['claims_where_condition_is_the_quote']}"
          "  (a property of this corpus, not a fault in each claim)")
    for item in summary["skipped"]:
        print(f"  - {item['rule_id']}: {item['why']}", file=sys.stderr)
    print(f"out              {args.out}")


if __name__ == "__main__":
    main()
