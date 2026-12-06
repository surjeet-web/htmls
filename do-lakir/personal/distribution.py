"""Whole-chart distribution rules: the Nābhasa yogas and their relatives.

Most of the rule corpus is about one planet and one house. The Nābhasa group is
different: the condition is a *shape* the nine grahas trace across the zodiac —
"all the planets in four contiguous signs", "the seven planets in any three signs",
"all the planets exclusively in movable signs". Those are decidable from a chart, but
not by any pattern that looks for a single planet, which is why they were previously
returned unknown.

Two things make this honest rather than approximate:

* every predicate is a set relation (subset, equality, cardinality, modality) over
  positions that were computed, so the answer names the planets that fall outside;
* a grouped sentence names several yogas in one breath ("Sula, Yuga and Gola ... any
  three signs, two signs or single sign"), and each member is decided by its own slot
  in that enumeration, not by whichever reading happens to be convenient.

The seven classical grahas are used for "all the planets", because the book's own
remarks say "seven planets" and never say whether Rāhu and Ketu count. That choice is
reported with the verdict.
"""

from __future__ import annotations

import re

STATUS_TRUE = "true"
STATUS_FALSE = "false"
STATUS_UNKNOWN = "unknown"

SEVEN = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")

KENDRA = (1, 4, 7, 10)
PANAPARA = (2, 5, 8, 11)
APOKLIMA = (3, 6, 9, 12)
EVEN_HOUSES = (2, 4, 6, 8, 10, 12)
ODD_HOUSES = (1, 3, 5, 7, 9, 11)
TRINES_FROM_LAGNA = (1, 5, 9)
OTHER_TRINES = ((2, 6, 10), (3, 7, 11), (4, 8, 12))

ADJACENT_KENDRA_PAIRS = ((1, 4), (4, 7), (7, 10), (10, 1))

COUNT_WORDS = {
    "single": 1, "one": 1, "two": 2, "three": 3, "four": 4,
    "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9,
}
MODALITIES = ("movable", "fixed", "common")

NUMBER_WORD = re.compile(r"\b(" + "|".join(COUNT_WORDS) + r")\b", re.IGNORECASE)
SIGN_COUNT_RE = re.compile(
    r"\b(?:any\s+)?(\d+|" + "|".join(COUNT_WORDS) + r")\s+(?:signs?|r[aā]\u015bis?)\b",
    re.IGNORECASE)
CONTIGUOUS_RE = re.compile(r"\bcontiguous(?:ly)?\b|\bbeginning\s+from\b", re.IGNORECASE)
MODALITY_RE = re.compile(r"\b(movable|fixed|common)\b", re.IGNORECASE)
EVEN_RE = re.compile(r"\b(?:six\s+)?even\s+houses?\b|\bodd\s+houses?\b", re.IGNORECASE)


def narrow(text: str, name: str | None, slot=None) -> str:
    """The sentence that belongs to this yoga, when one sentence names several.

    "If all the planets occupy the ascendant and its trines Sringhataka is caused. If
    planets are confined to other triangular houses, Hala Yoga arises." carries two yogas
    with opposite conditions. Evaluating the whole passage would decide whichever branch
    the code happens to test first, so the passage is cut to the sentence that names this
    rule -- and only when exactly one sentence does.
    """
    body = text or ""
    if not name:
        return body
    bare = name.replace(" Yoga", "").strip()
    if not bare:
        return body
    sentences = [part for part in re.split(r"(?<=[.;])\s+", body) if part.strip()]
    if len(sentences) < 2:
        return body
    hits = [part for part in sentences if bare.lower() in part.lower()]
    if len(hits) == 1:
        return hits[0]
    return body


def _houses(start: int, count: int) -> set[int]:
    return {((start - 1 + step) % 12) + 1 for step in range(count)}


def _count_of(token: str) -> int | None:
    token = (token or "").strip().lower()
    if token.isdigit():
        value = int(token)
        return value if 1 <= value <= 12 else None
    return COUNT_WORDS.get(token)


def _slot_index(slot) -> int | None:
    if isinstance(slot, dict):
        index = slot.get("index")
        return index if isinstance(index, int) else None
    return None


def seven_positions(facts: dict) -> tuple[set[int], set[str], dict]:
    houses = {facts["house_of"][planet] for planet in SEVEN if planet in facts["house_of"]}
    signs = {facts["sign_of"][planet] for planet in SEVEN if planet in facts["sign_of"]}
    outside_marker = {}
    return houses, signs, outside_marker


def _outside(houses: set[int], required: set[int], facts: dict) -> list[str]:
    return [planet for planet in SEVEN
            if planet in facts["house_of"] and facts["house_of"][planet] not in required]


def _house_set_verdict(required, facts: dict, pattern: str, reason: str,
                       alternatives: tuple = ()):
    """Every one of the seven grahas inside the stated set of houses."""
    houses, _, _ = seven_positions(facts)
    options = tuple(set(option) for option in (required,) + tuple(alternatives))
    for option in options:
        if houses <= option:
            return (STATUS_TRUE,
                    f"seven grahas in {sorted(houses)}; all inside {sorted(option)}; "
                    f"none outside", pattern)
    closest = max(options, key=lambda option: len(houses & option))
    outside = _outside(houses, closest, facts)
    return (STATUS_FALSE,
            f"seven grahas in {sorted(houses)}; {reason} means {sorted(closest)}; "
            f"outside: {', '.join(outside) if outside else 'none (but the set is larger)'}",
            pattern)


def _start_for(text: str, slot, facts: dict) -> tuple[int | None, str | None]:
    """Which house the count starts from, for this rule of a grouped sentence."""
    index = _slot_index(slot)
    if re.search(r"lagna\s+and\s+other\s+kendras", text, re.IGNORECASE):
        if index is None:
            return None, "the sentence names four kendras and this rule has no slot in that list"
        return KENDRA[index % 4], None
    listed = re.findall(r"(lagna|ascendant|\d{1,2})(?:st|nd|rd|th)?\s*(?:house)?", text,
                        re.IGNORECASE)
    wants_kendras = re.search(r"from\s+lagna\s*,\s*4th\s+house\s*,\s*7th\s+house", text,
                              re.IGNORECASE)
    if wants_kendras:
        if index is None:
            return None, "the sentence names four kendras and this rule has no slot in that list"
        return KENDRA[index % 4], None
    if re.search(r"panapara|apoklima", text, re.IGNORECASE):
        return None, None
    if index is not None and listed:
        token = listed[min(index, len(listed) - 1)]
        if token.lower() in ("lagna", "ascendant"):
            return 1, None
        return int(token), None
    return None, "the sentence names no starting house"


def evaluate_distribution(text: str, facts: dict, slot=None) -> tuple[str, str, str] | None:
    """Decide a whole-chart shape, or return None if this is not one."""
    body = text or ""
    if not body:
        return None

    index = _slot_index(slot)

    if EVEN_RE.search(body) and not CONTIGUOUS_RE.search(body):
        required = EVEN_HOUSES if re.search(r"even", body, re.IGNORECASE) else ODD_HOUSES
        return _house_set_verdict(set(required), facts, "distribution-parity",
                                  "the even-house rule" if required is EVEN_HOUSES
                                  else "the odd-house rule")

    if re.search(r"\b(?:any\s+)?(?:three|two|single|\d)\s+signs?[^.]{0,80}?"
                 r"(?:two\s+signs|single\s+sign|one\s+sign)", body, re.IGNORECASE):
        counts = [3, 2, 1]
        if index is None:
            return (STATUS_UNKNOWN,
                    "the sentence states three sign-counts and this rule has no slot in that list",
                    "")
        wanted = counts[index % 3]
        _, signs, _ = seven_positions(facts)
        if len(signs) != wanted:
            detail = (f"seven grahas occupy {len(signs)} sign(s) {sorted(signs)}; "
                      f"this member requires exactly {wanted}")
            return (STATUS_FALSE, detail, "distribution-sign-count")
        return (STATUS_TRUE,
                f"seven grahas occupy exactly {wanted} sign(s) {sorted(signs)}",
                "distribution-sign-count")

    match = SIGN_COUNT_RE.search(body)
    if (match and re.search(r"\bsigns?\b", body, re.IGNORECASE)
            and not MODALITY_RE.search(body) and not CONTIGUOUS_RE.search(body)):
        wanted = _count_of(match.group(1))
        if wanted is None:
            return None
        _, signs, _ = seven_positions(facts)
        pattern = "distribution-sign-count"
        if len(signs) == wanted:
            return (STATUS_TRUE, f"seven grahas occupy exactly {wanted} sign(s)", pattern)
        return (STATUS_FALSE,
                f"seven grahas occupy {len(signs)} sign(s); the rule requires exactly {wanted}",
                pattern)

    modality_hits = [word.lower() for word in MODALITY_RE.findall(body)]
    if modality_hits and re.search(r"\b(?:signs?|exclusively)\b", body, re.IGNORECASE) \
            and not re.search(r"contiguous", body, re.IGNORECASE):
        if len(set(modality_hits)) >= 2:
            if index is None:
                return (STATUS_UNKNOWN,
                        "the sentence lists movable, fixed and common and this rule has no "
                        "slot in that list", "")
            wanted = modality_hits[index % len(modality_hits)]
        else:
            wanted = modality_hits[0]
        modality_map = facts.get("sign_modality") or {}
        if not modality_map:
            return (STATUS_UNKNOWN,
                    "the fact set carries no sign-modality table, so movable, fixed and "
                    "common cannot be told apart", "")
        wrong = [planet for planet in SEVEN
                 if planet in facts["sign_of"]
                 and modality_map.get(facts["sign_of"][planet]) != wanted]
        pattern = "distribution-modality"
        if wrong:
            return (STATUS_FALSE,
                    f"{wanted} signs only; outside: "
                    + ", ".join(f"{p} in {facts['sign_of'][p]}" for p in wrong), pattern)
        return (STATUS_TRUE,
                f"all seven grahas in {wanted} signs "
                f"{sorted({facts['sign_of'][p] for p in SEVEN})}", pattern)

    if CONTIGUOUS_RE.search(body):
        count_match = re.search(r"(\d+|" + "|".join(COUNT_WORDS) + r")\s+"
                                r"(?:contiguous\s+)?(?:signs?|houses?)",
                                body, re.IGNORECASE)
        count = _count_of(count_match.group(1)) if count_match else None
        if count is None:
            return (STATUS_UNKNOWN, "a contiguous run is stated but its length is not", "")
        if re.search(r"panapara|apoklima", body, re.IGNORECASE):
            for start in PANAPARA + APOKLIMA:
                required = _houses(start, count)
                houses, _, _ = seven_positions(facts)
                if houses <= required:
                    return (STATUS_TRUE,
                            f"seven grahas in {sorted(houses)}; all inside the {count} houses "
                            f"from the {start}", "distribution-contiguous")
            houses, _, _ = seven_positions(facts)
            return (STATUS_FALSE,
                    f"seven grahas in {sorted(houses)}; no {count}-house run from a panapara "
                    f"or apoklima contains them", "distribution-contiguous")
        start, why = _start_for(body, slot, facts)
        if start is None:
            return (STATUS_UNKNOWN, why or "no starting house could be read", "")
        required = _houses(start, count)
        return _house_set_verdict(required, facts, "distribution-contiguous",
                                  f"the {count} houses from the {start}")

    if re.search(r"\bfour\s+(?:kendras|panaparas|apoklimas)\b", body, re.IGNORECASE):
        groups: list[tuple] = []
        if re.search(r"kendras?", body, re.IGNORECASE):
            groups.append((set(KENDRA),))
        panaparas = re.search(r"panaparas?", body, re.IGNORECASE)
        apoklimas = re.search(r"apoklimas?", body, re.IGNORECASE)
        if panaparas and apoklimas and re.search(
                r"panaparas?\b[^.]{0,40}?or\b[^.]{0,20}?apoklimas?", body, re.IGNORECASE):
            groups.append((set(PANAPARA), set(APOKLIMA)))
        elif panaparas:
            groups.append((set(PANAPARA),))
        elif apoklimas:
            groups.append((set(APOKLIMA),))
        if groups:
            chosen = groups[min(index, len(groups) - 1)] if index is not None else groups[0]
            return _house_set_verdict(chosen[0], facts, "distribution-house-group",
                                      "the stated group", alternatives=chosen[1:])

    if re.search(r"ascendant\s+and\s+its\s+trines|other\s+triangular\s+houses", body,
                 re.IGNORECASE):
        if re.search(r"other\s+triangular", body, re.IGNORECASE):
            return _house_set_verdict(set(OTHER_TRINES[0]), facts, "distribution-trines",
                                      "a trine other than the lagna's",
                                      alternatives=OTHER_TRINES[1:])
        return _house_set_verdict(set(TRINES_FROM_LAGNA), facts, "distribution-trines",
                                  "the lagna and its trines")

    pair_match = re.search(
        r"two\s+adjacent\s+kendras\s*,\s*the\s+(\d{1,2})(?:st|nd|rd|th)\s+and\s+"
        r"(\d{1,2})(?:st|nd|rd|th)\s+houses?\s*,?\s*and\s+the\s+(\d{1,2})(?:st|nd|rd|th)\s+"
        r"and\s+(\d{1,2})(?:st|nd|rd|th)", body, re.IGNORECASE)
    if pair_match:
        if index is None:
            return (STATUS_UNKNOWN,
                    "the sentence names three pairs and this rule has no slot in that list", "")
        options = [set(ADJACENT_KENDRA_PAIRS),
                   {int(pair_match.group(1)), int(pair_match.group(2))},
                   {int(pair_match.group(3)), int(pair_match.group(4))}]
        chosen = options[min(index, len(options) - 1)]
        if isinstance(chosen, set):
            return _house_set_verdict(chosen, facts, "distribution-pair",
                                      "the stated pair",
                                      alternatives=tuple(options[:index] + options[index + 1:])
                                      if index < 2 else ())
        houses, _, _ = seven_positions(facts)
        for first, second in sorted(chosen):
            if houses <= {first, second}:
                return (STATUS_TRUE,
                        f"seven grahas in {sorted(houses)}; all inside the {first} and "
                        f"{second}", "distribution-pair")
        closest = max(chosen, key=lambda pair: len(houses & set(pair)))
        outside = _outside(houses, set(closest), facts)
        return (STATUS_FALSE,
                f"seven grahas in {sorted(houses)}; no adjacent kendra pair contains them; "
                f"closest {sorted(closest)} leaves out: {', '.join(outside)}",
                "distribution-pair")

    return None
