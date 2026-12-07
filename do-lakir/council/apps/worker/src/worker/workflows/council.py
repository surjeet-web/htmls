"""The Do Lakir Council: several auditors read the same claims, then one adjudicates.

A single pass over a corpus finds only what it was built to look for. This workflow runs
independent auditors over the same claim records, each looking for one kind of fault:

- ``audit_shape`` is deterministic and uses no model. Whether a result field is empty, or
  whether a result was cut mid-phrase, is a fact about the data. Asking a model to
  establish a fact invites it to be creative about one.

A claim whose condition equals its quote is *not* checked here. One corpus stores those
two as a single clause, so the first version reported it for all 435 of that book's claims
— a property of how a corpus writes a claim, not a fault in one. It belongs to whoever
produces the claims, and the feed reports it once per corpus.
- ``audit_meaning`` asks a model whether an extracted condition and result actually say
  what the quoted sentence says.
- ``audit_contradictions`` asks a model whether two claims about the same feature assert
  incompatible things.

Then ``adjudicate`` is the council's check on itself: it sees every finding and may strike
one out. Over-eager auditors are the failure mode here, so struck findings are reported
rather than quietly dropped, and a finding the adjudicator never ruled on is kept, not
lost.

The workflow reads claims from its input and touches nothing else: no corpus path, no
database, no page text. The same code therefore runs identically locally and in a
deployment.
"""

from __future__ import annotations

import asyncio
import json
import re
from datetime import timedelta
from typing import Literal, get_origin

import mistralai.workflows as workflows
from mistralai.workflows.plugins.mistralai import (
    ChatCompletionRequest,
    UserMessage,
    mistralai_chat_complete,
)
from pydantic import BaseModel, Field

MODEL = "mistral-large-latest"
BATCH_SIZE = 20
MIN_GROUP_FOR_CONTRADICTION = 2
MAX_FINDINGS_TO_ADJUDICATE = 60
ADJUDICATION_BATCH = 30
MAX_CLAIMS = 200

FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)

Severity = Literal["defect", "warning", "note"]

TRAILING_FUNCTION_WORDS = frozenset({
    "with", "for", "of", "to", "and", "but", "that", "which", "who", "from", "into",
    "in", "on", "at", "by", "as", "or", "the", "a", "an", "his", "her", "their",
})


class Claim(BaseModel):
    """One extracted claim, in the shape both extractors write."""

    rule_id: str
    feature: str
    condition: str
    result: str
    quote: str
    page: int


class CouncilInput(BaseModel):
    claims: list[Claim] = Field(min_length=1, max_length=MAX_CLAIMS)


class Finding(BaseModel):
    rule_id: str
    auditor: str
    severity: Severity
    reason: str


class Adjudication(BaseModel):
    rule_id: str
    auditor: str
    uphold: bool
    reason: str


class AdjudicationReport(BaseModel):
    items: list[Adjudication]


class MeaningVerdict(BaseModel):
    rule_id: str
    faithful: bool
    reason: str


class MeaningReport(BaseModel):
    verdicts: list[MeaningVerdict]


class ContradictionPair(BaseModel):
    rule_id: str
    other_rule_id: str
    reason: str


class ContradictionReport(BaseModel):
    pairs: list[ContradictionPair]


class CouncilOutput(BaseModel):
    claims_reviewed: int
    auditors_run: list[str]
    findings: list[Finding]
    struck: list[Adjudication]
    unadjudicated: int
    adjudicator_omissions: int
    adjudication_skipped_reason: str | None = None


def content_text(message) -> str:
    """The answer as text, whichever shape the model returned.

    A reasoning model answers with a list of content chunks rather than a string: a
    `ThinkChunk` holding its reasoning and a `TextChunk` holding the answer. Stringifying
    that list yields its repr, so a JSON parser sees `[ThinkChunk(thinking=[...` and every
    model-backed activity dies. Only `text` is taken, so reasoning is not mistaken for
    output.
    """
    content = getattr(message, "content", None)
    if isinstance(content, str):
        return content
    parts: list[str] = []
    for chunk in content or []:
        text = getattr(chunk, "text", None)
        if isinstance(text, str):
            parts.append(text)
    return "".join(parts)


def json_values(text: str) -> list:
    """Every top-level JSON value in a reply, in order.

    Assuming one object and slicing from the first `{` to the last `}` fails the moment a
    model answers with one object per claim instead of a single object holding them: the
    slice then contains two objects and the parser reports trailing characters. Decoding
    each value in turn accepts both shapes and still refuses a reply with no JSON at all.
    """
    fenced = FENCE.search(text or "")
    if fenced:
        text = fenced.group(1)
    decoder = json.JSONDecoder()
    values: list = []
    index = 0
    while index < len(text):
        start = text.find("{", index)
        array = text.find("[", index)
        if start == -1 and array == -1:
            break
        start = start if start != -1 else len(text)
        array = array if array != -1 else len(text)
        origin = min(start, array)
        try:
            value, end = decoder.raw_decode(text[origin:])
        except json.JSONDecodeError:
            index = origin + 1
            continue
        values.append(value)
        index = origin + end
    return values


def sole_list_field(model_class) -> str | None:
    """The one field of a report that holds a list, if it has exactly one."""
    names = [
        name for name, field in model_class.model_fields.items()
        if get_origin(field.annotation) is list
    ]
    return names[0] if len(names) == 1 else None


def merge_values(values: list, model_class=None) -> dict:
    """Fold several replies into one payload, concatenating the list fields they share.

    Four shapes are accepted. One object holding the whole list is passed through. Several
    objects sharing that list field are joined. Entries that hold no list at all — one
    object per item, or a bare array of items — are collected under the report's single
    list field. A reply that is literally empty, `[]` or `{}`, means the auditor found
    nothing and becomes an empty list field.

    Folding scalar keys alone would keep only the first entry, so an entry that cannot be
    placed is refused rather than dropped: the report fails validation and names the
    missing field, which is a fault worth seeing.
    """
    entries: list[dict] = []
    saw_empty = False
    for value in values:
        items = value if isinstance(value, list) else [value]
        if not items:
            saw_empty = True
        for entry in items:
            if not isinstance(entry, dict):
                continue
            if entry:
                entries.append(entry)
            else:
                saw_empty = True
    field = sole_list_field(model_class) if model_class is not None else None
    if not entries:
        if field is not None and saw_empty:
            return {field: []}
        return {}
    holds_list = any(isinstance(item, list) for entry in entries for item in entry.values())
    if not holds_list and field is not None:
        return {field: entries}
    merged: dict = {}
    for entry in entries:
        for key, item in entry.items():
            if isinstance(item, list):
                merged.setdefault(key, [])
                if isinstance(merged[key], list):
                    merged[key].extend(item)
            else:
                merged.setdefault(key, item)
    return merged


async def ask(model_class, request: ChatCompletionRequest):
    """One model call, parsed into `model_class`."""
    response = await mistralai_chat_complete(request)
    if not response.choices:
        raise ValueError("the model returned no choices")
    values = json_values(content_text(response.choices[0].message))
    if not values:
        reply = content_text(response.choices[0].message).strip()
        raise ValueError("the model reply held no JSON: " + reply[:200])
    return model_class.model_validate(merge_values(values, model_class))


def batches(items: list, size: int) -> list[list]:
    return [items[index:index + size] for index in range(0, len(items), size)]


def group_by_feature(claims: list[Claim]) -> list[list[Claim]]:
    groups: dict[str, list[Claim]] = {}
    for claim in claims:
        groups.setdefault(claim.feature, []).append(claim)
    return [group for group in groups.values() if len(group) >= MIN_GROUP_FOR_CONTRADICTION]


def claims_payload(claims: list[Claim]) -> str:
    return json.dumps(
        [{"rule_id": claim.rule_id, "feature": claim.feature, "condition": claim.condition,
          "result": claim.result, "quote": claim.quote, "page": claim.page}
         for claim in claims],
        ensure_ascii=False, indent=1)


def ends_on_function_word(text: str) -> bool:
    words = text.strip().rstrip(" .!,;:").split()
    return bool(words) and words[-1].lower() in TRAILING_FUNCTION_WORDS


@workflows.activity(start_to_close_timeout=timedelta(seconds=30))
async def audit_shape(claims: list[Claim]) -> list[Finding]:
    """Mechanical invariants of a claim record. No model involved."""
    found: list[Finding] = []
    for claim in claims:
        result = claim.result.strip()
        condition = claim.condition.strip()
        if not result:
            found.append(Finding(rule_id=claim.rule_id, auditor="shape", severity="defect",
                                 reason="the result is empty"))
        elif len(result.split()) < 2:
            found.append(Finding(rule_id=claim.rule_id, auditor="shape", severity="warning",
                                 reason=f"the result is a single word: {result!r}"))
        elif ends_on_function_word(result):
            found.append(Finding(
                rule_id=claim.rule_id, auditor="shape", severity="defect",
                reason="the result ends on a function word, so it was cut mid-phrase"))
        if not condition:
            found.append(Finding(rule_id=claim.rule_id, auditor="shape", severity="defect",
                                 reason="the condition is empty"))
        if claim.page < 1:
            found.append(Finding(rule_id=claim.rule_id, auditor="shape", severity="defect",
                                 reason=f"page {claim.page} cannot be a page in a book"))
    return found


@workflows.activity(start_to_close_timeout=timedelta(minutes=3),
                    retry_policy_max_attempts=2)
async def audit_meaning(claims: list[Claim]) -> list[Finding]:
    """Does the extraction say what the sentence says?"""
    request = ChatCompletionRequest(
        model=MODEL,
        messages=[UserMessage(content=(
            "You are auditing claims extracted from a book. For each claim you get the "
            "condition and the result that were extracted, and the sentence they came "
            "from.\n\n"
            "Decide whether the condition and result together say what the sentence says. "
            "A claim is faithful when the condition is the circumstance the sentence "
            "describes and the result is what the sentence concludes. It is not faithful "
            "when the condition drops a qualifier the sentence requires, when the result "
            "adds something the sentence does not say, or when the split lands inside a "
            "relative or subordinate clause so that neither part means anything.\n\n"
            "The book often writes elliptically, and a claim that repeats an elliptical "
            "sentence is still faithful. Give one verdict per claim, with faithful=true and "
            "a short reason only when it is not faithful. Do not invent problems.\n\n"
            "Answer with a single JSON object of the form "
            '{\"verdicts\": [{\"rule_id\": ..., \"faithful\": ..., \"reason\": ...}]}. '
            "One object for the whole batch, not one object per claim.\n\n"
            "Claims:\n" + claims_payload(claims)))],
    )
    report = await ask(MeaningReport, request)
    return [
        Finding(rule_id=verdict.rule_id, auditor="meaning", severity="defect",
                reason=verdict.reason or
                "the extraction does not say what the sentence says")
        for verdict in report.verdicts
        if not verdict.faithful
    ]


@workflows.activity(start_to_close_timeout=timedelta(minutes=3),
                    retry_policy_max_attempts=2)
async def audit_contradictions(claims: list[Claim]) -> list[Finding]:
    """Do two claims about the same feature assert incompatible things?"""
    request = ChatCompletionRequest(
        model=MODEL,
        messages=[UserMessage(content=(
            "You are auditing claims extracted from one book. Every claim below is about "
            "the same feature. Find pairs that cannot both be true of the same person at "
            "the same time.\n\n"
            "They contradict when one says a condition produces a result and another says "
            "the same condition produces an incompatible result. They do not contradict "
            "when they describe different conditions, different degrees of the same "
            "feature, or different areas of a person's life. Return no pairs when there "
            "are none: that is a correct and common answer.\n\n"
            "Answer with a single JSON object of the form "
            '{\"pairs\": [{\"rule_id\": ..., \"other_rule_id\": ..., \"reason\": ...}]}. '
            "One object for the whole batch. When there are no pairs, answer "
            '{\"pairs\": []}.\n\n'
            "Claims:\n" + claims_payload(claims)))],
    )
    report = await ask(ContradictionReport, request)
    known = {claim.rule_id for claim in claims}
    found: list[Finding] = []
    for pair in report.pairs:
        if pair.rule_id not in known or pair.other_rule_id not in known:
            continue
        if pair.rule_id == pair.other_rule_id:
            continue
        found.append(Finding(
            rule_id=pair.rule_id, auditor="contradiction", severity="warning",
            reason=f"contradicts {pair.other_rule_id}: {pair.reason}"))
    return found


@workflows.activity(start_to_close_timeout=timedelta(minutes=4),
                    retry_policy_max_attempts=2)
async def adjudicate(findings: list[Finding]) -> list[Adjudication]:
    """The council's check on itself: strike findings that do not hold."""
    payload = json.dumps([finding.model_dump() for finding in findings],
                         ensure_ascii=False, indent=1)
    request = ChatCompletionRequest(
        model=MODEL,
        messages=[UserMessage(content=(
            "Independent auditors reviewed claims extracted from a book and raised the "
            "findings below. You are the adjudicator. For every finding decide whether it "
            "holds, with a one-sentence reason either way.\n\n"
            "Strike a finding when it misreads the claim, when it invents a rule the book "
            "does not state, or when it repeats another finding in substance. Uphold a "
            "finding when the claim really does carry the fault it names. Be willing to "
            "strike: an auditor that is never overruled is not being checked.\n\n"
            "The auditors are not equal in kind. A finding from the shape auditor was read "
            "mechanically from the claim text: that a result ends on a function word, for "
            "instance, is visible in the text itself. Strike one only when it repeats "
            "another finding in substance, never by disputing what the text says — and "
            "quote the result exactly as given before you decide it. A finding from the "
            "meaning or contradiction auditor is a reading of what a sentence means, and "
            "that is what you weigh.\n\n"
            "Answer with a single JSON object of the form "
            '{\"items\": [{\"rule_id\": ..., \"auditor\": ..., \"uphold\": ..., '
            '\"reason\": ...}]}. One object for the whole batch, holding one item for '
            "every finding below.\n\n"
            "Findings:\n" + payload))],
    )
    report = await ask(AdjudicationReport, request)
    raised = {(finding.rule_id, finding.auditor) for finding in findings}
    return [item for item in report.items if (item.rule_id, item.auditor) in raised]


@workflows.workflow.define(name="do_lakir_council")
class DoLakirCouncil:
    """Run independent auditors over one batch of extracted claims."""

    @workflows.workflow.entrypoint
    async def run(self, data: CouncilInput) -> CouncilOutput:
        claims = data.claims
        raised: list[Finding] = []
        auditors: list[str] = ["shape"]

        raised.extend(await audit_shape(claims))

        meaning_runs = await asyncio.gather(
            *[audit_meaning(batch) for batch in batches(claims, BATCH_SIZE)])
        auditors.append("meaning")
        for run in meaning_runs:
            raised.extend(run)

        groups = group_by_feature(claims)
        if groups:
            contradiction_runs = await asyncio.gather(
                *[audit_contradictions(group) for group in groups])
            auditors.append("contradiction")
            for run in contradiction_runs:
                raised.extend(run)

        if not raised:
            return CouncilOutput(
                claims_reviewed=len(claims), auditors_run=auditors, findings=[], struck=[],
                unadjudicated=0, adjudicator_omissions=0,
                adjudication_skipped_reason=(
                    "no auditor raised a finding, so there was nothing to adjudicate"))

        to_adjudicate = raised[:MAX_FINDINGS_TO_ADJUDICATE]
        unadjudicated = raised[MAX_FINDINGS_TO_ADJUDICATE:]

        rulings: list[Adjudication] = []
        for batch in batches(to_adjudicate, ADJUDICATION_BATCH):
            rulings.extend(await adjudicate(batch))

        decided = {(item.rule_id, item.auditor): item.uphold for item in rulings}
        struck = [item for item in rulings if not item.uphold]
        omissions = sum(
            1 for finding in to_adjudicate
            if (finding.rule_id, finding.auditor) not in decided)
        kept = [finding for finding in to_adjudicate
                if decided.get((finding.rule_id, finding.auditor), True)]

        skipped = None
        if unadjudicated:
            skipped = (f"{len(raised)} findings were raised and only {len(to_adjudicate)} "
                       f"could be adjudicated, so {len(unadjudicated)} are reported "
                       "unadjudicated rather than dropped")

        return CouncilOutput(
            claims_reviewed=len(claims),
            auditors_run=auditors,
            findings=kept + unadjudicated,
            struck=struck,
            unadjudicated=len(unadjudicated),
            adjudicator_omissions=omissions,
            adjudication_skipped_reason=skipped,
        )
