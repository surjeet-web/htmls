"""Deterministic sidereal chart construction.

This is layer four's calculation half: it turns a birth record into a chart, and it
never touches book knowledge. The two meet only in ``personal/context.py``.

Conventions are stated rather than assumed, because a chart is unusable if the reader
cannot tell which convention produced it:

    zodiac        sidereal, Lahiri (Chitrapaksha) ayanāṁśa, linear model
    houses        whole-sign rāśis from the lagna rāśi (the convention of the corpus)
    day           sunrise to sunrise, so the vāra is the weekday of the opening sunrise
    dasha         Vimśottarī, 365.25-day year, from the Moon's nakshatra

Anything the corpus does not define — combustion orbs, the exaltation degrees of Rāhu
and Ketu — is flagged in ``chart["conventions"]`` as an outside convention instead of
being presented as the book's own rule.
"""

from __future__ import annotations

import math
from datetime import date, datetime, time, timedelta, timezone

from calc import astro, units

ENGINE = "do-lakir-calc"
ENGINE_VERSION = "0.1.0"

RASHIS = (
    "Aries", "Taurus", "Gemini", "Cancer", "Leo", "Virgo",
    "Libra", "Scorpio", "Sagittarius", "Capricorn", "Aquarius", "Pisces",
)

RASHI_LORD = {
    "Aries": "Mars", "Taurus": "Venus", "Gemini": "Mercury", "Cancer": "Moon",
    "Leo": "Sun", "Virgo": "Mercury", "Libra": "Venus", "Scorpio": "Mars",
    "Sagittarius": "Jupiter", "Capricorn": "Saturn", "Aquarius": "Saturn", "Pisces": "Jupiter",
}

SIGN_MODALITY = {
    "Aries": "movable", "Taurus": "fixed", "Gemini": "common",
    "Cancer": "movable", "Leo": "fixed", "Virgo": "common",
    "Libra": "movable", "Scorpio": "fixed", "Sagittarius": "common",
    "Capricorn": "movable", "Aquarius": "fixed", "Pisces": "common",
}

SIGN_ELEMENT = {
    "Aries": "fire", "Leo": "fire", "Sagittarius": "fire",
    "Taurus": "earth", "Virgo": "earth", "Capricorn": "earth",
    "Gemini": "air", "Libra": "air", "Aquarius": "air",
    "Cancer": "water", "Scorpio": "water", "Pisces": "water",
}

SEVEN_GRAHAS = ("Sun", "Moon", "Mars", "Mercury", "Jupiter", "Venus", "Saturn")

NAKSHATRAS = (
    ("Aśvinī", "Ketu"), ("Bharaṇī", "Venus"), ("Kṛttikā", "Sun"), ("Rohiṇī", "Moon"),
    ("Mṛgaśīrṣa", "Mars"), ("Ārdrā", "Rahu"), ("Punarvasu", "Jupiter"), ("Puṣya", "Saturn"),
    ("Āśleṣā", "Mercury"), ("Maghā", "Ketu"), ("Pūrva-phalgunī", "Venus"),
    ("Uttara-phalgunī", "Sun"), ("Hasta", "Moon"), ("Citrā", "Mars"), ("Svātī", "Rahu"),
    ("Viśākhā", "Jupiter"), ("Anurādhā", "Saturn"), ("Jyeṣṭhā", "Mercury"), ("Mūla", "Ketu"),
    ("Pūrvāṣāḍhā", "Venus"), ("Uttarāṣāḍhā", "Sun"), ("Śravaṇa", "Moon"),
    ("Śraviṣṭhā", "Mars"), ("Śatabhiṣak", "Rahu"), ("Pūrva-bhādrapadā", "Jupiter"),
    ("Uttara-bhādrapadā", "Saturn"), ("Rēvatī", "Mercury"),
)

NAKSHATRA_LORDS = tuple(lord for _, lord in NAKSHATRAS)

DASHA_ORDER = ("Ketu", "Venus", "Sun", "Moon", "Mars", "Rahu", "Jupiter", "Saturn", "Mercury")
DASHA_YEARS = {
    "Ketu": 7, "Venus": 20, "Sun": 6, "Moon": 10, "Mars": 7,
    "Rahu": 18, "Jupiter": 16, "Saturn": 19, "Mercury": 17,
}
DASHA_YEAR_DAYS = 365.25
DASHA_TOTAL = 120.0

EXALTATION = {
    "Sun": ("Aries", 10.0), "Moon": ("Taurus", 3.0), "Mars": ("Capricorn", 28.0),
    "Mercury": ("Virgo", 15.0), "Jupiter": ("Cancer", 5.0), "Venus": ("Pisces", 27.0),
    "Saturn": ("Libra", 20.0),
}

OWN_SIGNS = {
    "Sun": ("Leo",), "Moon": ("Cancer",), "Mars": ("Aries", "Scorpio"),
    "Mercury": ("Gemini", "Virgo"), "Jupiter": ("Sagittarius", "Pisces"),
    "Venus": ("Taurus", "Libra"), "Saturn": ("Capricorn", "Aquarius"),
}

BENEFICS = ("Jupiter", "Venus", "Mercury")
MALEFICS = ("Sun", "Mars", "Saturn", "Rahu", "Ketu")

COMBUSTION_ORB = {
    "Moon": 12.0, "Mars": 17.0, "Mercury": 14.0, "Jupiter": 11.0,
    "Venus": 10.0, "Saturn": 15.0,
}

WEEKDAYS = ("Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday")
VARA_LORD = {
    "Sunday": "Sun", "Monday": "Moon", "Tuesday": "Mars", "Wednesday": "Mercury",
    "Thursday": "Jupiter", "Friday": "Venus", "Saturday": "Saturn",
}

SIGMA_DEG = {"Sun": 0.017, "Moon": 0.035, "Mars": 0.05, "Mercury": 0.05,
             "Jupiter": 0.05, "Venus": 0.05, "Saturn": 0.05, "Rahu": 0.05, "Ketu": 0.05}
BOUNDARY_SIGMAS = 3.0


def _parse_offset(offset) -> float | None:
    if offset is None:
        return None
    if isinstance(offset, (int, float)):
        return float(offset)
    text = str(offset).strip()
    if not text:
        return None
    sign = 1.0
    if text[0] in "+-":
        sign = -1.0 if text[0] == "-" else 1.0
        text = text[1:]
    if ":" in text:
        parts = [float(p) for p in text.split(":")]
        hours = parts[0] + (parts[1] / 60.0 if len(parts) > 1 else 0.0)
        return sign * hours
    return sign * float(text)


def resolve_utc(birth: dict) -> tuple[float, list[str]]:
    """Return (Julian Day in UT, notes) for a birth record.

    Accepts either an explicit ``utc_offset`` or an IANA ``tz`` name. DST is folded in
    when a timezone name is given, which is why an offset alone is the less safe input:
    the caller has to know whether the civil clock was advanced.
    """
    notes: list[str] = []
    day = birth["date"]
    if isinstance(day, str):
        day = date.fromisoformat(day)
    clock = birth.get("time") or "12:00:00"
    if isinstance(clock, str):
        text = clock.strip()
        if len(text) == 5:
            text = text + ":00"
        clock = time.fromisoformat(text)
    naive = datetime.combine(day, clock)

    offset = _parse_offset(birth.get("utc_offset"))
    tz_name = birth.get("tz")
    if offset is None and tz_name:
        try:
            from zoneinfo import ZoneInfo
            aware = naive.replace(tzinfo=ZoneInfo(tz_name))
            offset = aware.utcoffset().total_seconds() / 3600.0
            notes.append(f"UTC offset {offset:+.2f} h at that instant, from tz {tz_name} "
                         "(any offset within the day was applied as resolved).")
        except Exception as exc:
            notes.append(f"tz {tz_name!r} could not be resolved ({type(exc).__name__}); "
                         "utc_offset was required and is missing.")
            raise ValueError(f"cannot resolve timezone {tz_name!r}: pass utc_offset instead") from exc
    if offset is None:
        raise ValueError("birth record needs either utc_offset or tz")

    ut = naive - timedelta(hours=offset)
    jd = astro.julian_day(ut.year, ut.month, ut.day,
                          ut.hour + ut.minute / 60.0 + ut.second / 3600.0)
    notes.append(f"Birth {naive.isoformat(sep=' ')} local at {offset:+.2f} h = "
                 f"{ut.isoformat(sep=' ')} UT.")
    return jd, notes


def _rashi_of(longitude: float) -> str:
    return RASHIS[units.rashi_index(longitude)]


def _nakshatra_of(longitude: float) -> tuple[str, str, int]:
    index = units.nakshatra_index(longitude)
    name, lord = NAKSHATRAS[index]
    return name, lord, units.pada(longitude)


NATURAL_FRIENDS = {
    "Sun": (("Moon", "Mars", "Jupiter"), ("Venus", "Saturn")),
    "Moon": (("Sun", "Mercury"), ()),
    "Mars": (("Sun", "Moon", "Jupiter"), ("Mercury",)),
    "Mercury": (("Sun", "Venus"), ("Moon",)),
    "Jupiter": (("Sun", "Moon", "Mars"), ("Mercury", "Venus")),
    "Venus": (("Mercury", "Saturn"), ("Sun", "Moon")),
    "Saturn": (("Mercury", "Venus"), ("Sun", "Moon", "Mars")),
}


def relationship(planet: str, rashi: str) -> str:
    """A planet's standing in a rāśi: own, friend, neutral or enemy.

    The corpus says strength comes from "disposition in a friendly, neutral or inimical
    Rāśi" and never gives the table, so the standard natural friendship (naisargika
    maitri) is used and recorded as an outside convention. The relation is asymmetric in
    the classical scheme — the Moon counts Mercury a friend while Mercury counts the Moon
    an enemy — and that asymmetry is preserved rather than tidied away.
    """
    if planet in ("Rahu", "Ketu"):
        return "not_stated"
    if rashi in OWN_SIGNS.get(planet, ()):
        return "own"
    friends, enemies = NATURAL_FRIENDS.get(planet, ((), ()))
    lord = RASHI_LORD[rashi]
    if lord == planet:
        return "own"
    if lord in friends:
        return "friend"
    if lord in enemies:
        return "enemy"
    return "neutral"


def dignity_in_sign(planet: str, rashi: str) -> str:
    """Dignity read from a rāśi alone, so the navāṁśa sign can be graded the same way."""
    if planet in ("Rahu", "Ketu"):
        return "not_stated"
    if planet in EXALTATION:
        sign, _deep = EXALTATION[planet]
        if rashi == sign:
            return "exalted"
        if rashi == RASHIS[(RASHIS.index(sign) + 6) % 12]:
            return "debilitated"
    if rashi in OWN_SIGNS.get(planet, ()):
        return "own-sign"
    return "neutral"


def dignity(planet: str, sidereal: float) -> str:
    """Exaltation, debilitation or own-sign for a planet; ``not_stated`` otherwise.

    Rāhu and Ketu deliberately return ``not_stated``: the corpus never assigns them a
    dignity and the traditions disagree, so the engine refuses to invent one.
    """
    if planet in ("Rahu", "Ketu"):
        return "not_stated"
    rashi = _rashi_of(sidereal)
    if planet in EXALTATION:
        sign, _deep_degree = EXALTATION[planet]
        if rashi == sign:
            return "exalted"
        opposite = RASHIS[(RASHIS.index(sign) + 6) % 12]
        if rashi == opposite:
            return "debilitated"
    if rashi in OWN_SIGNS.get(planet, ()):
        return "own-sign"
    return "neutral"


def _boundary_warnings(planet: str, sidereal: float) -> list[str]:
    warnings = []
    sigma = SIGMA_DEG.get(planet, 0.05)
    margin = BOUNDARY_SIGMAS * sigma
    for label, period, scale in (("rāśi", 30.0, "degrees"), ("nakshatra", units.NAKSHATRA_DEG, "nakshatra"),
                                 ("pada", units.PADA_DEG, "pada")):
        distance = sidereal % period
        distance = min(distance, period - distance)
        if distance < margin:
            warnings.append(
                f"{planet} is {distance * 3600:.0f}″ from a {label} boundary; the model's "
                f"error bar is ±{sigma * 3600:.0f}″, so the {label} assignment is not reliable."
            )
    return warnings


NAVAMSA_SPAN = 30.0 / 9.0
MODALITY_START_OFFSET = {"movable": 0, "fixed": 8, "common": 4}


def navamsa(rashi: str, degrees_in_rashi: float) -> dict:
    """The navāṁśa (D9) position of a point with a known rāśi and degree within it.

    The rule the corpus's own tradition uses: each rāśi divides into nine navāṁśas of
    3°20', counted from the rāśi itself in a movable sign, from the ninth from it in a
    fixed sign, and from the fifth from it in a common sign. Implemented here rather
    than looked up per planet so the lagna can go through the same function.

    This is a computation, not a convention: the three starting points are what make
    the nine navāṁśas of one rāśi run continuously into the nine of the next.
    """
    index = RASHIS.index(rashi)
    ninth = int(degrees_in_rashi // NAVAMSA_SPAN)
    ninth = max(0, min(8, ninth))
    offset = MODALITY_START_OFFSET[SIGN_MODALITY[rashi]]
    sign = RASHIS[(index + offset + ninth) % 12]
    return {
        "rashi": sign,
        "rashi_index": RASHIS.index(sign),
        "ninth": ninth + 1,
        "lord": RASHI_LORD[sign],
        "deg_in_navamsa": round((degrees_in_rashi - ninth * NAVAMSA_SPAN)
                                * 9.0, 6),
    }


def _position(name: str, tropical: float, jde: float, ayanamsa_model: str,
              lagna_rashi: int) -> dict:
    sidereal = astro.tropical_to_sidereal(tropical, jde, ayanamsa_model)
    nakshatra, lord, pada = _nakshatra_of(sidereal)
    rashi = _rashi_of(sidereal)
    retrograde = False
    if name not in ("Sun", "Moon", "Rahu", "Ketu"):
        later = astro.planet_longitude(name, jde + 1.0)
        delta = (later - tropical + 180.0) % 360.0 - 180.0
        retrograde = delta < 0.0
    elif name in ("Rahu", "Ketu"):
        retrograde = True
    degrees_in_rashi = sidereal % 30.0
    return {
        "planet": name,
        "tropical_deg": round(tropical, 6),
        "sidereal_deg": round(sidereal, 6),
        "rashi": rashi,
        "rashi_index": RASHIS.index(rashi),
        "deg_in_rashi": round(degrees_in_rashi, 6),
        "dms": units.format_dms(degrees_in_rashi),
        "nakshatra": nakshatra,
        "nakshatra_lord": lord,
        "pada": pada,
        "house": (RASHIS.index(rashi) - lagna_rashi) % 12 + 1,
        "retrograde": retrograde,
        "dignity": dignity(name, sidereal),
        "navamsa": navamsa(rashi, degrees_in_rashi),
    }


def vimsottari(moon_sidereal: float, birth_jd: float,
               year_days: float = DASHA_YEAR_DAYS) -> dict:
    """Vimśottarī mahādaśā and antardaśā from the Moon's sidereal longitude."""
    index = units.nakshatra_index(moon_sidereal)
    offset = (moon_sidereal % units.NAKSHATRA_DEG) / units.NAKSHATRA_DEG
    start_lord = NAKSHATRA_LORDS[index % 9]
    birth_lord_position = DASHA_ORDER.index(start_lord)
    elapsed_years = offset * DASHA_YEARS[start_lord]

    periods = []
    cursor = birth_jd - elapsed_years * year_days
    for step in range(9):
        lord = DASHA_ORDER[(birth_lord_position + step) % 9]
        length = DASHA_YEARS[lord] * year_days
        start, end = cursor, cursor + length
        antar = []
        sub_cursor = start
        for sub_step in range(9):
            sub_lord = DASHA_ORDER[(DASHA_ORDER.index(lord) + sub_step) % 9]
            sub_length = length * DASHA_YEARS[sub_lord] / DASHA_TOTAL
            antar.append({
                "lord": sub_lord,
                "start_jd": round(sub_cursor, 6),
                "end_jd": round(sub_cursor + sub_length, 6),
                "start": _iso(sub_cursor),
                "end": _iso(sub_cursor + sub_length),
            })
            sub_cursor += sub_length
        periods.append({
            "lord": lord,
            "years": DASHA_YEARS[lord],
            "start_jd": round(start, 6),
            "end_jd": round(end, 6),
            "start": _iso(start),
            "end": _iso(end),
            "antardasha": antar,
        })
        cursor += length

    return {
        "system": "vimsottari",
        "year_days": year_days,
        "nakshatra": NAKSHATRAS[index][0],
        "nakshatra_lord": start_lord,
        "balance_years": round(DASHA_YEARS[start_lord] - elapsed_years, 4),
        "mahadasha": periods,
    }


def pratyantardasha(chart: dict, jd: float) -> list[dict]:
    """Third level of the Vimśottarī tree for one moment, computed on demand.

    Kept out of the chart payload: nine mahādaśās x nine antardaśās x nine pratyantardaśās
    is 729 nodes, which no caller wants in every stored chart. This computes the single
    branch that contains ``jd``.
    """
    dasha = chart["dasha"]
    for maha in dasha["mahadasha"]:
        if not (maha["start_jd"] <= jd < maha["end_jd"]):
            continue
        for antar in maha["antardasha"]:
            if not (antar["start_jd"] <= jd < antar["end_jd"]):
                continue
            span = antar["end_jd"] - antar["start_jd"]
            cursor = antar["start_jd"]
            start = DASHA_ORDER.index(antar["lord"])
            out = []
            for step in range(9):
                lord = DASHA_ORDER[(start + step) % 9]
                length = span * DASHA_YEARS[lord] / DASHA_TOTAL
                out.append({"lord": lord, "start_jd": round(cursor, 6),
                            "end_jd": round(cursor + length, 6),
                            "start": _iso(cursor), "end": _iso(cursor + length),
                            "current": cursor <= jd < cursor + length})
                cursor += length
            return out
    return []


def current_periods(dasha: dict, jd: float) -> dict:
    """The mahādaśā and antardaśā in force at a Julian Day."""
    for period in dasha["mahadasha"]:
        if period["start_jd"] <= jd < period["end_jd"]:
            for antar in period["antardasha"]:
                if antar["start_jd"] <= jd < antar["end_jd"]:
                    return {"mahadasha": period["lord"], "antardasha": antar["lord"],
                            "mahadasha_end": period["end"],
                            "antardasha_end": antar["end"]}
            return {"mahadasha": period["lord"], "antardasha": None,
                    "mahadasha_end": period["end"], "antardasha_end": None}
    return {"mahadasha": None, "antardasha": None, "mahadasha_end": None, "antardasha_end": None}


def _iso(jd: float) -> str:
    year, month, day, hours = astro.calendar(jd)
    hour = int(hours)
    minute = int(round((hours - hour) * 60))
    if minute == 60:
        hour, minute = hour + 1, 0
    return f"{year:04d}-{month:02d}-{day:02d}T{hour:02d}:{minute:02d}Z"


def panchanga(sun: float, moon: float, vara_jd: float) -> dict:
    """Tithi, yoga, karana and vāra for an instant, all from the two luminaries."""
    difference = (moon - sun) % 360.0
    tithi_index = int(difference / 12.0)
    tithi_in_paksha = tithi_index % 15 + 1
    paksha = "śukla" if tithi_index < 15 else "kṛṣṇa"
    yoga_index = int(((sun + moon) % 360.0) / units.NAKSHATRA_DEG)
    karana_index = int(difference / 6.0)

    day_number = math.floor(vara_jd + 0.5)
    vara = WEEKDAYS[int(day_number) % 7]
    return {
        "tithi": {
            "index": tithi_index + 1,
            "name": f"{paksha} {tithi_in_paksha}",
            "paksha": paksha,
            "number_in_paksha": tithi_in_paksha,
            "elapsed_fraction": round((difference % 12.0) / 12.0, 6),
        },
        "yoga": {"index": yoga_index + 1, "name": YOGA_NAMES[yoga_index]},
        "karana": {"index": karana_index + 1},
        "vara": {"name": vara, "lord": VARA_LORD[vara]},
    }


YOGA_NAMES = (
    "Viṣkambha", "Prīti", "Āyuṣmān", "Saubhāgya", "Śobhana", "Atigaṇḍa", "Sukarman",
    "Dhṛti", "Śūla", "Gaṇḍa", "Vṛddhi", "Dhruva", "Vyāghāta", "Harṣaṇa", "Vajra",
    "Siddhi", "Vyatipāta", "Varīyān", "Parigha", "Śiva", "Siddha", "Sādhya", "Śubha",
    "Śukla", "Brahma", "Indra", "Vaidhṛti",
)


def build_chart(birth: dict, *, ayanamsa_model: str = "lahiri",
                as_of: str | None = None, include_outer: bool = False) -> dict:
    """Build a complete, deterministic chart from a birth record.

    ``birth`` needs ``date``, ``time``, ``latitude``, ``longitude`` and either
    ``utc_offset`` or ``tz``.
    """
    latitude = float(birth["latitude"])
    longitude = float(birth["longitude"])
    jd_ut, notes = resolve_utc(birth)
    jde = astro.jde_from_jd(jd_ut)
    eps = astro.obliquity(jde)
    ayan = astro.ayanamsa(jde, ayanamsa_model)

    tropical = astro.tropical_positions(jde, include_outer=include_outer)
    sidereal_asc = (astro.ascendant(jd_ut, longitude, latitude, eps) - ayan) % 360.0
    lagna_rashi = units.rashi_index(sidereal_asc)

    grahas = {}
    warnings: list[str] = list(notes)
    for name in astro.GRAHA_NAMES:
        position = _position(name, tropical[name], jde, ayanamsa_model, lagna_rashi)
        grahas[name] = position
        warnings.extend(f"{name}: {w}" for w in _boundary_warnings(name, position["sidereal_deg"]))

    extra = {}
    for name in astro.OUTER_NAMES:
        if name in tropical:
            extra[name] = {
                "sidereal_deg": round(astro.tropical_to_sidereal(tropical[name], jde, ayanamsa_model), 6),
                "in_corpus": False,
            }

    houses = []
    for offset in range(12):
        rashi = RASHIS[(lagna_rashi + offset) % 12]
        occupants = [p for p in astro.GRAHA_NAMES if grahas[p]["rashi"] == rashi]
        houses.append({
            "house": offset + 1,
            "rashi": rashi,
            "lord": RASHI_LORD[rashi],
            "occupants": occupants,
        })

    sunrise_jd = astro.sunrise_before(jd_ut, longitude, latitude)
    if sunrise_jd is None:
        warnings.append("No sunrise found within the preceding day at this latitude; "
                        "the vāra falls back to the civil date and is marked unreliable.")
        vara_reference = jd_ut
    else:
        vara_reference = sunrise_jd

    lagna = {
        "sidereal_deg": round(sidereal_asc, 6),
        "rashi": RASHIS[lagna_rashi],
        "dms": units.format_dms(sidereal_asc % 30.0),
        "nakshatra": NAKSHATRAS[units.nakshatra_index(sidereal_asc)][0],
        "pada": units.pada(sidereal_asc),
        "navamsa": navamsa(RASHIS[lagna_rashi], sidereal_asc % 30.0),
    }

    sun_sid = grahas["Sun"]["sidereal_deg"]
    moon_sid = grahas["Moon"]["sidereal_deg"]
    for name, position in grahas.items():
        if name in COMBUSTION_ORB:
            if units.separation(position["sidereal_deg"], sun_sid) <= COMBUSTION_ORB[name]:
                position["combust"] = True
            else:
                position["combust"] = False

    dasha = vimsottari(moon_sid, jd_ut)

    chart = {
        "engine": ENGINE,
        "engine_version": ENGINE_VERSION,
        "birth": {
            "date": str(birth["date"]),
            "time": str(birth.get("time") or "12:00"),
            "tz": birth.get("tz"),
            "utc_offset": birth.get("utc_offset"),
            "latitude": latitude,
            "longitude": longitude,
            "julian_day_ut": round(jd_ut, 6),
            "julian_day_tt": round(jde, 6),
            "delta_t_seconds": round(astro.delta_t_seconds(jd_ut), 2),
            "sunrise_jd": round(sunrise_jd, 6) if sunrise_jd else None,
        },
        "ayanamsa": {"model": ayanamsa_model, "deg": round(ayan, 6)},
        "lagna": lagna,
        "positions": grahas,
        "houses": houses,
        "panchanga": panchanga(sun_sid, moon_sid, vara_reference),
        "dasha": dasha,
        "outer_planets": extra,
        "conventions": {
            "zodiac": "sidereal, Lahiri ayanāṁśa (linear model, 50.290966″/yr from 2000.0)",
            "houses": "whole-sign rāśis counted from the lagna rāśi",
            "day": "sunrise to sunrise",
            "dasha_year_days": DASHA_YEAR_DAYS,
            "combustion_orb_source": "outside convention; the ingested corpus mentions "
                                     "combustion but defines no orb",
            "rahu_ketu_dignity": "not stated by the corpus and disputed between traditions; "
                                 "reported as not_stated",
            "node_type": "mean node, not true node",
            "natural_friendship": "outside convention: the corpus names 'friendly, "
                                  "neutral or inimical' dispositions but never gives the "
                                  "table, so standard naisargika maitri is used",
            "strength": "the corpus defines strength as shadbala or saptavargaja bala and "
                        "explicitly defers both to another work (PDF p.18, printed p.8), so "
                        "this engine computes neither",
            "navamsa": "D9 by the standard rule: nine 3\u00b020' parts per r\u0101\u015bi, counted "
                       "from the r\u0101\u015bi itself in a movable sign, the ninth from it in a "
                       "fixed sign, the fifth from it in a common sign",
            "benefic_malefic": "outside convention, not stated by the corpus: Jupiter, Venus "
                               "and Mercury are benefics; Sun, Mars, Saturn and the nodes are "
                               "malefics; the Moon follows its pakṣa",
        },
        "accuracy": {
            "model": "mean elements plus dominant periodic terms",
            "sigma_deg": SIGMA_DEG,
            "boundary_sigmas": BOUNDARY_SIGMAS,
            "statement": "Positions are good to roughly 1 arcminute for the Sun, 2 for the "
                         "Moon and 3 for the planets over 1800-2050. Anything within three "
                         "sigma of a boundary is flagged in warnings and must not be read "
                         "as a settled assignment.",
            "warnings": warnings,
        },
    }

    if as_of:
        chart["transits"] = transits(chart, as_of)
    return chart


def transits(chart: dict, as_of: str, include_outer: bool = False) -> dict:
    """Positions on a later date, with houses from the natal lagna and from the Moon."""
    moment = as_of
    if isinstance(as_of, str):
        moment = datetime.fromisoformat(as_of.replace("Z", "+00:00"))
    if isinstance(moment, datetime):
        if moment.tzinfo is None:
            naive = moment
        else:
            naive = moment.astimezone(timezone.utc).replace(tzinfo=None)
        jd = astro.julian_day(naive.year, naive.month, naive.day,
                              naive.hour + naive.minute / 60.0 + naive.second / 3600.0)
    else:
        raise TypeError("as_of must be an ISO date/datetime string")

    jde = astro.jde_from_jd(jd)
    tropical = astro.tropical_positions(jde, include_outer=include_outer)
    model = chart["ayanamsa"]["model"]
    lagna_index = RASHIS.index(chart["lagna"]["rashi"])
    moon_index = chart["positions"]["Moon"]["rashi_index"]

    out = {}
    for name, value in tropical.items():
        sidereal = astro.tropical_to_sidereal(value, jde, model)
        rashi_index = units.rashi_index(sidereal)
        out[name] = {
            "sidereal_deg": round(sidereal, 6),
            "rashi": RASHIS[rashi_index],
            "nakshatra": NAKSHATRAS[units.nakshatra_index(sidereal)][0],
            "house_from_lagna": (rashi_index - lagna_index) % 12 + 1,
            "house_from_moon": (rashi_index - moon_index) % 12 + 1,
        }
    return {"as_of": as_of, "julian_day_ut": round(jd, 6), "positions": out,
            "current_periods": current_periods(chart["dasha"], jd)}


def benefic_malefic(chart: dict) -> dict[str, str]:
    """Classify each graha as benefic or malefic under a stated convention.

    The corpus uses "benefic" and "malefic" as if they were fixed classes, and never
    defines them. This is the common convention and it is recorded in
    ``chart["conventions"]`` rather than presented as the books' own rule: Jupiter, Venus
    and Mercury are benefics, the Sun, Mars, Saturn and the nodes are malefics, and the
    Moon takes whichever class its pakṣa gives it.
    """
    paksha = (chart.get("panchanga") or {}).get("tithi", {}).get("paksha", "śukla")
    classes = {name: "benefic" for name in BENEFICS}
    classes.update({name: "malefic" for name in MALEFICS})
    classes["Moon"] = "benefic" if paksha == "śukla" else "malefic"
    return classes


def facts(chart: dict, frame: str = "rasi") -> dict:
    """The flat fact set the rule binder consumes. Book knowledge never enters here.

    ``frame='navamsa'`` returns the same shape for the D9 chart: whole-sign houses from
    the navāṁśa lagna, over navāṁśa signs. A rule written for the navāṁśa is then
    evaluated in the chart it was written for, instead of being tested against the rāśi
    chart or refused outright.
    """
    positions = chart["positions"]

    if frame == "navamsa":
        sign_of = {name: data["navamsa"]["rashi"] for name, data in positions.items()}
        lagna_rashi = chart["lagna"]["navamsa"]["rashi"]
        lagna_index = RASHIS.index(lagna_rashi)
        house_of = {name: (RASHIS.index(sign) - lagna_index) % 12 + 1
                    for name, sign in sign_of.items()}
        occupants = {str(house): [] for house in range(1, 13)}
        for name, house in house_of.items():
            occupants[str(house)].append(name)
        lord_of_house = {str(house): RASHI_LORD[RASHIS[(lagna_index + house - 1) % 12]]
                         for house in range(1, 13)}
        houses = [{"house": house, "rashi": RASHIS[(lagna_index + house - 1) % 12],
                   "lord": lord_of_house[str(house)], "occupants": occupants[str(house)]}
                  for house in range(1, 13)]
    else:
        house_of = {name: data["house"] for name, data in positions.items()}
        occupants = {str(h["house"]): list(h["occupants"]) for h in chart["houses"]}
        lord_of_house = {str(h["house"]): h["lord"] for h in chart["houses"]}
        sign_of = {name: data["rashi"] for name, data in positions.items()}
        lagna_rashi = chart["lagna"]["rashi"]
        houses = chart["houses"]

    relative = {}
    for name in positions:
        for reference in positions:
            relative[f"{name}_from_{reference}"] = (house_of[name] - house_of[reference]) % 12 + 1

    return {
        "frame": frame,
        "lagna_rashi": lagna_rashi,
        "lagna_degree": chart["lagna"]["sidereal_deg"],
        "moon_nakshatra": positions["Moon"]["nakshatra"],
        "moon_rashi": positions["Moon"]["rashi"],
        "house_of": house_of,
        "occupants": occupants,
        "lord_of_house": lord_of_house,
        "sign_of": sign_of,
        "relative_house": relative,
        "navamsa": {name: data.get("navamsa") for name, data in positions.items()},
        "navamsa_dignity": {name: dignity_in_sign(name, data["navamsa"]["rashi"])
                            if data.get("navamsa") else "not_stated"
                            for name, data in positions.items()},
        "navamsa_relationship": {name: relationship(name, data["navamsa"]["rashi"])
                                 if data.get("navamsa") else "not_stated"
                                 for name, data in positions.items()},
        "relationship": {name: relationship(name, data["rashi"])
                         for name, data in positions.items()},
        "lagna_navamsa": chart["lagna"].get("navamsa"),
        "houses": houses,
        "sign_index": {name: index for index, name in enumerate(RASHIS)},
        "sign_modality": dict(SIGN_MODALITY),
        "sign_element": dict(SIGN_ELEMENT),
        "distribution": {
            "seven_houses": sorted({house_of[p] for p in SEVEN_GRAHAS if p in house_of}),
            "seven_signs": sorted({sign_of[p] for p in SEVEN_GRAHAS if p in sign_of},
                                  key=RASHIS.index),
            "all_houses": sorted(set(house_of.values())),
        },
        "retrograde": {n: d.get("retrograde", False) for n, d in positions.items()},
        "dignity": ({n: dignity_in_sign(n, d["navamsa"]["rashi"]) for n, d in positions.items()}
                    if frame == "navamsa"
                    else {n: d.get("dignity") for n, d in positions.items()}),
        "combust": {n: d.get("combust") for n, d in positions.items() if "combust" in d},
        "class": benefic_malefic(chart),
        "panchanga": chart["panchanga"],
        "dasha": chart["dasha"],
    }
