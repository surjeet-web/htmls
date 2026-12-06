"""Bind a computed chart to the structured rules, and refuse to over-claim.

The extracted rule records are honest but incomplete: several conditions were recovered
from a single sentence, so a rule may carry one of the three houses it names, may have
lost the "from Jupiter" that made it relative, or may have no structured condition at
all. A binder that ignored that would confidently announce yogas the book never stated
for this chart.

So every condition is evaluated to one of three states — true, false, unknown — and a
rule is only called ``satisfied`` when **every** condition is true and none of them
needed widening. Anything less is reported as ``partial``, ``unmet`` or ``unevaluable``,
with the reason attached. The counts are published so the reader can see how much of the
corpus the binder could actually reach.

Two recoveries are made, both from the verbatim ``evidence`` quote that the extractor
stored alongside each condition, never from guesswork:

* a **reference** the structured record dropped — "the 12th from Jupiter" carries a
  sense that "house 12" does not;
* a **second or third house** the sentence lists but the record captured only once.

Both are marked ``from_evidence`` on the condition result.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

PLANETS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn", "Rahu", "Ketu")

PLANET_RE = re.compile(
    r"\b(Sun|Moon|Mars|Mercury|Jupiter|Venus|Saturn|Rahu|Rahu|Ketu|Kethu|Sani|Sukra|Sukran|Guru)\b",
    re.IGNORECASE,
)
PLANET_ALIASES = {"kethu": "Ketu", "sani": "Saturn", "sukra": "Venus", "sukran": "Venus",
                  "guru": "Jupiter"}

ORDINAL_RE = re.compile(r"\b(\d{1,2})(?:st|nd|rd|th)\b", re.IGNORECASE)
FROM_RE = re.compile(
    r"\bfrom\s+(?:the\s+)?(Sun|Moon|Mars|Mercury|Jupiter|Venus|Saturn|Rahu|Ketu)\b",
    re.IGNORECASE,
)
EXCEPT_RE = re.compile(
    r"(?:other\s+than|except(?:ing)?|excluding)\s+(?:(?:that|those)\s+of\s+)?(?:the\s+)?"
    r"(Sun|Moon|Mars|Mercury|Jupiter|Venus|Saturn|Rahu|Ketu)",
    re.IGNORECASE,
)
LORD_RE = re.compile(r"\blord\s+of\s+(?:the\s+)?(\d{1,2}|lagna)\b", re.IGNORECASE)

PLANET_ALT = ("Sun|Moon|Mars|Mercury|Jupiter|Venus|Saturn|Rahu|Ketu")

KENDRAS = (1, 4, 7, 10)
TRINES = (1, 5, 9)

from calc.chart import RASHIS
from personal import distribution as distribution_module

STATUS_TRUE = "true"
STATUS_FALSE = "false"
STATUS_UNKNOWN = "unknown"


def _canonical(name: str) -> str:
    lowered = name.lower()
    return PLANET_ALIASES.get(lowered, name[:1].upper() + name[1:].lower())


def planets_in(text: str) -> list[str]:
    """Planets named in a passage, in order of first appearance, deduplicated."""
    found: list[str] = []
    for match in PLANET_RE.finditer(text or ""):
        name = _canonical(match.group(1))
        if name not in found:
            found.append(name)
    return found


def houses_in(text: str) -> list[int]:
    seen: list[int] = []
    for match in ORDINAL_RE.finditer(text or ""):
        value = int(match.group(1))
        if 1 <= value <= 12 and value not in seen:
            seen.append(value)
    return seen


def reference_in(text: str) -> str | None:
    match = FROM_RE.search(text or "")
    return _canonical(match.group(1)) if match else None


def is_absolute(reference: str | None) -> bool:
    """True when a reference means the chart itself rather than another planet."""
    return reference is None or reference.strip().lower() in ("lagna", "ascendant", "lagna_rashi")


def excluded_in(text: str) -> list[str]:
    return [_canonical(m.group(1)) for m in EXCEPT_RE.finditer(text or "")]


CHART_MARKER_RE = re.compile(r"\*\*Chart No\.|^\s*\|", re.MULTILINE)


def prose_only(text: str) -> str:
    """The rule sentence, with any example horoscope table cut away.

    The evidence window sometimes runs into the worked example that follows a rule, and
    those examples are tables whose column headers include the words RASI and NAVAMSA.
    Reading a header as a doctrinal claim refused Kurma-class rules for mentioning the
    navāṁśa when their condition never does.
    """
    body = text or ""
    match = CHART_MARKER_RE.search(body)
    return body[:match.start()] if match else body


def _result(status: str, detail: str, **extra) -> dict:
    payload = {"status": status, "detail": detail}
    payload.update(extra)
    return payload


LORDS_RE = re.compile(
    r"\blords?\s+of\s+(?:the\s+)?("
    r"(?:(?:\d{1,2}(?:st|nd|rd|th)|lagna)(?:\s*(?:,|and|or|&)\s*)?)+)",
    re.IGNORECASE
)
EXCHANGE_RE = re.compile(r"\b(?:exchange|interchange)\b", re.IGNORECASE)
PLACEMENT_LIST_RE = re.compile(
    r"\b(?:in|into|occup(?:y|ies|ying)|join(?:s|ing)?|placed?\s+in|posited\s+in|"
    r"situated\s+in|disposed\s+in|be|is|are)\s+(?:the\s+)?"
    r"((?:\d{1,2}(?:st|nd|rd|th))(?:\s*(?:,|and|or)\s*(?:the\s+)?"
    r"\d{1,2}(?:st|nd|rd|th))*)", re.IGNORECASE)
LORD_PARTNER_RE = re.compile(
    r"\b(?:with|joins?|joined\s+by|associated\s+with|combined\s+with)\s+(?:the\s+)?"
    r"(?:lords?\s+of\s+(?:the\s+)?)?"
    r"((?:\d{1,2}(?:st|nd|rd|th))(?:\s*(?:,|and|or)\s*(?:the\s+)?\d{1,2}(?:st|nd|rd|th))*)",
    re.IGNORECASE)
CLASS_RE = re.compile(r"\b(benefics?|malefics?)\b", re.IGNORECASE)
NAVAMSA_RE = re.compile(r"navamsa|navamsha|nav\u0101\u1e41\u015ba", re.IGNORECASE)
AMSA_GRADE_RE = re.compile(
    r"\b(?:vaisesika|vaiseshika|gopura|parvata|simhasana|neecha|nich|mrudu|mridu|"
    r"uttama|sridhama|devaloka|brahmaloka|airavata|goloka|paramochha|mrudw|mridw)\w*"
    r"|\bamsas?\b",
    re.IGNORECASE)
NAVAMSA_SCOPED_RE = re.compile(
    r"^\s*(?:if\s+)?(?:the\s+)?lord\s+of\s+(?:the\s+)?navamsa", re.IGNORECASE)
MUTUAL_RE = re.compile(r"from\s+each\s+other|mutual", re.IGNORECASE)

VARGA_RE = re.compile(r"navamsa|navamsha|amsa|shashtiamsa|shastiamsa|dwatrimsamsa|"
                      r"trimsamsa|saptamsa|dasamsa|ashtakavarga|shadbala|vargas?", re.IGNORECASE)
OTHER_VARGA_RE = re.compile(r"shashtiamsa|shastiamsa|dwatrimsamsa|trimsamsa|saptamsa|"
                            r"dasamsa|ashtakavarga|shadbala|vargas?", re.IGNORECASE)
COMPOUND_RE = re.compile(
    r"\bwhile\b|\beither\b|\bprovided\b|\bunless\b|"
    r"(?:\band\b|\bor\b)[^.]{0,45}?\b(?:should|must|has\s+to|have\s+to)\b|"
    r"\band\b[^.]{0,60}?\b(?:subjected|aspected|associated|conjoined|joined|posited|"
    r"placed|occup(?:y|ies)|exalted|debilitated|in\s+exaltation)\b",
    re.IGNORECASE)

PLANET_PATTERNS = ("conjunction", "relative-house", "either-side", "either-side/negated")

ORDINAL_WORDS = {
    "first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "sixth": 6,
    "seventh": 7, "eighth": 8, "ninth": 9, "tenth": 10, "eleventh": 11, "twelfth": 12,
}
ORDINAL_WORD_RE = re.compile(r"\b(" + "|".join(ORDINAL_WORDS) + r")\b", re.IGNORECASE)


def normalise_ordinals(text: str) -> str:
    """Rewrite written ordinals as figures so one pattern covers both spellings."""
    return ORDINAL_WORD_RE.sub(lambda m: f"{ORDINAL_WORDS[m.group(1).lower()]}th", text or "")


UPACHAYA = (3, 6, 10, 11)
KENDRA = (1, 4, 7, 10)
TRINE = (1, 5, 9)
DUSTHANA = (6, 8, 12)
SEVEN = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")


def _lord_keys(text: str) -> list[object]:
    """The lords named in one "lord of ..." run, as house numbers and possibly 'lagna'."""
    keys: list[object] = [int(token) for token in ORDINAL_RE.findall(text or "")]
    if re.search(r"\blagna\b", text or "", re.IGNORECASE):
        keys.insert(0, "lagna")
    return keys


def lord_clauses(evidence: str) -> list[tuple[list, str]]:
    """Split a quote into the clause belonging to each named house lord.

    A single evidence fragment often carries several lords - "the lord of the 9th is in
    the 10th and the lord of the 10th is in the 5th" - so a predicate has to be attributed
    to the clause that follows its own lord, not to the first number in the sentence.
    A run that names several lords at once ("the lords of the 6th, 8th and 12th occupying
    the 6th, 8th or 12th") is returned as one clause with all three keys, because the
    sentence says the predicate holds of all of them together.
    A fragment that begins mid-phrase ("of the 5th is in the 9th") is attributed to the
    leading ordinal, because the lord's name was cut off at the start.
    """
    out: list[tuple[list, str]] = []
    matches = list(LORDS_RE.finditer(evidence or ""))
    lead = (evidence or "")[:matches[0].start()] if matches else (evidence or "")
    lead_ordinals = [int(x) for x in ORDINAL_RE.findall(lead)]
    if lead.strip() and lead_ordinals and not planets_in(lead):
        stripped = re.sub(r"^\W*(?:of\s+)?the\s+\d{1,2}(?:st|nd|rd|th)", " ", lead,
                          flags=re.IGNORECASE)
        out.append(([lead_ordinals[0]], stripped))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(evidence)
        keys = _lord_keys(match.group(1))
        if not keys:
            continue
        out.append((keys, evidence[match.end():end]))
    return out


def _parse_clause(clause: str, evidence: str) -> dict:
    """What one clause says its lord(s) must do, or an empty dict."""
    target: dict = {}

    listed = PLACEMENT_LIST_RE.search(clause)
    if listed and not re.search(r"from\s+the\s+" + PLANET_ALT, clause, re.IGNORECASE):
        houses = [int(x) for x in ORDINAL_RE.findall(listed.group(1))]
        houses = [house for house in houses if 1 <= house <= 12]
        if houses:
            target["houses"] = houses

    if EXCHANGE_RE.search(clause):
        target["exchange"] = True

    relation = re.search(
        r"\b(?:in|into|occup(?:y|ies|ying)|be\s+(?:posited\s+)?in)\s+(?:a\s+|the\s+)?"
        r"(kendras?|quadrants?|trines?|thrikonas?|trikonas?|dusthanas?)\b",
        clause, re.IGNORECASE)
    if relation:
        word = relation.group(1).lower()
        if word.startswith(("kendra", "quadrant")):
            target["relation"] = "kendra"
        elif word.startswith("dusthana"):
            target["relation"] = "dusthana"
        else:
            target["relation"] = "trine"
    elif re.search(r"\b(?:kendra|quadrant)\s+or\s+(?:a\s+)?(?:trine|thrikona|trikona)\b"
                   r"|\b(?:trine|thrikona|trikona)\s+or\s+(?:a\s+)?(?:kendra|quadrant)\b",
                   clause, re.IGNORECASE):
        target["relation"] = "kendra-or-trine"

    if re.search(r"\bown\s+or\s+exaltation\b|\bexaltation\s+sign\b", clause, re.IGNORECASE):
        target["dignity"] = "own-or-exalted"
    elif re.search(r"\bexalted\b", clause, re.IGNORECASE):
        target["dignity"] = "exalted"
    elif re.search(r"\bdebilitated\b", clause, re.IGNORECASE):
        target["dignity"] = "debilitated"

    partner = re.search(r"\b(?:with|joins?|joined\s+by|associated\s+with|combined\s+with)"
                        r"\s+(?:the\s+)?(" + PLANET_ALT + r")", evidence or "", re.IGNORECASE)
    if partner:
        target["partners"] = [_canonical(partner.group(1))]
    lord_partner = LORD_PARTNER_RE.search(evidence or "")
    if lord_partner:
        houses = [int(token) for token in ORDINAL_RE.findall(lord_partner.group(1))]
        houses = [house for house in houses if 1 <= house <= 12]
        if houses:
            target.setdefault("partner_houses", []).extend(houses)
            if re.search(r"\bor\b", lord_partner.group(1), re.IGNORECASE):
                target["partner_any"] = True

    return target


def derive_lordship_target(evidence: str, want: object) -> tuple[dict | None, str | None]:
    """What the quote says the lord must do, attributed to this lord.

    Returns ``(target, None)`` when a predicate can be read, or ``(None, reason)`` when it
    cannot. The refusals are the point: a navāṁśa statement cannot be checked
    against a rāśi chart, and "in kendras from each other" is a relation between two
    lords that the separate ``mutual_relation`` condition already carries.
    """
    if OTHER_VARGA_RE.search(evidence or ""):
        return None, "the quote refers to a divisional chart other than the navamsa"
    if MUTUAL_RE.search(evidence or ""):
        return None, "the relation between lords is carried by the mutual_relation condition"

    owned = [(keys, clause) for keys, clause in lord_clauses(evidence)
             if want in keys or (want == "lagna" and "lagna" in keys)
             or (want == 1 and "lagna" in keys)]
    if len(owned) != 1:
        return None, "the quote names several lords and this one cannot be isolated"
    keys, clause = owned[0]
    other = LORDS_RE.search(clause)
    if other:
        prefix = clause[:other.start()].lower()
        if not re.search(r"(?:join\w*|with|associated|associated\s+with|aspect\w*|by|and\s+be\s+aspected\s+by)\s*$",
                         prefix):
            return None, "the clause still contains another lord reference"

    target = _parse_clause(clause, evidence)
    class_partner = re.search(
        r"\b(?:join\w*|with|associated\s+with|combined\s+with|aspected\s+by|"
        r"in\s+association\s+with)\s+(?:the\s+)?"
        r"(benefics?|malefics?|evil\s+planets?|good\s+planets?)\b",
        evidence or "", re.IGNORECASE)
    if class_partner:
        word = class_partner.group(1).lower()
        target["class_partner"] = "benefic" if word.startswith(("benefic", "good")) else "malefic"
    if len(keys) > 1:
        target["lords"] = keys
        if target.get("exchange") and len(keys) != 2:
            return None, "an exchange is stated over more than two lords"
    if not target:
        return None, "no target parsed from the quote"
    return target, None


def _class_filter(text: str, facts: dict) -> tuple[list[str], str | None]:
    """Restrict candidate planets to benefics or malefics when the quote says so."""
    match = CLASS_RE.search(text or "")
    if not match:
        return list(PLANETS), None
    wanted = "benefic" if match.group(1).lower().startswith("benefic") else "malefic"
    classes = facts.get("class") or {}
    return [planet for planet in PLANETS if classes.get(planet) == wanted], wanted


def evaluate_statement(text: str, facts: dict, slot=None) -> tuple[str, str, str | None]:
    """A small grammar for the prose conditions the extractor could not structure.

    Each pattern is mechanical and checkable, and anything that does not match is left
    unknown with the reason, rather than approximated. Returns (status, detail, pattern).
    """
    text = normalise_ordinals(text or "")

    match = re.search(r"(no\s+)?planets?\b[^.]{0,40}?\bon\s+(?:either|both)\s+sides?\s+of\s+"
                      r"(?:the\s+)?(" + PLANET_ALT + r")", text, re.IGNORECASE)
    if match:
        reference = _canonical(match.group(2))
        occupied = [p for p in PLANETS if p != reference
                    and facts["relative_house"][f"{p}_from_{reference}"] in (2, 12)]
        if match.group(1):
            status = STATUS_TRUE if not occupied else STATUS_FALSE
            return status, ("planets on both sides of " + reference + ": "
                            + (", ".join(occupied) if occupied else "none")), "either-side/negated"
        status = STATUS_TRUE if occupied else STATUS_FALSE
        return status, ("planets on both sides of " + reference + ": "
                        + (", ".join(occupied) if occupied else "none")), "either-side"

    match = re.search(r"\bin\s+the\s+(\d{1,2})(?:st|nd|rd|th)\s+(?:house\s+)?from\s+(?:the\s+)?("
                      + PLANET_ALT + r")", text, re.IGNORECASE)
    if match:
        offset, reference = int(match.group(1)), _canonical(match.group(2))
        excepted = excluded_in(text)
        candidates = [p for p in PLANETS if p not in excepted and p != reference
                      and facts["relative_house"][f"{p}_from_{reference}"] == offset]
        status = STATUS_TRUE if candidates else STATUS_FALSE
        return status, (f"planets in {ordinal(offset)} from {reference}: "
                        + (", ".join(candidates) if candidates else "none")), "relative-house"

    if re.search(r"all\s+the\s+(?:kendras|quadrants)\b", text, re.IGNORECASE):
        occupied = [house for house in KENDRA if facts["occupants"].get(str(house))]
        status = STATUS_TRUE if len(occupied) == 4 else STATUS_FALSE
        return status, (f"kendras occupied: {sorted(occupied)} of {list(KENDRA)}"), "all-kendras"

    if re.search(r"seven\s+planets\s+occupy\s+the\s+seven\s+houses\s+contiguously", text, re.IGNORECASE):
        occupied = {facts["house_of"][planet] for planet in SEVEN}
        run = None
        for start in range(1, 13):
            window = {((start - 1 + step) % 12) + 1 for step in range(7)}
            if window == occupied:
                run = start
        status = STATUS_TRUE if run else STATUS_FALSE
        return status, (f"seven planets occupy {len(occupied)} houses; "
                        + (f"contiguous from the {ordinal(run)}" if run else "not contiguous")), "malika"

    match = re.search(r"(" + PLANET_ALT + r")\s+(?:conjoins?|combines?\s+with|is\s+conjunct\s+with|"
                      r"joins?)\s+(?:the\s+)?(" + PLANET_ALT + r")", text, re.IGNORECASE)
    if match:
        first, second = _canonical(match.group(1)), _canonical(match.group(2))
        same = facts["sign_of"][first] == facts["sign_of"][second]
        return (STATUS_TRUE if same else STATUS_FALSE), (
            f"{first} in {facts['sign_of'][first]}, {second} in {facts['sign_of'][second]}"), "conjunction"

    match = CLASS_RE.search(text)
    house_lord = re.search(r"\b\d{1,2}(?:st|nd|rd|th)\s+lord\b", text, re.IGNORECASE)
    if match and not LORDS_RE.search(text) and not house_lord and re.search(
            r"\b(?:occupy|occupies|are\s+in|are\s+placed|disposed\s+in|in)\b", text, re.IGNORECASE):
        if not facts.get("class"):
            return (STATUS_UNKNOWN,
                    "the quote names benefics or malefics but the fact set carries no "
                    "benefic/malefic classification, so the set cannot be enumerated", None)
        pool, wanted = _class_filter(text, facts)
        if wanted:
            if re.search(r"upachaya", text, re.IGNORECASE):
                houses = UPACHAYA
            elif re.search(r"kendra|quadrant", text, re.IGNORECASE):
                houses = KENDRA
            elif re.search(r"trine|thrikona", text, re.IGNORECASE):
                houses = TRINE
            else:
                houses = tuple(houses_in(text)) or ()
            if houses:
                found = [p for p in pool if facts["house_of"][p] in houses]
                universal = bool(re.search(r"\ball\s+the\s+(?:benefics?|malefics?)\b", text,
                                           re.IGNORECASE))
                if universal:
                    status = STATUS_TRUE if pool and len(found) == len(pool) else STATUS_FALSE
                    missing = [p for p in pool if p not in found]
                    outside = f"; outside: {', '.join(missing)}" if missing else "; none outside"
                    return (status,
                            f"all {wanted}s in {[ordinal(h) for h in houses]}: "
                            f"{', '.join(found) or 'none'}{outside}",
                            "class-occupancy/all")
                status = STATUS_TRUE if found else STATUS_FALSE
                return status, (f"{wanted}s in {[ordinal(h) for h in houses]}: "
                                + (", ".join(found) if found else "none")), "class-occupancy"

    shaped = distribution_module.evaluate_distribution(text, facts, slot)
    if shaped is not None:
        status, detail, pattern = shaped
        return status, detail, pattern or "distribution"

    return STATUS_UNKNOWN, "not in the statement grammar; it needs a reading, not a rule", None


class Binder:
    """Evaluates rule conditions against a flat fact set from ``calc.chart.facts``."""

    def __init__(self, knowledge: Path | str):
        path = Path(knowledge) / "rules.json"
        self.rules = json.loads(path.read_text(encoding="utf-8"))["rules"]

    def bind_all(self, facts: dict, frames: dict | None = None) -> list[dict]:
        return [self.bind(rule, facts, frames) for rule in self.rules]

    def bind(self, rule: dict, facts: dict, frames: dict | None = None) -> dict:
        results = []
        for index, condition in enumerate(rule.get("conditions") or []):
            results.append(self._condition(rule, condition, index, facts, frames))

        statuses = [r["status"] for r in results]
        widened = any(r.get("widened") for r in results)
        untested = self._untested_subjects(rule, results)
        cap = self._coverage_cap(rule)

        if not results:
            verdict = "unevaluable"
            reason = "no structured condition was extracted for this rule"
        elif STATUS_FALSE in statuses:
            verdict = "conditions_unmet"
            reason = "; ".join(r["detail"] for r in results if r["status"] == STATUS_FALSE)
        elif STATUS_UNKNOWN in statuses:
            verdict = "conditions_partial" if STATUS_TRUE in statuses else "unevaluable"
            reason = "; ".join(r["detail"] for r in results if r["status"] == STATUS_UNKNOWN)
        elif widened:
            verdict = "conditions_partial"
            reason = "a condition needed widening from the verbatim evidence"
        elif cap:
            verdict = "conditions_partial"
            reason = cap
        elif untested:
            verdict = "conditions_partial"
            reason = ("the quoted definition also names "
                      f"{', '.join(untested)}, which no extracted condition tests — the "
                      "conditions shown are necessary, not sufficient")
        else:
            verdict = "conditions_satisfied"
            reason = "every extracted condition holds for this chart"

        return {
            "rule_id": rule.get("rule_id"),
            "yoga_no": rule.get("yoga_no"),
            "name": rule.get("name"),
            "category": rule.get("category"),
            "subjects": flatten_subjects(rule.get("subjects")),
            "verdict": verdict,
            "reason": reason,
            "conditions": results,
            "n_conditions": len(results),
            "n_true": statuses.count(STATUS_TRUE),
            "n_unknown": statuses.count(STATUS_UNKNOWN),
            "confidence": (rule.get("extraction") or {}).get("confidence"),
            "definition": rule.get("definition") or "",
            "exceptions": rule.get("exceptions") or "",
            "source": rule.get("source") or {},
            "interpretation": (rule.get("interpretation") or {}).get("result_text", ""),
        }

    def _coverage_cap(self, rule: dict) -> str | None:
        """Reasons a rule cannot be fully tested even when every extracted condition holds.

        Two caps, both about the *text* rather than the chart:

        * a divisional-chart term means the rule is being checked against a rāśi chart it
          was not written for;
        * a compound sentence with only one extracted condition means the grammar tested
          one clause of several — Sarpa Yoga and Srik Yoga share a single sentence, and
          without this cap both would be announced on the benefic half alone.
        """
        text = " ".join(filter(None, [rule.get("definition") or "", rule.get("remarks") or ""]))
        definition_only = rule.get("definition") or ""
        if NAVAMSA_RE.search(definition_only) and not NAVAMSA_SCOPED_RE.search(definition_only):
            return ("the sentence also refers to the navāṁśa, and a condition evaluated in the "
                    "rāśi chart cannot test that part of it")
        if OTHER_VARGA_RE.search(text) or AMSA_GRADE_RE.search(text):
            return ("the quoted text refers to a divisional chart other than the navamsa, or "
                    "to an amsa strength grade, which this engine does not compute")
        conditions = rule.get("conditions") or []
        definition = rule.get("definition") or ""
        if (len(conditions) == 1
                and re.search(r"benefic", definition, re.IGNORECASE)
                and re.search(r"malefic", definition, re.IGNORECASE)):
            return ("the sentence defines two combinations, one by benefics and one by "
                    "malefics, and only one clause was extracted")
        stated = len(re.findall(
            r"\band\b[^.]{0,60}?\b(?:subjected|aspected|associated|conjoined|joined|"
            r"posited|placed|occup(?:y|ies)|exalted|debilitated|should|must)\b",
            definition, re.IGNORECASE))
        if stated and stated + 1 > len(conditions):
            return (f"the sentence states {stated + 1} requirements and only "
                    f"{len(conditions)} were extracted, so the conditions shown are "
                    "necessary, not sufficient")
        if len(conditions) == 1 and (COMPOUND_RE.search(definition) or definition.count(" or ") >= 2):
            return ("the sentence states more than one requirement and only one was "
                    "extracted, so the conditions shown are necessary, not sufficient")
        return None

    def _untested_subjects(self, rule: dict, results: list[dict]) -> list[str]:
        """Planets the definition names that no extracted condition constrains.

        The extractor sometimes captures one clause of a sentence that named two or three
        planets. Evaluating only the captured clause would report a two-planet yoga as
        present on one planet, so any planet the quote names but the record never tests
        demotes the verdict. Planets the sentence explicitly excludes ("other than the
        Moon") are not treated as untested, because the sentence itself removes them.
        """
        planet_specific = any(r.get("pattern") in PLANET_PATTERNS
                              and r["status"] != STATUS_UNKNOWN for r in results)
        if planet_specific:
            return []
        definition = rule.get("definition") or ""
        named = planets_in(definition)
        if not named:
            return []
        excluded = set(excluded_in(definition))
        tested: set[str] = set()
        for condition in rule.get("conditions") or []:
            if condition.get("planet"):
                tested.add(_canonical(condition["planet"]))
            for partner in condition.get("planets") or []:
                tested.add(_canonical(partner))
            if condition.get("reference"):
                tested.add(_canonical(condition["reference"]))
        return [planet for planet in named if planet not in tested and planet not in excluded]

    def _condition(self, rule: dict, condition: dict, index: int, facts: dict,
                   frames: dict | None = None) -> dict:
        kind = condition.get("kind")
        evidence = condition.get("evidence") or ""
        prose = prose_only(evidence)
        if OTHER_VARGA_RE.search(prose) or AMSA_GRADE_RE.search(prose):
            code = "divisional_chart" if OTHER_VARGA_RE.search(prose) else "strength_scheme"
            return _result(STATUS_UNKNOWN,
                           "the condition is stated in a divisional chart or an amsa strength "
                           "grade that this engine does not compute",
                           kind=kind, index=index, evidence=evidence, reason=code)
        frame = facts
        if NAVAMSA_RE.search(prose):
            if NAVAMSA_SCOPED_RE.search(prose) and frames:
                frame = frames.get("navamsa") or facts
            else:
                return _result(STATUS_UNKNOWN,
                               "the sentence mixes a rāśi condition with a navāṁśa one in a "
                               "single clause, so it cannot be scoped to either chart",
                               kind=kind, index=index, evidence=evidence,
                               reason="mixed_frame")
        facts = frame
        handler = getattr(self, f"_kind_{kind}", None)
        if handler is None:
            return _result(STATUS_UNKNOWN,
                           f"condition kind {kind!r} is not implemented by the binder",
                           kind=kind, index=index, evidence=evidence,
                           reason="unimplemented_kind")
        try:
            outcome = handler(rule, condition, facts, evidence)
        except Exception as exc:
            return _result(STATUS_UNKNOWN, f"binder error on {kind}: {type(exc).__name__}: {exc}",
                           kind=kind, index=index, evidence=evidence,
                           reason="binder_error")
        outcome.update({"kind": kind, "index": index, "evidence": evidence,
                        "frame": facts.get("frame", "rasi")})
        if outcome.get("status") == STATUS_UNKNOWN and not outcome.get("reason"):
            outcome["reason"] = refusal_code(evidence)
        return outcome

    def _kind_statement(self, rule, condition, facts, evidence) -> dict:
        text = condition.get("text") or evidence or ""
        slot = self._group_slot(rule)
        scoped = distribution_module.narrow(text, rule.get("name"), slot)
        status, detail, pattern = evaluate_statement(scoped, facts, slot)
        return _result(status, detail, text=text[:160], pattern=pattern)

    def _group_slot(self, rule: dict) -> dict | None:
        """This rule's position in a sentence that names several yogas at once.

        The book groups yogas ("Sula, Yuga and Gola ... any three signs, two signs or
        single sign") and says "respectively". Which member gets which value is then
        a fact about the sentence order, so the position is recovered from the
        records themselves: rules sharing one definition, ordered by yoga number,
        and each name verified to appear in the definition in that same order.
        If the names do not line up, no slot is offered and the condition is refused.
        """
        definition = (rule.get("definition") or "").strip()
        if not definition:
            return None
        same = [other for other in self.rules
                if (other.get("definition") or "").strip() == definition]
        if len(same) < 2:
            return None
        same.sort(key=lambda other: other.get("yoga_no") or 0)
        names = [(other.get("name") or "").replace(" Yoga", "").strip() for other in same]
        cursor = 0
        for name in names:
            position = definition.find(name, cursor) if name else -1
            if position < 0:
                return None
            cursor = position + len(name)
        if len(set(names)) != len(names) or len(names) < 2:
            return None
        mine = (rule.get("name") or "").replace(" Yoga", "").strip()
        return {"index": names.index(mine), "names": names, "size": len(names)}

    def _kind_placement(self, rule, condition, facts, evidence) -> dict:
        planet = _canonical(condition["planet"]) if condition.get("planet") else None
        if not planet:
            return _result(STATUS_UNKNOWN, "placement condition names no planet")
        location = condition.get("location") or {}
        houses = [location.get("house")] if isinstance(location.get("house"), int) else []
        if not houses:
            return _result(STATUS_UNKNOWN, "placement condition names no house")

        reference = reference_in(evidence)
        widened = False
        listed = houses_in(evidence)
        if len(listed) > 1 and houses[0] in listed:
            houses = listed
            widened = True

        if reference and reference != "lagna":
            actual = facts["relative_house"][f"{planet}_from_{reference}"]
            where = f"{planet} is {ordinal(actual)} from {reference}"
        else:
            actual = facts["house_of"][planet]
            where = f"{planet} is in {ordinal(actual)} house"

        status = STATUS_TRUE if actual in houses else STATUS_FALSE
        detail = f"{where}; required: {', '.join(ordinal(h) for h in houses)}"
        if reference:
            detail += f" counted from {reference}"
        return _result(status, detail, widened=widened,
                       from_evidence="reference/houses read from the verbatim quote" if (
                           reference or widened) else None)

    def _kind_house_occupancy(self, rule, condition, facts, evidence) -> dict:
        house = condition.get("house")
        if not isinstance(house, int):
            return _result(STATUS_UNKNOWN, "house_occupancy condition names no house")

        reference = reference_in(evidence)
        excluded = excluded_in(evidence)
        if reference:
            excluded = [e for e in excluded if e != reference] + [reference]
        excluded = sorted(set(excluded))

        if reference:
            candidates = [p for p in PLANETS
                          if p not in excluded
                          and facts["relative_house"][f"{p}_from_{reference}"] == house]
            where = f"planets in {ordinal(house)} from {reference}"
        else:
            candidates = [p for p in PLANETS
                          if p not in excluded and facts["house_of"][p] == house]
            where = f"planets in {ordinal(house)} house"

        pool, wanted_class = _class_filter(evidence, facts)
        if wanted_class:
            candidates = [p for p in candidates if p in pool]
        status = STATUS_TRUE if candidates else STATUS_FALSE
        removal = f" (excluding {', '.join(excluded)})" if excluded else ""
        if wanted_class:
            removal += f" (only {wanted_class}s)"
        detail = f"{where}{removal}: {', '.join(candidates) if candidates else 'none'}"
        return _result(status, detail, excluded=excluded,
                       from_evidence=f"reference read from quote: {reference}" if reference else None,
                       note="Rahu and Ketu counted as occupants; the corpus does not say whether "
                            "it counts the nodes as planets")

    def _kind_relative_placement(self, rule, condition, facts, evidence) -> dict:
        offset = condition.get("offset")
        raw_reference = condition.get("reference") or reference_in(evidence)
        if not isinstance(offset, int):
            return _result(STATUS_UNKNOWN, "relative placement has no offset")

        absolute = is_absolute(raw_reference)
        reference = None if absolute else _canonical(raw_reference)
        excluded = excluded_in(evidence) + ([reference] if reference else [])

        def house_of(planet: str) -> int:
            if absolute:
                return facts["house_of"][planet]
            return facts["relative_house"][f"{planet}_from_{reference}"]

        candidates = [p for p in PLANETS if p not in excluded and house_of(p) == offset]
        listed = houses_in(evidence)
        widened = False
        if len(listed) > 1 and offset in listed:
            candidates = [p for p in PLANETS if p not in excluded and house_of(p) in listed]
            widened = True

        status = STATUS_TRUE if candidates else STATUS_FALSE
        where = f"{ordinal(offset)} house" if absolute else f"{ordinal(offset)} from {reference}"
        detail = f"planets in {where}: {', '.join(candidates) if candidates else 'none'}"
        if widened:
            detail += f" (widened to the houses the sentence lists: {listed})"
        return _result(status, detail, widened=widened, reference=reference)

    def _kind_relative_relation(self, rule, condition, facts, evidence) -> dict:
        relation = condition.get("relation")
        raw_reference = condition.get("reference") or reference_in(evidence)
        subject = self._subject_planet(rule, facts)
        if not subject:
            return _result(STATUS_UNKNOWN, "relative relation has no resolvable subject")

        if is_absolute(raw_reference):
            reference = "the lagna"
            actual = facts["house_of"][subject]
        else:
            reference = _canonical(raw_reference)
            if subject == reference:
                return _result(STATUS_UNKNOWN, f"subject and reference are both {reference}")
            actual = facts["relative_house"][f"{subject}_from_{reference}"]
        allowed = KENDRAS if relation == "kendra" else TRINES if relation == "trine" else None
        if not allowed:
            return _result(STATUS_UNKNOWN, f"relation {relation!r} is not one the binder knows")
        status = STATUS_TRUE if actual in allowed else STATUS_FALSE
        return _result(status,
                       f"{subject} is {ordinal(actual)} from {reference}; "
                       f"{relation} means one of {', '.join(ordinal(a) for a in allowed)}")

    def _kind_dignity(self, rule, condition, facts, evidence) -> dict:
        state = condition.get("state")
        planet = self._subject_planet(rule, facts) or (planets_in(evidence) or [None])[0]
        if not planet or not state:
            return _result(STATUS_UNKNOWN, "dignity condition names no resolvable planet or state")

        if state == "combust":
            value = facts["combust"].get(planet)
            if value is None:
                return _result(STATUS_UNKNOWN, f"{planet} has no combustion state")
            status = STATUS_TRUE if value else STATUS_FALSE
        elif state == "retrograde":
            value = facts["retrograde"].get(planet)
            if value is None:
                return _result(STATUS_UNKNOWN, f"{planet} has no motion state")
            status = STATUS_TRUE if value else STATUS_FALSE
        else:
            value = facts["dignity"].get(planet)
            if value in (None, "not_stated"):
                return _result(STATUS_UNKNOWN, f"dignity of {planet} is not stated by the corpus")
            status = STATUS_TRUE if value == state else STATUS_FALSE

        return _result(status, f"{planet} is {value}; required {state}",
                       planet=planet,
                       note="combustion orbs are an outside convention" if state == "combust" else None)

    def _kind_conjunction(self, rule, condition, facts, evidence) -> dict:
        partners = [_canonical(p) for p in (condition.get("planets") or [])]
        subject = self._subject_planet(rule, facts)
        if not partners or not subject:
            return _result(STATUS_UNKNOWN, "conjunction lacks a resolvable subject or partners")
        if subject in partners:
            return _result(STATUS_UNKNOWN, "conjunction subject appears among its own partners")

        same_sign = [p for p in partners
                     if facts["sign_of"][p] == facts["sign_of"][subject]]
        status = STATUS_TRUE if same_sign else STATUS_FALSE
        return _result(status,
                       f"{subject} is in {facts['sign_of'][subject]}; "
                       f"partners in the same rāśi: {', '.join(same_sign) if same_sign else 'none'}",
                       note="whole-sign conjunction; the corpus is read by rāśi")

    def _kind_aspect(self, rule, condition, facts, evidence) -> dict:
        aspectors = [_canonical(p) for p in (condition.get("planets") or [])]
        subject = self._subject_planet(rule, facts)
        if not aspectors or not subject:
            return _result(STATUS_UNKNOWN, "aspect lacks a resolvable subject or aspecting planet")

        aspecting = [p for p in aspectors
                     if facts["sign_of"][p] == facts["sign_of"][subject]
                     or facts["relative_house"][f"{subject}_from_{p}"] == 7]
        status = STATUS_TRUE if aspecting else STATUS_FALSE
        return _result(status,
                       f"aspecting {subject}: {', '.join(aspecting) if aspecting else 'none'}",
                       note="whole-sign 7th aspect only; the corpus does not define orbs")

    def _kind_mutual_relation(self, rule, condition, facts, evidence) -> dict:
        names = planets_in(evidence)
        relation = condition.get("relation")
        if len(names) < 2:
            return _result(STATUS_UNKNOWN, "mutual relation names fewer than two planets in the quote")
        first, second = names[0], names[1]
        actual = facts["relative_house"][f"{first}_from_{second}"]
        allowed = KENDRAS if relation == "kendra" else TRINES if relation == "trine" else None
        if not allowed:
            return _result(STATUS_UNKNOWN, f"relation {relation!r} is not one the binder knows")
        status = STATUS_TRUE if actual in allowed else STATUS_FALSE
        return _result(status, f"{first} is {ordinal(actual)} from {second}; required {relation}")

    def _kind_lordship(self, rule, condition, facts, evidence) -> dict:
        house = condition.get("house")
        if house == "lagna" or house == 1:
            want, lord = "lagna", facts["lord_of_house"]["1"]
        elif isinstance(house, int):
            want, lord = house, facts["lord_of_house"][str(house)]
        else:
            return _result(STATUS_UNKNOWN, "lordship condition names no house")

        target, why = derive_lordship_target(evidence, want)
        if not target:
            return _result(STATUS_UNKNOWN, f"names the lord of house {house} ({lord}): {why}",
                           lord=lord)

        subjects = []
        for key in target.get("lords") or [want]:
            subjects.append((key, facts["lord_of_house"]["1"] if key == "lagna"
                             else facts["lord_of_house"][str(key)]))
        if not subjects:
            subjects = [(want, lord)]

        checks: list[tuple[str, bool, str]] = []

        if "houses" in target:
            allowed = set(target["houses"])
            for key, owner in subjects:
                actual = facts["house_of"][owner]
                checks.append((f"the lord of the {key} occupies one of "
                               f"{[ordinal(h) for h in target['houses']]}",
                               actual in allowed,
                               f"{owner} is in the {ordinal(actual)}"))

        if "exchange" in target:
            if len(subjects) != 2:
                return _result(STATUS_UNKNOWN,
                               "an exchange needs exactly two named lords", lord=lord)
            (key_a, lord_a), (key_b, lord_b) = subjects[0], subjects[1]
            lagna_sign = facts["lagna_rashi"]

            def sign_of_house(key) -> str:
                offset = 0 if key == "lagna" else int(key) - 1
                return RASHIS[(RASHIS.index(lagna_sign) + offset) % 12]

            wants_a, wants_b = sign_of_house(key_b), sign_of_house(key_a)
            has_a, has_b = facts["sign_of"][lord_a], facts["sign_of"][lord_b]
            checks.append((f"the lord of the {key_a} sits in the sign of the {key_b}",
                           has_a == wants_a, f"{lord_a} is in {has_a}, not {wants_a}"))
            checks.append((f"the lord of the {key_b} sits in the sign of the {key_a}",
                           has_b == wants_b, f"{lord_b} is in {has_b}, not {wants_b}"))

        if "relation" in target:
            relation = target["relation"]
            if relation == "kendra":
                allowed = KENDRA
            elif relation == "trine":
                allowed = TRINE
            elif relation == "dusthana":
                allowed = DUSTHANA
            else:
                allowed = tuple(sorted(set(KENDRA) | set(TRINE)))
            for key, owner in subjects:
                actual = facts["house_of"][owner]
                checks.append((f"the lord of the {key} is in a {target['relation']}",
                               actual in allowed, f"{owner} is in the {ordinal(actual)}"))

        if "dignity" in target:
            for key, owner in subjects:
                actual = facts["dignity"].get(owner)
                if target["dignity"] == "own-or-exalted":
                    held = actual in ("own-sign", "exalted")
                else:
                    held = actual == target["dignity"]
                checks.append((f"the lord of the {key} is {target['dignity']}", held,
                               f"{owner} is {actual}"))

        for partner in target.get("partners") or []:
            for key, owner in subjects:
                same = facts["sign_of"][owner] == facts["sign_of"][partner]
                checks.append((f"the lord of the {key} is with {partner}", same,
                               f"{owner} in {facts['sign_of'][owner]}, "
                               f"{partner} in {facts['sign_of'][partner]}"))

        if target.get("class_partner") and not facts.get("class"):
            return _result(STATUS_UNKNOWN,
                           "the clause names a class of planets and the fact set carries no "
                           "classification", lord=lord, reason="unresolvable_subject")
        if target.get("class_partner"):
            wanted = target["class_partner"]
            for key, owner in subjects:
                pool = [planet for planet in PLANETS
                        if facts["class"].get(planet) == wanted and planet != owner]
                together = [planet for planet in pool
                            if facts["sign_of"][planet] == facts["sign_of"][owner]
                            or facts["relative_house"][f"{planet}_from_{owner}"] == 7]
                checks.append((f"the lord of the {key} is associated with a {wanted} other "
                               f"than itself",
                               bool(together),
                               f"{owner} in {facts['sign_of'][owner]}; {wanted}s met: "
                               + (", ".join(together) if together else "none")))

        partner_houses = target.get("partner_houses") or []
        if partner_houses:
            partner_planets = {facts["lord_of_house"][str(house)] for house in partner_houses}
            if partner_planets and partner_planets <= {owner for _, owner in subjects}:
                return _result(STATUS_UNKNOWN,
                               f"the {', '.join(ordinal(h) for h in partner_houses)} lord "
                               f"is the same planet as the subject lord "
                               f"({', '.join(sorted(partner_planets))}), so the relation is "
                               f"vacuous", lord=lord, reason="vacuous_relation")
            any_of = bool(target.get("partner_any"))
            for key, owner in subjects:
                outcomes = []
                seen = []
                for partner_house in partner_houses:
                    partner = facts["lord_of_house"][str(partner_house)]
                    same = facts["sign_of"][owner] == facts["sign_of"][partner]
                    outcomes.append(same)
                    seen.append(f"{ordinal(partner_house)} lord {partner} in "
                                f"{facts['sign_of'][partner]}")
                held = any(outcomes) if any_of else all(outcomes)
                joiner = "any of" if any_of else "each of"
                checks.append((f"the lord of the {key} is with {joiner} the "
                               f"{', '.join(ordinal(h) for h in partner_houses)} lord(s)",
                               held, f"{owner} in {facts['sign_of'][owner]}; "
                                      + "; ".join(seen)))

        if not checks:
            return _result(STATUS_UNKNOWN,
                           f"names the lord of house {house} ({lord}) but no target parsed",
                           lord=lord)
        status = STATUS_TRUE if all(ok for _, ok, _ in checks) else STATUS_FALSE
        detail = (f"lords named: {', '.join(str(owner) for _, owner in subjects)}; "
                  + "; ".join(f"{'\u2713' if ok else '\u2717'} {wanted} ({seen})"
                              for wanted, ok, seen in checks))
        return _result(status, detail, lord=lord, parsed_from_evidence=True,
                       note="the target was read from the verbatim quote, not the structured "
                            "record, which names the lord but not what it must do")

    def _subject_planet(self, rule: dict, facts: dict) -> str | None:
        """The planet a rule is about: its only placement, or the sole planet it names."""
        placed = []
        for condition in rule.get("conditions") or []:
            if condition.get("kind") == "placement" and condition.get("planet"):
                placed.append(_canonical(condition["planet"]))
        if len(set(placed)) == 1:
            return placed[0]
        for condition in rule.get("conditions") or []:
            if condition.get("kind") == "lordship":
                house = condition.get("house")
                if isinstance(house, int):
                    return facts["lord_of_house"][str(house)]
                if house == "lagna":
                    return facts["lord_of_house"]["1"]
        named = planets_in(rule.get("definition") or "")
        if len(named) == 1:
            return named[0]
        return None


def flatten_subjects(value) -> list[str]:
    out: list[str] = []
    if isinstance(value, str):
        return [value]
    if isinstance(value, (list, tuple)):
        for item in value:
            out.extend(flatten_subjects(item))
    return out


def ordinal(number: int) -> str:
    if 10 <= number % 100 <= 20:
        suffix = "th"
    else:
        suffix = {1: "st", 2: "nd", 3: "rd"}.get(number % 10, "th")
    return f"{number}{suffix}"


REFUSAL_LABELS = {
    "divisional_chart": "the sentence is stated for a divisional chart, which this engine "
                        "does not compute",
    "strength_scheme": "the sentence depends on a strength judgement, and the corpus itself "
                       "defines strength as shadbala or saptavargaja bala while explicitly "
                       "deferring both to another work (PDF p.18, printed p.8)",
    "mixed_frame": "the sentence mixes a rāśi condition with a navāṁśa one in a single "
                   "clause, so it cannot be scoped to either chart",
    "unmodelled_entity": "the sentence depends on a body the engine does not model (Mandi, "
                         "Gulika, a karaka)",
    "lord_target_not_in_quote": "the sentence names the lord but states no checkable target "
                                "for it",
    "multiple_subjects": "the sentence names several planets or lords and this one cannot be "
                         "isolated",
    "unresolvable_subject": "the condition names no planet or state the chart can be asked "
                            "about",
    "vacuous_relation": "the two lords the sentence relates are the same planet, so the "
                        "relation holds trivially and says nothing about the chart",
    "ambiguous_compound": "the sentence states more than one requirement and only one was "
                          "extracted",
    "not_stated_by_corpus": "the corpus does not define this state, so it cannot be tested",
    "grammar_gap": "the sentence is not in the statement grammar and needs a reading",
    "unimplemented_kind": "no handler exists for this condition kind",
    "binder_error": "the binder raised while evaluating this condition",
    "unclassified": "no refusal code was recorded; this is a defect, not a finding",
}

STRENGTH_RE = re.compile(
    r"\b(?:powerful|powerfully|strong|strongest|strongly|weak|weakest|shadbala)\b",
    re.IGNORECASE)
UNMODELLED_RE = re.compile(
    r"\b(?:mandi|mandhi|gulika|gulik|karaka|sahaja|dhuma|vyatipata|parivesha|indrachapa|"
    r"upaketu|mrithyu|kaala)\b", re.IGNORECASE)


def refusal_code(text: str) -> str:
    """Why an unevaluated condition could not be decided, from a closed vocabulary.

    Checked in order of what makes the sentence unreadable: a divisional chart is a
    different chart, a strength vocabulary is a different computation, and a body the
    engine does not model cannot be placed at all. Anything left is a grammar gap.
    """
    body = text or ""
    if OTHER_VARGA_RE.search(body):
        return "divisional_chart"
    if AMSA_GRADE_RE.search(body):
        return "strength_scheme"
    if STRENGTH_RE.search(body):
        return "strength_scheme"
    if UNMODELLED_RE.search(body):
        return "unmodelled_entity"
    return "grammar_gap"


def coverage(reports: list[dict]) -> dict:
    """How much of the corpus the binder could actually reach for this chart.

    Every condition ends in one of three states, and every ``unknown`` carries a refusal
    code from ``REFUSAL_LABELS``. ``accounted`` therefore equals ``total``: nothing is
    silently dropped, and a condition that reaches no verdict is still counted and
    explained.
    """
    verdicts: dict[str, int] = {}
    condition_states: dict[str, int] = {}
    refusals: dict[str, int] = {}
    total = 0
    for report in reports:
        verdicts[report["verdict"]] = verdicts.get(report["verdict"], 0) + 1
        for condition in report["conditions"]:
            total += 1
            condition_states[condition["status"]] = \
                condition_states.get(condition["status"], 0) + 1
            if condition["status"] == STATUS_UNKNOWN:
                code = condition.get("reason") or "unclassified"
                refusals[code] = refusals.get(code, 0) + 1
    return {
        "rules": len(reports),
        "verdicts": verdicts,
        "conditions": condition_states,
        "conditions_total": total,
        "decided": condition_states.get(STATUS_TRUE, 0) + condition_states.get(STATUS_FALSE, 0),
        "refused": sum(refusals.values()),
        "refusals": dict(sorted(refusals.items(), key=lambda item: -item[1])),
        "rules_with_no_evaluable_condition": verdicts.get("unevaluable", 0),
    }

