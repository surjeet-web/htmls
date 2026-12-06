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


def _result(status: str, detail: str, **extra) -> dict:
    payload = {"status": status, "detail": detail}
    payload.update(extra)
    return payload


LORDS_RE = re.compile(
    r"\blords?\s+of\s+(?:the\s+)?(?:\d{1,2}(?:st|nd|rd|th)|lagna)\b", re.IGNORECASE
)
CLASS_RE = re.compile(r"\b(benefics?|malefics?)\b", re.IGNORECASE)
NAVAMSA_RE = re.compile(r"navamsa|navamsha|nav\u0101\u1e41\u015ba|amsa", re.IGNORECASE)
MUTUAL_RE = re.compile(r"from\s+each\s+other|mutual", re.IGNORECASE)

VARGA_RE = re.compile(r"navamsa|navamsha|amsa|shashtiamsa|shastiamsa|dwatrimsamsa|"
                      r"trimsamsa|saptamsa|dasamsa|ashtakavarga|shadbala|vargas?", re.IGNORECASE)
COMPOUND_RE = re.compile(
    r"\bwhile\b|\beither\b|\bprovided\b|\bunless\b|"
    r"(?:\band\b|\bor\b)[^.]{0,45}?\b(?:should|must|has\s+to|have\s+to)\b",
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
SEVEN = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")


def lord_clauses(evidence: str) -> list[tuple[object, str]]:
    """Split a quote into the clause belonging to each named house lord.

    A single evidence fragment often carries several lords - "the lord of the 9th is in
    the 10th and the lord of the 10th is in the 5th" - so a predicate has to be attributed
    to the clause that follows its own lord, not to the first number in the sentence.
    A fragment that begins mid-phrase ("of the 5th is in the 9th") is attributed to the
    leading ordinal, because the lord's name was cut off at the start.
    """
    out: list[tuple[object, str]] = []
    matches = list(LORDS_RE.finditer(evidence or ""))
    lead = (evidence or "")[:matches[0].start()] if matches else (evidence or "")
    lead_ordinals = [int(x) for x in ORDINAL_RE.findall(lead)]
    if lead.strip() and lead_ordinals and not planets_in(lead):
        stripped = re.sub(r"^\W*(?:of\s+)?the\s+\d{1,2}(?:st|nd|rd|th)", " ", lead, flags=re.IGNORECASE)
        out.append((lead_ordinals[0], stripped))
    for index, match in enumerate(matches):
        end = matches[index + 1].start() if index + 1 < len(matches) else len(evidence)
        token = match.group(0).lower()
        key = "lagna" if "lagna" in token else int(ORDINAL_RE.search(token).group(1))
        out.append((key, evidence[match.end():end]))
    return out


def derive_lordship_target(evidence: str, want: object) -> tuple[dict | None, str | None]:
    """What the quote says the lord must do, attributed to this lord.

    Returns ``(target, None)`` when a predicate can be read, or ``(None, reason)`` when it
    cannot. The refusals are the point: a navāṁśa statement cannot be checked against a
    rāśi chart, and "in kendras from each other" is a relation between two lords that the
    separate ``mutual_relation`` condition already carries.
    """
    if NAVAMSA_RE.search(evidence or ""):
        return None, "the quote refers to a navāṁśa, which this engine does not compute"
    if MUTUAL_RE.search(evidence or ""):
        return None, "the relation between lords is carried by the mutual_relation condition"

    clauses = [clause for key, clause in lord_clauses(evidence) if key == want]
    if len(clauses) != 1:
        return None, "the quote names several lords and this one cannot be isolated"
    clause = clauses[0]
    if LORDS_RE.search(clause):
        return None, "the clause still contains another lord reference"

    target: dict = {}
    ordinals = [int(x) for x in ORDINAL_RE.findall(clause)]
    if len(ordinals) == 1 and 1 <= ordinals[0] <= 12:
        placed = re.search(
            r"\b(?:in|into|occup(?:y|ies|ying)|join(?:s|ing)?|placed?\s+in|posited\s+in|be)"
            r"\s+(?:the\s+)?\d{1,2}(?:st|nd|rd|th)\b(?!\s*lords?\b)", clause, re.IGNORECASE)
        if placed and not re.search(r"from\s+the\s+" + PLANET_ALT, clause, re.IGNORECASE):
            target["house"] = ordinals[0]
    if re.search(r"\b(?:in|into)\s+(?:a\s+)?(?:kendra|quadrant)s?\b", clause, re.IGNORECASE):
        target["relation"] = "kendra"
    elif re.search(r"\b(?:in|into)\s+(?:a\s+)?(?:trine|thrikona)s?\b", clause, re.IGNORECASE):
        target["relation"] = "trine"
    if re.search(r"\bown\s+or\s+exaltation\b|\bexaltation\s+sign\b", clause, re.IGNORECASE):
        target["dignity"] = "own-or-exalted"
    elif re.search(r"\bexalted\b", clause, re.IGNORECASE):
        target["dignity"] = "exalted"
    elif re.search(r"\bdebilitated\b", clause, re.IGNORECASE):
        target["dignity"] = "debilitated"
    partner = re.search(r"\b(?:with|combined\s+with|associated\s+with)\s+(?:the\s+)?("
                        + PLANET_ALT + r")", evidence or "", re.IGNORECASE)
    if partner:
        target["partners"] = [_canonical(partner.group(1))]
    return (target or None), (None if target else "no target parsed from the quote")


def _class_filter(text: str, facts: dict) -> tuple[list[str], str | None]:
    """Restrict candidate planets to benefics or malefics when the quote says so."""
    match = CLASS_RE.search(text or "")
    if not match:
        return list(PLANETS), None
    wanted = "benefic" if match.group(1).lower().startswith("benefic") else "malefic"
    classes = facts.get("class") or {}
    return [planet for planet in PLANETS if classes.get(planet) == wanted], wanted


def evaluate_statement(text: str, facts: dict) -> tuple[str, str, str | None]:
    """A small grammar for the prose conditions the extractor could not structure.

    Each pattern is mechanical and checkable, and anything that does not match is left
    unknown with the reason, rather than approximated. Returns (status, detail, pattern).
    """
    text = normalise_ordinals(text or "")

    match = re.search(r"(no\s+)?planets?\s+on\s+(?:either|both)\s+sides?\s+of\s+(?:the\s+)?("
                      + PLANET_ALT + r")", text, re.IGNORECASE)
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
    if match and not LORDS_RE.search(text) and re.search(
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

    return STATUS_UNKNOWN, "not in the statement grammar; it needs a reading, not a rule", None


class Binder:
    """Evaluates rule conditions against a flat fact set from ``calc.chart.facts``."""

    def __init__(self, knowledge: Path | str):
        path = Path(knowledge) / "rules.json"
        self.rules = json.loads(path.read_text(encoding="utf-8"))["rules"]

    def bind_all(self, facts: dict) -> list[dict]:
        return [self.bind(rule, facts) for rule in self.rules]

    def bind(self, rule: dict, facts: dict) -> dict:
        results = []
        for index, condition in enumerate(rule.get("conditions") or []):
            results.append(self._condition(rule, condition, index, facts))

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
        if VARGA_RE.search(text):
            return ("the quoted text refers to a divisional chart or a strength scheme this "
                    "engine does not compute, so the extracted conditions cannot cover it")
        conditions = rule.get("conditions") or []
        definition = rule.get("definition") or ""
        if (len(conditions) == 1
                and re.search(r"benefic", definition, re.IGNORECASE)
                and re.search(r"malefic", definition, re.IGNORECASE)):
            return ("the sentence defines two combinations, one by benefics and one by "
                    "malefics, and only one clause was extracted")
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

    def _condition(self, rule: dict, condition: dict, index: int, facts: dict) -> dict:
        kind = condition.get("kind")
        evidence = condition.get("evidence") or ""
        handler = getattr(self, f"_kind_{kind}", None)
        if handler is None:
            return _result(STATUS_UNKNOWN,
                           f"condition kind {kind!r} is not implemented by the binder",
                           kind=kind, index=index, evidence=evidence)
        try:
            outcome = handler(rule, condition, facts, evidence)
        except Exception as exc:
            return _result(STATUS_UNKNOWN, f"binder error on {kind}: {type(exc).__name__}: {exc}",
                           kind=kind, index=index, evidence=evidence)
        outcome.update({"kind": kind, "index": index, "evidence": evidence})
        return outcome

    def _kind_statement(self, rule, condition, facts, evidence) -> dict:
        text = condition.get("text") or evidence or ""
        status, detail, pattern = evaluate_statement(text, facts)
        return _result(status, detail, text=text[:160], pattern=pattern)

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

        checks: list[tuple[str, bool, str]] = []
        if "house" in target:
            actual = facts["house_of"][lord]
            checks.append((f"occupies the {ordinal(target['house'])}",
                           actual == target["house"],
                           f"{lord} is in the {ordinal(actual)}"))
        if "relation" in target:
            allowed = KENDRA if target["relation"] == "kendra" else TRINE
            actual = facts["house_of"][lord]
            checks.append((f"in a {target['relation']}",
                           actual in allowed,
                           f"{lord} is in the {ordinal(actual)}"))
        if "dignity" in target:
            actual = facts["dignity"].get(lord)
            if target["dignity"] == "own-or-exalted":
                held = actual in ("own-sign", "exalted")
            else:
                held = actual == target["dignity"]
            checks.append((f"is {target['dignity']}", held, f"{lord} is {actual}"))
        if "partners" in target:
            for partner in target["partners"]:
                same = facts["sign_of"][lord] == facts["sign_of"][partner]
                checks.append((f"is with {partner}", same,
                               f"{lord} in {facts['sign_of'][lord]}, "
                               f"{partner} in {facts['sign_of'][partner]}"))

        if not checks:
            return _result(STATUS_UNKNOWN,
                           f"names the lord of house {house} ({lord}) but no target parsed",
                           lord=lord)
        status = STATUS_TRUE if all(ok for _, ok, _ in checks) else STATUS_FALSE
        detail = f"lord of house {house} is {lord}; " + "; ".join(
            f"{'✓' if ok else '✗'} {want_} ({seen})" for want_, ok, seen in checks)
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


def coverage(reports: list[dict]) -> dict:
    """How much of the corpus the binder could actually reach for this chart."""
    verdicts: dict[str, int] = {}
    condition_states: dict[str, int] = {}
    for report in reports:
        verdicts[report["verdict"]] = verdicts.get(report["verdict"], 0) + 1
        for condition in report["conditions"]:
            condition_states[condition["status"]] = condition_states.get(condition["status"], 0) + 1
    return {
        "rules": len(reports),
        "verdicts": verdicts,
        "conditions": condition_states,
        "rules_with_no_evaluable_condition": verdicts.get("unevaluable", 0),
    }

