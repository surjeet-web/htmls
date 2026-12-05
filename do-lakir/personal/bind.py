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
        untested = self._untested_subjects(rule)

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

    def _untested_subjects(self, rule: dict) -> list[str]:
        """Planets the definition names that no extracted condition constrains.

        The extractor sometimes captures one clause of a sentence that named two or three
        planets. Evaluating only the captured clause would report a two-planet yoga as
        present on one planet, so any planet the quote names but the record never tests
        demotes the verdict. Planets the sentence explicitly excludes ("other than the
        Moon") are not treated as untested, because the sentence itself removes them.
        """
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
        return _result(STATUS_UNKNOWN,
                       "prose condition; no structured predicate to test",
                       text=condition.get("text", "")[:160])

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

        status = STATUS_TRUE if candidates else STATUS_FALSE
        removal = f" (excluding {', '.join(excluded)})" if excluded else ""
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
            lord = facts["lord_of_house"]["1"]
        elif isinstance(house, int):
            lord = facts["lord_of_house"][str(house)]
        else:
            return _result(STATUS_UNKNOWN, "lordship condition names no house")

        others = [p for p in planets_in(evidence) if p != lord]
        if not others:
            return _result(STATUS_UNKNOWN,
                           f"names the lord of house {house} ({lord}) but no target for it to occupy",
                           lord=lord)
        actual = [facts["house_of"][lord]]
        status = STATUS_TRUE if facts["house_of"][lord] in [facts["house_of"][o] for o in others] else STATUS_FALSE
        return _result(status,
                       f"lord of house {house} is {lord}, in {ordinal(actual[0])}",
                       lord=lord,
                       note="the extracted record names the lord but not the house it must occupy")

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

