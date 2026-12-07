"""Query-time meeting point: computed chart plus cited book knowledge.

This is the only place in the system where the two datasets touch. Nothing is written
back into either: the chart is read from the personal store, the rules are read from the
knowledge directories, and the join exists for the length of one answer.

The ordering matters. The chart is computed first and independently; the binder then says
which rule conditions the chart satisfies, leaves open, or contradicts; only what survives
that is shown to the model, with its citation. A question the corpus cannot answer — a
transit question, a Western or BaZi question — is refused with a reason rather than
answered from the nearest-looking yoga.
"""

from __future__ import annotations

import json
from pathlib import Path

from calc import chart as chart_module
from personal import bind as bind_module
from pipeline import llm as llm_module
from search import query as search_module

SUPPORTED_TRADITIONS = ("vedic",)
UNAVAILABLE_TRADITIONS = {
    "western": "no Western book has been ingested; the knowledge engine holds only Vedic "
               "sources, so a Western reading would be invented",
    "bazi": "no BaZi source has been ingested",
    "numerology": "no numerology source has been ingested",
}

TRANSIT_HINTS = ("transit", "transits", "gochar", "this month", "this week", "right now",
                 "currently", "today", "next year", "coming year")

MAX_EVIDENCE = 12
MAX_CONTRADICTED = 4


def knowledge_dirs(root: Path | str) -> list[Path]:
    base = Path(root)
    if (base / "rules.json").exists():
        return [base]
    return sorted(p.parent for p in base.glob("*/rules.json"))


def _rule_text(rule: dict) -> str:
    """Searchable text for a rule record or a binder report (which flattens interpretation)."""
    interpretation = rule.get("interpretation")
    if isinstance(interpretation, dict):
        result_text = interpretation.get("result_text") or ""
    else:
        result_text = interpretation or ""
    parts = [
        rule.get("name") or "",
        rule.get("definition") or "",
        result_text,
        " ".join(rule.get("category") or []),
        " ".join(bind_module.flatten_subjects(rule.get("subjects"))),
        (rule.get("source") or {}).get("section_title") or "",
        (rule.get("remarks") or "")[:400],
    ]
    return " ".join(parts)


def chart_summary(chart: dict) -> dict:
    positions = chart["positions"]
    return {
        "lagna": f"{chart['lagna']['rashi']} {chart['lagna']['dms']}",
        "moon": f"{positions['Moon']['rashi']} {positions['Moon']['nakshatra']} pada {positions['Moon']['pada']}",
        "sun": f"{positions['Sun']['rashi']} {positions['Sun']['dms']}",
        "house_of": {name: data["house"] for name, data in positions.items()},
        "rashi": {name: data["rashi"] for name, data in positions.items()},
        "nakshatra": {name: data["nakshatra"] for name, data in positions.items()},
        "dignity": {name: data["dignity"] for name, data in positions.items()},
        "retrograde": [name for name, data in positions.items() if data.get("retrograde")],
        "panchanga": {
            "tithi": chart["panchanga"]["tithi"]["name"],
            "yoga": chart["panchanga"]["yoga"]["name"],
            "vara": chart["panchanga"]["vara"]["name"],
        },
        "dasha_balance_years": chart["dasha"]["balance_years"],
        "dasha_nakshatra": chart["dasha"]["nakshatra"],
    }


class ContextBuilder:
    def __init__(self, knowledge_root: Path | str, store=None):
        self.dirs = knowledge_dirs(knowledge_root)
        if not self.dirs:
            raise FileNotFoundError(f"no rules.json under {knowledge_root!r}")
        self.binders = [(directory.name, bind_module.Binder(directory)) for directory in self.dirs]
        self.store = store

    def chart_for(self, profile_id: str, *, as_of: str | None = None,
                  recompute: bool = False) -> dict:
        """Return ``{chart, chart_id, source, note}``, recomputing only when it must."""
        if self.store is None:
            raise ValueError("no personal store attached")
        if not recompute and as_of is None:
            cached = self.store.get_chart(profile_id)
            if isinstance(cached, dict) and not cached.get("__stale__"):
                return {"chart": cached, "chart_id": None, "source": "cache", "note": None}

            if isinstance(cached, dict) and cached.get("__stale__"):
                note = ("the cached chart was stale (the birth record changed after it was "
                        "computed), so it was recomputed from the current record")
            else:
                note = None
        else:
            note = None

        birth = self.store.birth_record(profile_id)
        built = chart_module.build_chart(birth, as_of=as_of)
        chart_id = self.store.save_chart(profile_id, built)
        return {"chart": built, "chart_id": chart_id, "source": "computed", "note": note}

    def build(self, chart: dict, question: str, *, tradition: str = "vedic",
              as_of: str | None = None, top: int = MAX_EVIDENCE) -> dict:
        if tradition not in SUPPORTED_TRADITIONS:
            reason = UNAVAILABLE_TRADITIONS.get(
                tradition, f"tradition {tradition!r} is not supported by the ingested corpus")
            return {"refused": True, "tradition": tradition, "reason": reason,
                    "supported_traditions": list(SUPPORTED_TRADITIONS),
                    "evidence": [], "limitations": [reason]}

        facts = chart_module.facts(chart)
        frames = {"rasi": facts, "navamsa": chart_module.facts(chart, "navamsa")}
        reports = []
        for label, binder in self.binders:
            for report in binder.bind_all(facts, frames):
                report["book"] = label
                reports.append(report)

        coverage = bind_module.coverage(reports)
        tokens = search_module.tokenise(question or "")
        ranked = self._rank(reports, tokens)

        limitations = []
        asked_transit = any(hint in (question or "").lower() for hint in TRANSIT_HINTS)
        if asked_transit:
            limitations.append(
                "The ingested corpus is a collection of natal combinations. It says nothing "
                "about transits, so a question about the current month cannot be answered "
                "from these sources even though transit data is computed below."
            )
        if coverage["verdicts"].get("unevaluable"):
            limitations.append(
                f"{coverage['verdicts']['unevaluable']} of {coverage['rules']} rules could not be "
                "tested against this chart: their extracted conditions are prose, or name a "
                "house lord without saying where it must sit. Silence about a yoga is not "
                "evidence that it is absent."
            )
        if any(w.startswith(tuple(chart["positions"])) for w in chart["accuracy"]["warnings"]):
            limitations.append(
                "Some planetary positions sit within the calculation's error bar of a rāśi, "
                "nakshatra or pada boundary; those assignments are flagged in "
                "chart.accuracy.warnings and must not be read as settled."
            )

        evidence = []
        for rank, report in enumerate(ranked[:top], start=1):
            source = report.get("source") or {}
            evidence.append({
                "n": rank,
                "book": report.get("book"),
                "name": report.get("name"),
                "verdict": report["verdict"],
                "verdict_reason": report["reason"],
                "citation": source.get("citation")
                            or f"{(source.get('title') or 'unknown')} - PDF p.{source.get('pdf_page')}",
                "pdf_page": source.get("pdf_page"),
                "definition_quote": source.get("definition_quote"),
                "results_quote": source.get("results_quote"),
                "exceptions": report.get("exceptions"),
                "conditions": [
                    {"kind": c["kind"], "status": c["status"], "detail": c["detail"]}
                    for c in report["conditions"]
                ],
                "confidence": report.get("confidence"),
            })

        pack = {
            "question": question,
            "tradition": tradition,
            "as_of": as_of,
            "chart": chart_summary(chart),
            "transits": (chart.get("transits") or {}).get("positions") if as_of else None,
            "current_periods": (chart.get("transits") or {}).get("current_periods") if as_of else None,
            "coverage": coverage,
            "evidence": evidence,
            "limitations": limitations,
            "binding_note": (
                "A verdict of conditions_satisfied means the conditions as extracted hold for "
                "this chart. It does not certify that the book's yoga is present: where the "
                "quoted definition names a planet that no extracted condition tests, the rule "
                "is reported as conditions_partial instead. Benefic and malefic are not "
                "modelled — a condition saying 'benefics' is evaluated as any planet — and "
                "Rahu/Ketu are counted as occupants. Read the definition quote against the "
                "chart before relying on any verdict."
            ),
        }
        return pack

    def _rank(self, reports: list[dict], tokens: list[str]) -> list[dict]:
        """Chart-matching rules first, then rules the chart contradicts.

        A rule whose conditions are unmet is still informative — "the conditions for this
        yoga are not met" is a finding, not a silence — so the most question-relevant
        unmet rules follow the matched ones, clearly labelled and capped.
        """
        usable = [r for r in reports
                  if r["verdict"] in ("conditions_satisfied", "conditions_partial")]
        contradicted = [r for r in reports if r["verdict"] == "conditions_unmet"]

        if not tokens:
            usable.sort(key=lambda r: (r["verdict"] != "conditions_satisfied",
                                       -(r.get("confidence") or 0)))
            return usable

        def scored(pool: list[dict]) -> list[tuple[float, dict]]:
            documents = [search_module.tokenise(_rule_text(r)) for r in pool]
            scores = search_module.bm25(documents, tokens) if documents else []
            pairs = [(scores[i], pool[i]) for i in range(len(pool)) if scores[i] > 0.0]
            return sorted(pairs, key=lambda pair: pair[0], reverse=True)

        matched = scored(usable)
        unmatched = scored(contradicted)[:MAX_CONTRADICTED]
        return [rule for _, rule in matched] + [rule for _, rule in unmatched]

    def prompt(self, pack: dict) -> list[dict]:
        lines = [
            "COMPUTED CHART (deterministic, not quoted from any book):",
            json.dumps(pack["chart"], ensure_ascii=False, indent=1),
        ]
        if pack.get("transits"):
            lines.append("TRANSIT POSITIONS AT as_of (computed):")
            lines.append(json.dumps(pack["transits"], ensure_ascii=False))
        if pack.get("current_periods"):
            lines.append("CURRENT PERIODS (computed):")
            lines.append(json.dumps(pack["current_periods"], ensure_ascii=False))
        lines.append("")
        lines.append("EVIDENCE (quoted from books; cite by number):")
        for record in pack["evidence"]:
            lines.append(f"[{record['n']}] {record['name']} ({record['verdict']}) — {record['citation']}")
            if record.get("definition_quote"):
                lines.append(f"    definition: {record['definition_quote']}")
            if record.get("results_quote"):
                lines.append(f"    results: {record['results_quote']}")
            if record.get("exceptions"):
                lines.append(f"    exceptions/cancellation: {record['exceptions']}")
            for condition in record["conditions"]:
                lines.append(f"    condition {condition['kind']}: {condition['status']} — {condition['detail']}")
        if not pack["evidence"]:
            lines.append("(none: no ingested rule both matched this chart and the question)")
        lines.append("")
        lines.append("LIMITATIONS TO STATE:")
        for item in pack["limitations"]:
            lines.append(f"- {item}")
        lines.append("")
        lines.append(f"QUESTION: {pack['question']}")
        return [
            {"role": "system", "content": llm_module.ANSWER_SYSTEM_PROMPT},
            {"role": "user", "content": "\n".join(lines)},
        ]

    def answer(self, pack: dict) -> tuple[str | None, str | None]:
        """Interpreted answer, or (None, reason) when no provider is configured."""
        if pack.get("refused"):
            return None, pack["reason"]
        if not llm_module.available():
            return None, ("no LLM provider configured (set LLM_API_KEY); the evidence pack "
                          "below is the complete answer the system can stand behind")
        text = llm_module.chat(self.prompt(pack))
        if text is None:
            return None, "the provider was configured but the call failed; evidence pack only"
        return text, None


def render_markdown(pack: dict, answer: str | None = None, answer_note: str | None = None) -> str:
    out: list[str] = []
    if pack.get("refused"):
        out.append(f"**Refused.** {pack['reason']}")
        out.append("")
        out.append(f"Supported traditions: {', '.join(pack['supported_traditions'])}")
        return "\n".join(out)

    chart = pack["chart"]
    out.append(f"## Chart — lagna {chart['lagna']}, Moon {chart['moon']}")
    out.append("")
    out.append("| Planet | House | Sign | Nakshatra | Dignity |")
    out.append("| --- | --- | --- | --- | --- |")
    for name, house in chart["house_of"].items():
        out.append(f"| {name} | {house} | {chart['rashi'].get(name, '')} | "
                   f"{chart['nakshatra'].get(name, '')} | {chart['dignity'].get(name) or ''} |")
    out.append("")
    out.append(f"Vāra {chart['panchanga']['vara']}, tithi {chart['panchanga']['tithi']}, "
               f"yoga {chart['panchanga']['yoga']}. Vimśottarī balance at birth "
               f"{chart['dasha_balance_years']} years from {chart['dasha_nakshatra']}.")
    out.append("")

    if answer:
        out.append("## Answer")
        out.append("")
        out.append(answer)
        out.append("")
    elif answer_note:
        out.append(f"> No interpreted answer: {answer_note}.")
        out.append("")

    out.append(f"## Evidence ({len(pack['evidence'])})")
    out.append("")
    if not pack["evidence"]:
        out.append("No ingested rule both matched this chart and the question.")
    for record in pack["evidence"]:
        out.append(f"**[{record['n']}] {record['name']}** — {record['verdict']}  ")
        out.append(f"{record['citation']}  ")
        if record.get("definition_quote"):
            out.append(f"> {record['definition_quote']}")
        for condition in record["conditions"]:
            out.append(f"- {condition['kind']}: **{condition['status']}** — {condition['detail']}")
        if record.get("exceptions"):
            out.append(f"- stated caveat: {record['exceptions'][:300]}")
        out.append("")

    coverage = pack["coverage"]
    out.append("## What the binder could and could not reach")
    out.append("")
    out.append("| Verdict | Rules |")
    out.append("| --- | --- |")
    for verdict, count in sorted(coverage["verdicts"].items(), key=lambda kv: -kv[1]):
        out.append(f"| {verdict} | {count} |")
    out.append("")
    for item in pack["limitations"]:
        out.append(f"- {item}")
    out.append("")
    out.append(f"> {pack['binding_note']}")
    return "\n".join(out)
